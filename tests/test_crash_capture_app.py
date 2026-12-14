"""The window process's own failures leave problem reports (app/__main__.py, app/fault_log.py).

A worker thread's exception and an unraisable one are logged and kept as a
report, with no dialog. A native crash of the window leaves a faulthandler
file that the next start turns into a report; a clean exit leaves none.

Every folder here is a temp one: nothing reaches a real LOCALAPPDATA.

    python tests/test_crash_capture_app.py
"""

import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(REPO, "app"), os.path.join(REPO, "scripts"), HERE]

TMP = tempfile.mkdtemp(prefix="lscapapp_")
os.environ["LOCALAPPDATA"] = os.path.join(TMP, "lad")
os.environ["XDG_STATE_HOME"] = os.path.join(TMP, "lad")
os.environ["LS_REPORTS_DIR"] = os.path.join(TMP, "reports")
sys.argv = [sys.argv[0], "--self-test"]         # no dialog, whatever happens

_spec = importlib.util.spec_from_file_location("lsapp_main", os.path.join(REPO, "app", "__main__.py"))
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)

import crash_log                                                # noqa: E402
import fault_log                                                # noqa: E402
import report_queue as RQ                                       # noqa: E402

failures = []


def chk(name, got, want=True):
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {name:<62} {got!r}" + ("" if ok else f"  (wanted {want!r})"))
    if not ok:
        failures.append(name)


def kinds():
    return sorted(d["kind"] for _, d in RQ.pending())


saved = (sys.excepthook, threading.excepthook, sys.unraisablehook, sys.stderr)
try:
    M.install_hooks()
    M.install_hooks()
    chk("hooks installed (twice is fine)",
        (sys.excepthook is M._report, threading.excepthook is M._thread_report,
         sys.unraisablehook is M._unraisable_report), (True, True, True))
    sys.stderr = io.StringIO()

    def worker():
        raise ValueError("AB12_1a went wrong")
    t = threading.Thread(target=worker, name="slide-reader")
    t.start()
    t.join()
    chk("thread exception: one report", kinds(), ["thread_exception"])
    with open(crash_log.crash_log_path(), encoding="utf-8") as fh:
        log = fh.read()
    chk("...and in the crash log with the thread's name", "In slide-reader" in log)
    chk("...report has no slide name", "AB12" in json.dumps(RQ.pending()), False)

    t = threading.Thread(target=lambda: sys.exit(0))
    t.start()
    t.join()
    chk("SystemExit in a thread: nothing", kinds(), ["thread_exception"])

    class Bad:
        def __del__(self):
            raise RuntimeError("in del")
    b = Bad()
    del b
    chk("unraisable: logged, no report", kinds(), ["thread_exception"])
    with open(crash_log.crash_log_path(), encoding="utf-8") as fh:
        chk("...but in the crash log", "in del" in fh.read())

    try:
        1 / 0
    except ZeroDivisionError as e:
        M._report(type(e), e, e.__traceback__)
    chk("excepthook: python_exception report", "python_exception" in kinds())
finally:
    sys.excepthook, threading.excepthook, sys.unraisablehook, sys.stderr = saved

print("--- native crash of the window, seen on the next start ---")
for p, _ in RQ.pending():
    RQ.remove(p)
child = (f"import sys, os\nsys.path[:0] = [{os.path.join(REPO, 'app')!r}, {os.path.join(REPO, 'scripts')!r}]\n"
         "import fault_log, faulthandler\nprint(fault_log.enable())\nsys.stdout.flush()\n"
         "faulthandler._sigsegv()\n")
env = dict(os.environ)
env.pop("PYTHONFAULTHANDLER", None)
out = subprocess.run([sys.executable, "-c", child], env=env, capture_output=True, text=True)
left = out.stdout.strip()
chk("crashing process left its fault file", os.path.exists(left) and os.path.getsize(left) > 0)
kept = fault_log.collect()
chk("collect: one native report", kinds(), ["native_crash"])
data = RQ.pending()[0][1] if RQ.pending() else {}
chk("...with the fatal words", (data.get("native") or {}).get("fatal"), "Segmentation fault")
chk("...and the file is gone", os.path.exists(left), False)
chk("collect again: nothing new", (fault_log.collect(), len(RQ.pending())), ([], 1))
lived = fault_log.fault_log_path(pid=999998)
with open(lived, "w") as fh:
    fh.write("Current thread 0x1 (most recent call first):\n  File \"x.py\", line 1 in f\n")
chk("a dump without a fatal line is no crash", (fault_log.collect(), len(RQ.pending()),
                                                os.path.exists(lived)), ([], 1, False))

clean = ("import sys\n"
         f"sys.path[:0] = [{os.path.join(REPO, 'app')!r}, {os.path.join(REPO, 'scripts')!r}]\n"
         "import fault_log\nprint(fault_log.enable())\n")
out = subprocess.run([sys.executable, "-c", clean], env=env, capture_output=True, text=True)
chk("clean exit removes its fault file", os.path.exists(out.stdout.strip()), False)

empty = fault_log.fault_log_path(pid=999999)
open(empty, "w").close()
chk("empty leftover: no report", (fault_log.collect(), os.path.exists(empty)), ([], True))
old = __import__("time").time() - 8 * 86400
os.utime(empty, (old, old))
fault_log.collect()
chk("old empty leftover removed", os.path.exists(empty), False)

print()
if failures:
    print(f"{len(failures)} FAILED: {failures}")
    sys.exit(1)
print("all passed")
