"""Sending problem reports, only by the person's choice (app/report_send.py).

What is posted must pass the relay's own check (relay/report.py): the two
sides share one schema, and this is where it is tested end to end.

    python tests/test_report_send.py
"""

import json
import os
import sys
import tempfile
import time
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(REPO, "app"), os.path.join(REPO, "scripts"), os.path.join(REPO, "relay"), HERE]
os.environ["LS_REPORTS_DIR"] = tempfile.mkdtemp(prefix="lssend_")
os.environ["LS_REPORT_URL"] = "off"

import _plainrun  # noqa: E402
import problem_report as PRP  # noqa: E402
import report as RELAY  # noqa: E402
import report_queue as RQ  # noqa: E402
import report_send as RS  # noqa: E402


class Relay:
    """A stand-in for the relay: checks each post exactly as the relay does."""

    def __init__(self, fail=None):
        self.posts, self.fail = [], fail

    def __call__(self, req, timeout):
        assert req.full_url == "https://relay.example/report"
        assert req.get_header("Content-type") == "application/json"
        if self.fail == "offline":
            raise urllib.error.URLError("no network")
        body = json.loads(req.data)
        self.posts.append(body)
        if self.fail:
            raise urllib.error.HTTPError(req.full_url, self.fail, "x", {}, None)
        RELAY.check(req.data)

        class Resp:
            status = 200

            def read(self):
                return b'{"filed": true}'

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        return Resp()


def _clear():
    for p, _ in RQ.pending():
        RQ.remove(p)
    RS.set_always_send(False)
    try:
        os.remove(RS._settings_path(RS.ATTEMPTS))
    except OSError:
        pass


def _saved(n=1):
    def boom():
        raise ValueError(f"case {n}")
    try:
        boom()
    except ValueError as e:
        r = PRP.from_exception(e, kind="stage_failure", stage="04o")
    r["fingerprint"] = f"{n:012x}"
    return RQ.save(r)


def test_not_offered_without_an_address():
    _clear()
    assert RS.RELAY_URL.startswith("https://")    # this copy has a service ...
    assert RS.can_send() is False                  # ... and "off" turns it off
    ok, words = RS.send(_saved(), opener=Relay())
    assert not ok and "not set up" in words
    os.environ["LS_REPORT_URL"] = "http://evil.example"       # plain http elsewhere: refused
    assert RS.can_send() is False
    os.environ["LS_REPORT_URL"] = "off"


def test_send_by_choice_passes_the_relay_and_leaves_the_queue():
    _clear()
    os.environ["LS_REPORT_URL"] = "https://relay.example/"
    relay = Relay()
    path = _saved()
    ok, words = RS.send(path, note="I pressed Run on Prepare", opener=relay)
    assert ok and "Sent" in words
    assert relay.posts[0]["consented"] is True and relay.posts[0]["note"] == "I pressed Run on Prepare"
    assert not os.path.exists(path)


def test_manual_report_passes_the_relay():
    _clear()
    os.environ["LS_REPORT_URL"] = "https://relay.example"
    relay = Relay()
    path = RQ.save(PRP.manual_report())
    ok, _ = RS.send(path, note="The window froze after I pressed Build page", opener=relay)
    assert ok and relay.posts[0]["kind"] == "manual"


def test_offline_keeps_it_and_sends_it_later():
    _clear()
    os.environ["LS_REPORT_URL"] = "https://relay.example"
    path = _saved()
    ok, words = RS.send(path, opener=Relay(fail="offline"))
    assert not ok and "next time" in words
    assert RQ._read(path)["consented"] is True
    assert RS.pending_to_send() == [path]
    relay = Relay()
    assert RS.send_waiting(opener=relay) == 1 and len(relay.posts) == 1


def test_refused_is_kept_but_not_retried():
    _clear()
    os.environ["LS_REPORT_URL"] = "https://relay.example"
    path = _saved()
    ok, words = RS.send(path, opener=Relay(fail=400))
    assert not ok and "did not accept" in words
    data = RQ._read(path)
    assert data["send_error"] == "refused" and data["consented"] is False
    relay = Relay()
    assert RS.send_waiting(opener=relay) == 0 and relay.posts == []
    assert "send_error" not in json.dumps(Relay().posts)


def test_busy_is_retried():
    _clear()
    os.environ["LS_REPORT_URL"] = "https://relay.example"
    path = _saved()
    ok, words = RS.send(path, opener=Relay(fail=429))
    assert not ok and "busy" in words and RS.pending_to_send() == [path]


def test_a_leaky_note_is_not_sent():
    _clear()
    os.environ["LS_REPORT_URL"] = "https://relay.example"
    relay = Relay()
    path = _saved()
    ok, words = RS.send(path, note="it failed on C:\\Users\\me\\slides", opener=relay)
    assert not ok and "Not sent" in words and relay.posts == []


def test_always_send_covers_only_reports_made_after_it():
    _clear()
    os.environ["LS_REPORT_URL"] = "https://relay.example"
    old = _saved(1)
    past = time.time() - 60
    os.utime(old, (past, past))
    RS.set_always_send(True)
    assert RS.always_send()
    new = _saved(2)
    relay = Relay()
    assert RS.send_waiting(opener=relay) == 1
    assert relay.posts[0]["fingerprint"] == f"{2:012x}"
    assert os.path.exists(old) and not os.path.exists(new)
    RS.set_always_send(False)
    assert not RS.always_send()


def test_a_leaky_note_leaves_no_consent_behind():
    _clear()
    os.environ["LS_REPORT_URL"] = "https://relay.example"
    path = _saved()
    RS.send(path, note="it failed on C:\\Users\\me\\slides", opener=Relay())
    data = RQ._read(path)
    assert "consented" not in data or data["consented"] is not True
    assert "note" not in data and RS.pending_to_send() == []


def test_deleted_while_sending_is_not_recreated():
    _clear()
    os.environ["LS_REPORT_URL"] = "https://relay.example"
    path = _saved()

    def gone(req, timeout):
        RQ.remove(path)                 # the person pressed Delete meanwhile
        raise urllib.error.URLError("no network")
    RS.send(path, opener=gone)
    assert not os.path.exists(path) and RS.pending_to_send() == []


def test_retries_stop_and_keep_the_date():
    _clear()
    os.environ["LS_REPORT_URL"] = "https://relay.example"
    path = _saved()
    past = time.time() - 3600
    os.utime(path, (past, past))
    for _ in range(RS.MAX_ATTEMPTS - 1):
        ok, words = RS.send(path, opener=Relay(fail=503))
        assert not ok and "next time" in words
    assert abs(os.path.getmtime(path) - past) < 2
    ok, words = RS.send(path, opener=Relay(fail=503))
    assert "several tries" in words
    data = RQ._read(path)
    assert data["consented"] is False and data["send_error"] == "gave up"
    assert RS.send_waiting(opener=Relay()) == 0


def test_forbidden_counts_as_refused():
    _clear()
    os.environ["LS_REPORT_URL"] = "https://relay.example"
    path = _saved()
    ok, words = RS.send(path, opener=Relay(fail=403))
    assert "did not accept" in words and RS.pending_to_send() == []


def test_one_report_is_never_sent_twice_at_once():
    _clear()
    os.environ["LS_REPORT_URL"] = "https://relay.example"
    path = _saved()
    answers = []

    def slow(req, timeout):
        answers.append(RS.send(path, opener=Relay()))   # a second send meanwhile
        return Relay()(req, timeout)
    ok, _ = RS.send(path, opener=slow)
    assert ok and answers[0][0] is False and "already" in answers[0][1]


def test_always_send_leaves_your_own_reports_alone():
    _clear()
    os.environ["LS_REPORT_URL"] = "https://relay.example"
    RS.set_always_send(True)
    path = RQ.save(PRP.manual_report())
    assert RS.send_waiting(opener=Relay()) == 0 and os.path.exists(path)
    RS.set_always_send(False)


def test_unknown_switch_date_covers_nothing():
    _clear()
    with open(RS._settings_path(), "w") as fh:
        json.dump({"always_send": True}, fh)
    assert RS.always_since() == float("inf")
    RS.set_always_send(False)
    assert RS.always_since() == float("inf")


if __name__ == "__main__":
    _plainrun.main(globals())
