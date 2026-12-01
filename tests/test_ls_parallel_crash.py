"""ls_parallel.run_shards: a worker that dies is restarted after the item it
died on, an item that crashes its worker twice is given up and reported, and
the rest of the shard is still built.

The worker here is a tiny stand-in stage: it writes one file per item and, on
the items named in env CRASH_ON, kills itself with os._exit and a Windows
access-violation code - the way the CZI reader took 04o down.
"""

import os
import sys
import textwrap

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)

import ls_parallel as LPAR  # noqa: E402

ACCESS_VIOLATION = 0xC0000005

WORKER = textwrap.dedent(f"""
    import os, sys
    sys.path.insert(0, {SCRIPTS!r})
    import ls_parallel as LPAR
    out = sys.argv[1]
    crash = set(filter(None, os.environ.get("CRASH_ON", "").split(",")))
    once = os.environ.get("CRASH_ONCE_DIR")

    def do_one(uid):
        if uid in crash:
            flag = os.path.join(once, uid) if once else None
            if flag is None or not os.path.exists(flag):
                if flag:
                    open(flag, "w").close()
                sys.stdout.flush()
                # 0xC0000005 as Windows reports it; elsewhere any non-0/3 code.
                os._exit({ACCESS_VIOLATION - (1 << 32)} if os.name == "nt" else 70)
        open(os.path.join(out, uid), "w").close()

    shard = sys.argv[sys.argv.index(LPAR.SHARD_FLAG) + 1]
    sys.exit(LPAR.worker_loop(LPAR.shard_uids(shard), do_one))
""")


@pytest.fixture
def stage(tmp_path, monkeypatch):
    script = tmp_path / "stage.py"
    script.write_text(WORKER, encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    journal = LPAR.Journal(str(tmp_path / "out_resume"))
    monkeypatch.setattr(LPAR.PG, "report", lambda *a, **k: None)
    return script, out, journal


def run(stage, shards, monkeypatch, crash_on="", once_dir=None):
    script, out, journal = stage
    monkeypatch.setenv("CRASH_ON", crash_on)
    if once_dir:
        monkeypatch.setenv("CRASH_ONCE_DIR", str(once_dir))
    else:
        monkeypatch.delenv("CRASH_ONCE_DIR", raising=False)
    given_up = {}
    stopped = LPAR.run_shards(str(script), [str(out)], shards, journal, str(out),
                              on_crash=lambda u, why: given_up.setdefault(u, why))
    return stopped, sorted(os.listdir(out)), given_up


def test_no_crash_builds_everything(stage, monkeypatch):
    stopped, built, given_up = run(stage, [["a", "b"], ["c"]], monkeypatch)
    assert not stopped and built == ["a", "b", "c"] and given_up == {}


def test_a_crash_that_does_not_repeat_is_retried(stage, monkeypatch, tmp_path):
    once = tmp_path / "once"
    once.mkdir()
    _, built, given_up = run(stage, [["a", "b", "c"]], monkeypatch, "b", once)
    assert built == ["a", "b", "c"]
    assert given_up == {}


def test_an_item_that_always_crashes_is_given_up_and_the_rest_built(stage, monkeypatch, capsys):
    _, built, given_up = run(stage, [["a", "b", "c", "d"]], monkeypatch, "b")
    assert built == ["a", "c", "d"]
    assert list(given_up) == ["b"]
    assert "crashed 2 times" in given_up["b"]
    if os.name == "nt":
        assert "0xC0000005" in capsys.readouterr().out


def test_two_bad_items_in_two_workers(stage, monkeypatch):
    _, built, given_up = run(stage, [["a", "b"], ["c", "d"]], monkeypatch, "a,d")
    assert built == ["b", "c"]
    assert sorted(given_up) == ["a", "d"]


def test_a_worker_that_keeps_crashing_is_not_restarted_forever(stage, monkeypatch):
    items = [f"i{n}" for n in range(10)]
    _, built, given_up = run(stage, [items], monkeypatch, ",".join(items))
    # RESTARTS_PER_WORKER restarts after the first start; each item takes
    # CRASHES_PER_ITEM of the starts, so few items are given up and none built.
    assert built == []
    starts = LPAR.RESTARTS_PER_WORKER + 1
    assert len(given_up) == starts // LPAR.CRASHES_PER_ITEM


def test_exit_text():
    assert LPAR.exit_text(0) == "0"
    assert LPAR.exit_text(3221225477) == "0xC0000005"
    assert LPAR.exit_text(-1073741819) == "0xC0000005"


def test_isolate_single_can_be_turned_off(monkeypatch):
    monkeypatch.setenv("LS_IN_PROCESS", "1")
    assert LPAR.isolate_single() is False
