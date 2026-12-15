"""Stop now: a running stage stops at its next safe point, and says so.

A long Prepare stage (thousands of sections) could only be stopped after it
finished, or by its drive dropping. Stop now creates the run's stop file and
kills nothing; the stage notices it between slides (ls_drive.per_slide) or
between sections (ls_parallel's workers), keeps what it finished and ends. The
run is a stop, not a failure, and says it stopped before it finished.

Run:  python tests/test_stop_now.py
"""

import json
import os
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "app"))
sys.path.insert(0, os.path.join(REPO, "scripts"))
os.environ.setdefault("LS_REPORT_URL", "off")
os.environ.setdefault("LS_REPORTS_DIR", tempfile.mkdtemp(prefix="lsstop-reports-"))

import runner as R                                          # noqa: E402
import supervise as SV                                      # noqa: E402

failures = []


def chk(name, got, want):
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {name:60} {got!r}")
    if not ok:
        failures.append(name)


DR = SV._drive_module()

# ------------------------------------------------------------- per_slide
with tempfile.TemporaryDirectory() as tmp:
    before = os.environ.pop("LS_STOP_FILE", None)
    before_watch = os.environ.get("LS_WATCH")
    os.environ["LS_WATCH"] = tmp                    # a drive that is there
    stop = os.path.join(tmp, "stop.flag")
    os.environ["LS_STOP_FILE"] = stop
    ran = []
    chk("no stop file: the unit runs", DR.per_slide(lambda: ran.append(1) or 7, label="a"), 7)
    open(stop, "w").close()
    try:
        DR.per_slide(lambda: ran.append(2), label="slide b")
        raised = None
    except DR.Stopped as e:
        raised = str(e)
    chk("stop file there: the next unit does not start", ran, [1])
    chk("...and Stopped says it was asked for", raised, f"{DR.STOP_ASKED}, before slide b")
    os.environ.pop("LS_STOP_FILE")
    if before is not None:
        os.environ["LS_STOP_FILE"] = before
    if before_watch is None:
        os.environ.pop("LS_WATCH", None)
    else:
        os.environ["LS_WATCH"] = before_watch

# ------------------------------------------------------------- the runner, in process
with tempfile.TemporaryDirectory() as tmp:
    cfg_path = os.path.join(tmp, "config.json")
    out = os.path.join(tmp, "out")
    os.makedirs(out)
    with open(cfg_path, "w", encoding="utf-8") as fh:
        json.dump({"out_root": out}, fh)
    scripts = os.path.join(tmp, "scripts")
    os.makedirs(scripts)
    # A reader-like stage: one file per slide, each written whole.
    with open(os.path.join(scripts, "95_slides.py"), "w", encoding="utf-8") as fh:
        fh.write("import os, sys, time\n"
                 f"sys.path.insert(0, {os.path.join(REPO, 'scripts')!r})\n"
                 "import ls_io\n"
                 "DR = ls_io.drive_module()\n"
                 "def main():\n"
                 "    out = os.environ['LS_OUT']\n"
                 "    for i in range(20):\n"
                 "        def unit(i=i):\n"
                 "            time.sleep(0.05)\n"
                 "            with open(os.path.join(out, f'slide{i}.txt'), 'w') as f:\n"
                 "                f.write('done')\n"
                 "        DR.per_slide(unit, label=f'slide {i}')\n"
                 "    return 0\n")
    # A stage that stops by itself on the stop file and returns 1 (ls_parallel's way).
    with open(os.path.join(scripts, "94_own.py"), "w", encoding="utf-8") as fh:
        fh.write("import os, time\n"
                 "def main():\n"
                 "    for i in range(200):\n"
                 "        s = os.environ.get('LS_STOP_FILE')\n"
                 "        if s and os.path.exists(s):\n"
                 "            print('!! STOPPED on request: what was finished is kept.')\n"
                 "            return 1\n"
                 "        time.sleep(0.02)\n"
                 "    return 0\n")

    class Slides:
        sid, title, script, cli_only, argv = "slides", "Slides", "95_slides.py", None, []

    class Own:
        sid, title, script, cli_only, argv = "own", "Own", "94_own.py", None, []

    before_watch = os.environ.get("LS_WATCH")
    os.environ["LS_WATCH"] = out
    os.environ["LS_OUT"] = out
    r = R.Runner(scripts, cfg_path)
    res = {}

    def go(stage):
        res["r"] = r.run(stage, on_line=lambda ln: None)

    th = threading.Thread(target=go, args=(Slides(),), daemon=True)
    th.start()
    end = time.time() + 10
    while not os.path.exists(os.path.join(out, "slide2.txt")) and time.time() < end:
        time.sleep(0.01)
    r.request_stop()
    th.join(15)
    got = res.get("r")
    done = sorted(f for f in os.listdir(out) if f.startswith("slide"))
    chk("Stop now ends the stage", th.is_alive(), False)
    chk("...as a stopped run, not ok", (got.ok, got.stopped) if got else None, (False, True))
    chk("...stopped before it finished, not in a drive wait",
        (got.error, got.record_error()) if got else None, (SV.STOPPED, SV.STOPPED))
    chk("...after a few slides, not all of them", 3 <= len(done) < 20, True)
    chk("...every slide it wrote is whole",
        all(open(os.path.join(out, f)).read() == "done" for f in done), True)
    chk("...no problem report for a stop", got.report if got else "?", None)

    # The next run is not stopped by the last one's request.
    for f in done:
        os.remove(os.path.join(out, f))
    go(Slides())
    chk("the next run runs to the end", (res["r"].ok, len(os.listdir(out))), (True, 20))

    th = threading.Thread(target=go, args=(Own(),), daemon=True)
    th.start()
    time.sleep(0.2)
    r.request_stop()
    th.join(15)
    got = res.get("r")
    chk("a stage that stops itself on the file is a stop too",
        (got.ok, got.stopped, got.error) if got else None, (False, True, SV.STOPPED))

    # Nothing is running: a request is a no-op, and does not stop the next run.
    r.request_stop()
    go(Own())
    chk("a request with nothing running is forgotten", res["r"].ok, True)

    if before_watch is None:
        os.environ.pop("LS_WATCH", None)
    else:
        os.environ["LS_WATCH"] = before_watch
    os.environ.pop("LS_OUT", None)

# ------------------------------------------------------------- the child's verdict
res = R.StageResult("x", False, 1.0, "", f"{SV.STOPPED} (its process ended with exit 1)",
                    stopped=True)
chk("a supervised child's stop is recorded with its own words",
    res.record_error(), f"{SV.STOPPED} (its process ended with exit 1)")
res = R.StageResult("x", False, 1.0, "", SV.STOPPED_IN_PAUSE, stopped=True)
chk("a stop in a drive wait still says so", res.record_error(), SV.STOPPED_IN_PAUSE)

print()
print("ALL PASS" if not failures else f"{len(failures)} FAILED: {failures}")
sys.exit(1 if failures else 0)
