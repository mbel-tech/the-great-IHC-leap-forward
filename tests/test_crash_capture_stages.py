"""Stage failures leave problem reports (app/runner.py, app/supervise.py).

A stage that raises is a bug and leaves a report; a stage that refuses work
(returns 1, exits with a message) does not. A reader stage's child process
that crashes natively with the drive there leaves a report built from its
faulthandler dump; one that dies while the drive is gone is relaunched and
leaves none. A child's own Python failure is found by the parent.

    python tests/test_crash_capture_stages.py
"""

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(REPO, "app"), os.path.join(REPO, "scripts"), HERE]

REPORTS = tempfile.mkdtemp(prefix="lsrep_")
os.environ["LS_REPORTS_DIR"] = REPORTS
TMP = tempfile.mkdtemp(prefix="lscap_")
DRIVE = os.path.join(TMP, "drive")
os.makedirs(DRIVE)
os.environ["LS_WATCH"] = DRIVE

import report_queue as RQ                                       # noqa: E402
import runner as R                                              # noqa: E402
import supervise as SV                                          # noqa: E402

failures = []


def chk(name, got, want=True):
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {name:<62} {got!r}" + ("" if ok else f"  (wanted {want!r})"))
    if not ok:
        failures.append(name)


def clear():
    for p, _ in RQ.pending():
        RQ.remove(p)


cfg_path = os.path.join(TMP, "config.json")
with open(cfg_path, "w", encoding="utf-8") as fh:
    json.dump({"out_root": os.path.join(TMP, "out"), "source_dir": DRIVE}, fh)
scripts = os.path.join(TMP, "scripts")
os.makedirs(scripts)
with open(os.path.join(scripts, "96_raise.py"), "w", encoding="utf-8") as fh:
    fh.write("def main():\n    raise KeyError('AB12_1a')\n")
with open(os.path.join(scripts, "98_refuse.py"), "w", encoding="utf-8") as fh:
    fh.write("def main():\n    print('FAIL: nothing to do')\n    return 1\n")
with open(os.path.join(scripts, "95_exit.py"), "w", encoding="utf-8") as fh:
    fh.write("import sys\ndef main():\n    sys.exit('cannot run without plates')\n")

r = R.Runner(scripts, cfg_path)


def stage(sid, script, reader=None):
    class S:
        pass
    s = S()
    s.sid, s.title, s.script, s.cli_only, s.argv, s.reader = sid, sid, script, None, [], reader
    return s


print("--- in process ---")
clear()
res = r.run(stage("raise", "96_raise.py"))
chk("raising stage fails", res.ok, False)
chk("...and leaves a report", bool(res.report) and os.path.exists(res.report), True)
data = json.load(open(res.report))
chk("...stage_failure for that stage", (data["kind"], data["stage"]), ("stage_failure", "raise"))
chk("...KeyError, message shaped", (data["error"]["type"], data["error"]["message_shape"]),
    ("KeyError", "<str>"))
chk("...no slide name", "AB12" in json.dumps(data), False)
clear()
res = r.run(stage("refuse", "98_refuse.py"))
chk("refusing stage: no report", (res.ok, res.report, RQ.pending()), (False, None, []))
res = r.run(stage("exit", "95_exit.py"))
chk("exiting with a message: no report", (res.ok, res.report, RQ.pending()), (False, None, []))

print("--- run_child: on_crash ---")
SEGV = "import faulthandler, sys; print('reading section 1'); sys.stdout.flush(); faulthandler._sigsegv()"


def run_child(code, **kw):
    seen = []
    lines = []
    rc, pauses, tail = SV.run_child([sys.executable, "-c", code], lines.append, os.path.join(TMP, "stop"),
                                    poll=0.05, on_crash=lambda *a: seen.append(a), **kw)
    return rc, seen, lines


rc, seen, lines = run_child(SEGV)
chk("segfault is a failure", rc, 1)
chk("on_crash called once", len(seen), 1)
chk("...not a give-up", seen[0][2] if seen else None, False)
chk("...with the faulthandler dump", any("Fatal Python error" in ln for ln in seen[0][1]) if seen else False)
rc, seen, _ = run_child("import sys; sys.exit(1)")
chk("exit 1: no on_crash", (rc, seen), (1, []))
rc, seen, _ = run_child("import sys; sys.exit(0)")
chk("exit 0: no on_crash", (rc, seen), (0, []))

# Dies while the drive is gone: relaunched when it is back, and not reported.
COUNT = os.path.join(TMP, "count")
GONE = DRIVE + "_gone"
code = (f"import os, sys, faulthandler\nc={COUNT!r}\n"
        "n = int(open(c).read()) + 1 if os.path.exists(c) else 1\nopen(c, 'w').write(str(n))\n"
        f"if n == 1:\n    os.rename({DRIVE!r}, {GONE!r}); print('going'); sys.stdout.flush()\n"
        "    faulthandler._sigsegv()\n"
        "print('second launch fine')\n")


def bring_back():
    import time
    for _ in range(200):
        if os.path.isdir(GONE):
            time.sleep(0.3)
            os.rename(GONE, DRIVE)
            return
        time.sleep(0.05)


import threading                                                # noqa: E402
threading.Thread(target=bring_back, daemon=True).start()
rc, seen, lines = run_child(code)
chk("drive-out death relaunched and ends well", rc, 0)
chk("...and was not reported", seen, [])

print("--- runner: reader stage in a child ---")
real_argv = SV.child_argv


def fake_child(body):
    def argv(sid, study, a=()):
        return [sys.executable, "-c", body]
    return argv


clear()
SV.child_argv = fake_child(SEGV)
try:
    res = r.run(stage("04o", "unused.py", reader="pylibCZIrw"))
finally:
    SV.child_argv = real_argv
chk("native crash: stage fails", res.ok, False)
chk("...report kept", bool(res.report), True)
data = json.load(open(res.report)) if res.report else {}
chk("...native_crash for 04o", (data.get("kind"), data.get("stage")), ("native_crash", "04o"))
chk("...fatal words", (data.get("native") or {}).get("fatal"), "Segmentation fault")

clear()
body = (f"import os, sys\nsys.path[:0] = [{os.path.join(REPO, 'app')!r}, {os.path.join(REPO, 'scripts')!r}]\n"
        f"os.environ['LS_REPORTS_DIR'] = {REPORTS!r}\n"
        "import problem_report as P, report_queue as Q\n"
        "try:\n    raise RuntimeError('child bug')\n"
        "except RuntimeError as e:\n    Q.save(P.from_exception(e, kind='stage_failure', stage='04o'))\n"
        "sys.exit(1)\n")
SV.child_argv = fake_child(body)
try:
    res = r.run(stage("04o", "unused.py", reader="pylibCZIrw"))
finally:
    SV.child_argv = real_argv
chk("child's own report found", bool(res.report), True)
data = json.load(open(res.report)) if res.report else {}
chk("...it is the child's", (data.get("kind"), (data.get("error") or {}).get("type")),
    ("stage_failure", "RuntimeError"))

clear()
SV.child_argv = fake_child("import sys; print('refused'); sys.exit(2)")
try:
    res = r.run(stage("04o", "unused.py", reader="pylibCZIrw"))
finally:
    SV.child_argv = real_argv
chk("child refusal: no report", (res.ok, res.report), (False, None))

print()
if failures:
    print(f"{len(failures)} FAILED: {failures}")
    sys.exit(1)
print("all passed")
