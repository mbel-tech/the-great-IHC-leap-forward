"""Stage 4t - send this study's new training examples to the shared dataset.

Only when Set up > Training data is switched on (`training.save_examples`),
with the upload relay's address (`training.share_url`) and a contributor code
(`training.contributor_code`) filled in.

WHAT IS SENT: every example version in `training/index.csv` (written by 04s)
that `training/shared.csv` does not list yet, packed as zips of
`examples/<study token>_<uid>/v<N>/<file>` under the relay's size cap and
POSTed to `<share_url>/contribute` with the contributor code. Python's own
urllib: no new dependency.

The relay opens a pull request on the dataset for each upload; it can add
files and nothing else. What was sent is recorded in `training/shared.csv`
only after the relay says it arrived, so a failed upload sends the same
examples again next time and nothing is lost or sent twice.

Run:  python 04t_share_training.py          (lists, then asks y/n)
      python 04t_share_training.py --yes    (the app asks in its own dialog)
"""

import argparse
import csv
import datetime
import io
import json
import os
import sys
import urllib.error
import urllib.request
import uuid
import zipfile

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402,F401
# What is pending and why sharing cannot happen: one copy, read by the app too.
from ls_training import (SWITCHED_OFF, settings, why_not, pending,  # noqa: E402,F401
                         size_of, files_of)

OUT_ROOT = CONFIG["out_root"]
TRAINING = os.path.join(OUT_ROOT, "training")
INDEX_CSV = os.path.join(TRAINING, "index.csv")
SHARED_CSV = os.path.join(TRAINING, "shared.csv")
SHARED_HEADER = ["example", "version", "sent", "pr"]
#: Under the relay's 200 MB per request, with room for the form around it.
LIMIT_BYTES = 190 * 2 ** 20
#: A free relay host sleeps when idle and takes about a minute to wake.
TIMEOUT_S = 300


class ShareError(Exception):
    pass


def _zip(group):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for ex, v, folder in group:
            for name in files_of(folder):
                zf.write(os.path.join(folder, name), "examples/%s/v%d/%s" % (ex, v, name))
    return buf.getvalue()


def pack(items, limit_bytes=LIMIT_BYTES):
    """[(zip bytes, [(example, version)])]: whole example versions, each zip
    under `limit_bytes` where one version alone allows it."""
    out, group, size = [], [], 0
    for it in items:
        n = sum(os.path.getsize(os.path.join(it[2], f)) for f in files_of(it[2]))
        if group and size + n > limit_bytes:
            out.append((_zip(group), [(e, v) for e, v, _f in group]))
            group, size = [], 0
        group.append(it)
        size += n
    if group:
        out.append((_zip(group), [(e, v) for e, v, _f in group]))
    return out


def send(url, code, blob, opener=urllib.request.urlopen):
    """POST one zip to `<url>/contribute`. Returns the relay's JSON reply."""
    boundary = uuid.uuid4().hex
    body = (("--%s\r\nContent-Disposition: form-data; name=\"code\"\r\n\r\n%s\r\n"
             "--%s\r\nContent-Disposition: form-data; name=\"bundle\"; filename=\"bundle.zip\"\r\n"
             "Content-Type: application/zip\r\n\r\n") % (boundary, code, boundary)).encode() \
        + blob + ("\r\n--%s--\r\n" % boundary).encode()
    req = urllib.request.Request(url + "/contribute", data=body, method="POST",
                                 headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    try:
        with opener(req, timeout=TIMEOUT_S) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8")).get("detail")
        except Exception:                                   # noqa: BLE001
            msg = None
        raise ShareError("the dataset refused the upload (%s): %s" % (e.code, msg or e.reason))
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise ShareError("could not reach the dataset upload address: %s" % e)


def record(out_root, sent, pr):
    path = os.path.join(out_root, "training", "shared.csv")
    new = not os.path.exists(path)
    stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(SHARED_HEADER)
        for ex, v in sent:
            w.writerow([ex, v, stamp, pr])


def main(argv=None, opener=urllib.request.urlopen, cfg=CONFIG, out_root=OUT_ROOT):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--yes", action="store_true", help="send without asking")
    args = ap.parse_args(argv)
    reason = why_not(cfg)
    if reason:
        print(reason)
        return 1
    _on, url, code = settings(cfg)
    items = pending(out_root)
    if not items:
        print("Nothing new to share: every saved example is in the dataset already "
              "(or none is saved yet - export the outlines first).")
        return 0
    print("%d example version(s), %.1f MB, to %s:" % (len(items), size_of(items) / 2 ** 20, url))
    for ex, v, _f in items[:25]:
        print("  %s v%d" % (ex, v))
    if len(items) > 25:
        print("  ... and %d more" % (len(items) - 25))
    if not args.yes:
        if input("Send them? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Nothing sent.")
            return 0
    batches = pack(items)
    print("Sending. If the upload service was asleep it takes about a minute to wake up.")
    done = 0
    for i, (blob, which) in enumerate(batches, 1):
        try:
            reply = send(url, code, blob, opener)
        except ShareError as e:
            print("Upload %d of %d failed: %s" % (i, len(batches), e))
            print("%d of %d version(s) sent; the rest go next time." % (done, len(items)))
            return 1
        record(out_root, which, reply.get("pr") or "already in the dataset")
        done += len(which)
        print("Sent %d version(s): %s" % (len(which), reply.get("pr")
                                         or "all already in the dataset, nothing added"))
    print("All %d version(s) sent. The dataset's owner reviews them before they are added." % done)
    return 0


if __name__ == "__main__":
    sys.exit(main())
