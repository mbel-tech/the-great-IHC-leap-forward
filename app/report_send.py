"""Sending a problem report to the maintainer, only by the person's choice.

A report leaves the computer in exactly two cases: the person pressed Send
on it in Help > Problem reports, or they switched on "Always send reports
from this computer" (off by default) before it was made. Either way the
report is marked `consented` and goes to the relay (relay/report.py), which
files it as an issue in a private repository. Nothing else is ever sent.

Before sending, the leak check runs once more (app/problem_report.py). A
report that fails it is not sent. A report that could not be sent (offline,
the relay asleep or busy) stays in the queue with its consent and is tried
again in the background at the next start, at most MAX_ATTEMPTS times; one
the relay refused stays too, with the reason, for the person to see.

RELAY_URL is the relay's address; LS_REPORT_URL overrides it (a lab's own
relay), and LS_REPORT_URL=off turns sending off (the tests do). Without an
address, sending is not offered and only Save to file is.
"""

import json
import os
import threading
import time
import urllib.error
import urllib.request

import problem_report as PRP
import report_queue as RQ

#: The maintainer's relay (relay/ on Render). Empty: sending is not offered.
RELAY_URL = "https://the-great-ihc-leap-forward.onrender.com"

TIMEOUT_S = 90          # a free host can take a minute to wake up
SETTINGS = "settings.json"
ATTEMPTS = "attempts.json"  # tries per report, kept apart: the relay refuses extra keys
MAX_ATTEMPTS = 5
REFUSED = (400, 401, 403, 404, 413, 415, 422)

_LOCK = threading.Lock()
_BUSY = set()               # reports being sent right now (dialog and background)


def relay_url():
    url = os.environ.get("LS_REPORT_URL", RELAY_URL).strip().rstrip("/")
    if url.lower() == "off":            # tests, or a lab that wants no sending
        return ""
    return url if url.startswith("https://") or url.startswith("http://127.0.0.1") \
        or url.startswith("http://localhost") else ""


def can_send():
    return bool(relay_url())


# ---- the per-computer switch ------------------------------------------------

def _settings_path(name=SETTINGS):
    folder = RQ.reports_dir()
    return os.path.join(folder, name) if folder else None


def _load(name=SETTINGS):
    try:
        with open(_settings_path(name), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except Exception:                                       # noqa: BLE001
        return {}


def _store(name, data):
    path = _settings_path(name)
    if not path:
        return False
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        return True
    except OSError:
        return False


def _settings():
    return _load(SETTINGS)


def always_send():
    return _settings().get("always_send") is True


def always_since():
    """When "Always send" was switched on (epoch): reports made before then
    still need the person's own Send. Unknown: no report is covered."""
    try:
        return float(_settings().get("since", float("inf")))
    except (TypeError, ValueError):
        return float("inf")


def set_always_send(on):
    return _store(SETTINGS, {"always_send": bool(on),
                             "since": time.time() if on else None})


# ---- tries per report -------------------------------------------------------

def attempts(path):
    try:
        return int(_load(ATTEMPTS).get(os.path.basename(path), 0))
    except (TypeError, ValueError):
        return 0


def _count_attempt(path, reset=False):
    got = _load(ATTEMPTS)
    folder = os.path.dirname(path)
    got = {k: v for k, v in got.items() if os.path.exists(os.path.join(folder, k))}
    name = os.path.basename(path)
    if reset:
        got.pop(name, None)
    else:
        got[name] = attempts(path) + 1
    _store(ATTEMPTS, got)
    return got.get(name, 0)


# ---- sending ----------------------------------------------------------------

def _post(url, data, opener):
    req = urllib.request.Request(url + "/report", data=data, method="POST", headers={
        "Content-Type": "application/json", "User-Agent": "ihc-app-problem-report"})
    with opener(req, timeout=TIMEOUT_S) as resp:
        return resp.status, resp.read()


def _write(path, data):
    """Rewrite a report that still exists (the person may have deleted it
    meanwhile), keeping its date: the 30-day limit and "Always send" go by it."""
    try:
        if not os.path.exists(path):
            return
        stamp = os.path.getmtime(path)
        RQ._write(path, data)
        os.utime(path, (stamp, stamp))
    except Exception:                                       # noqa: BLE001
        pass


def send(path, context=None, note=None, opener=None):
    """Send the report at `path` now (the person pressed Send, or "Always
    send" covers it). Returns (sent, words), words being a sentence for the
    person. A sent report is removed from the queue."""
    with _LOCK:
        if path in _BUSY:
            return False, "This report is being sent already."
        _BUSY.add(path)
    try:
        return _send(path, context, note, opener)
    finally:
        with _LOCK:
            _BUSY.discard(path)


def _send(path, context, note, opener):
    url = relay_url()
    if not url:
        return False, "Sending is not set up in this copy of the app. Save the report to a file instead."
    data = RQ._read(path)
    if data is None:
        return False, "The report could not be read."
    if note is not None:                # the person's own Send: fresh tries
        _count_attempt(path, reset=True)
    data["consented"] = True
    data.pop("send_error", None)
    if note is not None:
        note = str(note).strip()[:500]
        if note:
            data["note"] = note
        else:
            data.pop("note", None)
    reasons = PRP.find_leaks(data, context)
    if reasons:                         # nothing kept: not the consent, not the note
        return False, ("Not sent, because " + "; ".join(reasons)
                       + ". Change your note, or delete the report.")
    _write(path, data)                  # the Send holds even if the app closes now
    try:
        status, _body = _post(url, json.dumps(data).encode("utf-8"),
                              opener or urllib.request.urlopen)
    except urllib.error.HTTPError as e:
        status = e.code
    except Exception:                                       # noqa: BLE001
        status = None
    if status == 200:
        RQ.remove(path)
        _count_attempt(path, reset=True)
        return True, "Sent. Thank you: the maintainer will see it."
    if status in REFUSED:
        return _give_up(path, data, "refused",
                        "The report service did not accept this report. You can save it to a file instead.")
    if _count_attempt(path) >= MAX_ATTEMPTS:
        return _give_up(path, data, "gave up",
                        "The report could not be sent after several tries. You can save it to a file instead.")
    if status is None:
        return False, ("Could not reach the report service (offline, or it is waking up). "
                       "The report will be sent next time the app starts.")
    return False, "The report service is busy just now. The report will be sent next time the app starts."


def _give_up(path, data, why, words):
    data["send_error"] = why            # never posted: popped before each send
    data["consented"] = False           # not retried by itself: the person decides
    _write(path, data)
    _count_attempt(path, reset=True)
    return False, words


def pending_to_send():
    """Reports the person agreed to send that have not gone yet."""
    return [p for p, d in RQ.pending() if d.get("consented") is True and not d.get("send_error")]


def send_waiting(context=None, opener=None):
    """Send every consented report still waiting, and - with "always send" on -
    every report made since it was switched on (not "your report" ones, which
    wait for the person's note and Send). Returns how many were sent.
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
            if fresh and not d.get("send_error") and d.get("kind") != "manual":
                paths.add(p)
    sent = 0
    for p in sorted(paths):
        ok, _words = send(p, context, opener=opener)
        sent += ok
    return sent
