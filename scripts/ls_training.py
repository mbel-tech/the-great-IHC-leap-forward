"""Training examples: what is waiting to be shared, and whether it can be.

Reads no config at import and imports nothing of the pipeline, so the app and
04t share one copy. The config is passed in.
"""

import csv
import os
import re

#: The files an example folder may send: the same names the relay accepts
#: (relay/contrib.py). Anything else - a Finder .DS_Store, a Thumbs.db - is
#: left behind, not sent and refused.
FIXED_FILES = ("example.json", "image.png", "counterstain.png", "mask.png", "outline.geojson")
MARKER_IMAGE = re.compile(r"^image_[A-Za-z0-9._-]{1,64}\.png$")


def shareable(name):
    return name in FIXED_FILES or bool(MARKER_IMAGE.match(name))


def files_of(folder):
    """The names in an example folder that are sent, sorted."""
    return sorted(n for n in os.listdir(folder)
                  if shareable(n) and os.path.isfile(os.path.join(folder, n)))

SWITCHED_OFF = "Training data is switched off in Set up (Training data > Save training examples)."


def settings(cfg):
    t = cfg.get("training") or {}
    return (bool(t.get("save_examples")), (t.get("share_url") or "").strip().rstrip("/"),
            (t.get("contributor_code") or "").strip())


def why_not(cfg):
    """The reason sharing cannot happen now, or None. Also read by the app."""
    on, url, code = settings(cfg)
    if not on:
        return SWITCHED_OFF
    if not url:
        return "No dataset upload address in Set up (Training data)."
    if not code:
        return "No contributor code in Set up (Training data)."
    return None


def _rows(path):
    try:
        with open(path, newline="", encoding="utf-8-sig") as fh:
            return list(csv.DictReader(fh))
    except OSError:
        return []


def pending(out_root):
    """[(example, version, folder)] in index.csv and not yet in shared.csv."""
    training = os.path.join(out_root, "training")
    sent = {(r["example"], str(r["version"]))
            for r in _rows(os.path.join(training, "shared.csv"))}
    out = []
    for r in _rows(os.path.join(training, "index.csv")):
        key = (r["example"], str(r["version"]))
        folder = os.path.join(training, "examples", r["example"], "v%s" % r["version"])
        if key not in sent and os.path.isdir(folder):
            out.append((r["example"], int(r["version"]), folder))
    return out


def size_of(items):
    return sum(os.path.getsize(os.path.join(f, n)) for _e, _v, f in items
               for n in files_of(f))
