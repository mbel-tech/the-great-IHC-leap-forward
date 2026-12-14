"""Sending a problem report to the maintainer, only by the person's choice.

A report leaves the computer in exactly two cases: the person pressed Send
on it in Help > Problem reports, or they switched on "Always send reports
from this computer" (off by default) before it was made. Either way the
report is marked `consented` and goes to the relay (relay/report.py), which
files it as an issue in a private repository. Nothing else is ever sent.

Before sending, the leak check runs once more (app/problem_report.py). A
report that fails it is not sent. A report that could not be sent (offline,
the relay asleep or busy) stays in the queue with its consent and is tried
again in the background at the next start; one the relay refused stays too,
with the reason, for the person to see.

RELAY_URL is the relay's address; LS_REPORT_URL overrides it (tests, a lab's
own relay). With neither, sending is not offered and only Save to file is.
"""

import json
import os
import time
import urllib.error
import urllib.request

import problem_report as PRP
import report_queue as RQ

#: The maintainer's relay. Empty: sending is not offered.
RELAY_URL = ""

TIMEOUT_S = 90          # a free host can take a minute to wake up
SETTINGS = "settings.json"


def relay_url():
    url = os.environ.get("LS_REPORT_URL", RELAY_URL).strip().rstrip("/")
    return url if url.startswith("https://") or url.startswith("http://127.0.0.1") \
        or url.startswith("http://localhost") else ""


def can_send():
    return bool(relay_url())


# ---- the per-computer switch ------------------------------------------------

def _settings_path():
    folder = RQ.reports_dir()
    return os.path.join(folder, SETTINGS) if folder else None


def _settings():
    path = _settings_path()
    try:
        with open(path, encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except Exception:                                       # noqa: BLE001
        return {}


def always_send():
    return _settings().get("always_send") is True


def always_since():
    """When "Always send" was switched on (epoch): reports made before then
    still need the person's own Send."""
    try:
        return float(_settings().get("since", 0.0))
    except (TypeError, ValueError):
        return float("inf")


def set_always_send(on):
    path = _settings_path()
    if not path:
        return False
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"always_send": bool(on), "since": time.time() if on else 0.0}, fh)
        return True
    except OSError:
        return False


# ---- sending ----------------------------------------------------------------

def _post(url, data, opener):
    req = urllib.request.Request(url + "/report", data=data, method="POST", headers={
        "Content-Type": "application/json", "User-Agent": "ihc-app-problem-report"})
    with opener(req, timeout=TIMEOUT_S) as resp:
        return resp.status, resp.read()


def _write(path, data):
    try:
        RQ._write(path, data)
    except Exception:                                       # noqa: BLE001
        pass


def send(path, context=None, note=None, opener=None):
    """Send the report at `path` now, by the person's choice.

    Returns (sent, words): words say what happened, in a sentence for the
    person. A sent report is removed from the queue; any other stays, marked
    consented, so it is tried again later (unless the relay refused it).
    """
    url = relay_url()
    if not url:
        return False, "Sending is not set up in this copy of the app. Save the report to a file instead."
    data = RQ._read(path)
    if data is None:
        return False, "The report could not be read."
    data["consented"] = True
    data.pop("send_error", None)
    if note is not None:
        note = str(note).strip()[:500]
        if note:
            data["note"] = note
        else:
            data.pop("note", None)
    reasons = PRP.find_leaks(data, context)
    if reasons:
        _write(path, data)
        return False, ("Not sent, because " + "; ".join(reasons)
                       + ". Change your note, or delete the report.")
    try:
        status, _body = _post(url, json.dumps(data).encode("utf-8"),
                              opener or urllib.request.urlopen)
    except urllib.error.HTTPError as e:
        status = e.code
    except Exception:                                       # noqa: BLE001
        _write(path, data)
        return False, ("Could not reach the report service (offline, or it is waking up). "
                       "The report will be sent next time the app starts.")
    if status == 200:
        RQ.remove(path)
        return True, "Sent. Thank you: the maintainer will see it."
    if status in (400, 413, 415):
        data["send_error"] = "refused"
        data["consented"] = False           # not retried by itself: the person decides
        _write(path, data)
        return False, "The report service did not accept this report. You can save it to a file instead."
    _write(path, data)
    return False, "The report service is busy just now. The report will be sent next time the app starts."


def pending_to_send():
    """Reports the person agreed to send that have not gone yet."""
    return [p for p, d in RQ.pending() if d.get("consented") is True and not d.get("send_error")]


def send_waiting(context=None, opener=None):
    """Send every consented report still waiting, and - with "always send" on -
    every report made since it was switched on. Returns how many were sent.
    Run off the window's thread: each try can wait TIMEOUT_S."""
    if not can_send():
        return 0
    paths = set(pending_to_send())
    if always_send():
        since = always_since()
        for p, d in RQ.pending():
            try:
                fresh = os.path.getmtime(p) >= since
            except OSError:
                fresh = False
            if fresh and not d.get("send_error"):
                paths.add(p)
    sent = 0
    for p in sorted(paths):
        ok, _words = send(p, context, opener=opener)
        sent += ok
    return sent
