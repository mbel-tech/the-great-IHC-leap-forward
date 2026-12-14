"""Problem reports kept on this computer (app/report_queue.py).

    python tests/test_report_queue.py
"""

import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(REPO, "app"), os.path.join(REPO, "scripts")]

FOLDER = tempfile.mkdtemp()
os.environ["LS_REPORTS_DIR"] = FOLDER

import problem_report as PRP                                    # noqa: E402
import report_queue as Q                                        # noqa: E402

FAILS = []


def chk(name, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
    if not ok:
        FAILS.append(name)


def report(n, stage="04o"):
    try:
        raise ValueError(f"case {n}")
    except ValueError as e:
        r = PRP.from_exception(e, kind="stage_failure", stage=stage)
    r["fingerprint"] = f"{n:012x}"
    return r


chk("folder is the override", Q.reports_dir(), FOLDER)
p1 = Q.save(report(1))
chk("saved inside", os.path.dirname(p1), FOLDER)
p1b = Q.save(report(1))
chk("same fingerprint same file", p1b, p1)
with open(p1) as fh:
    chk("count bumped", json.load(fh)["count"], 2)
chk("one pending", len(Q.pending()), 1)

t0 = time.time() - 1
p2 = Q.save(report(2, stage="05c"))
chk("find by stage and time", Q.find("05c", t0), p2)
chk("find other stage", Q.find("06a", t0), None)
chk("find too late", Q.find("05c", time.time() + 60), None)

for n in range(3, 25):
    Q.save(report(n))
chk("capped at 20", len(Q.pending()), Q.MAX_REPORTS)
chk("oldest dropped", os.path.exists(p1), False)

old = Q.pending()[-1][0]
past = time.time() - 31 * 86400
os.utime(old, (past, past))
chk("expired pruned", old in [p for p, _ in Q.pending()], False)

newest, data = Q.pending()[0]
chk("newest first", data["fingerprint"], f"{24:012x}")
Q.remove(newest)
chk("removed", os.path.exists(newest), False)

dest = os.path.join(tempfile.mkdtemp(), "report.json")
path, _ = Q.pending()[0]
chk("save copy clean", Q.save_copy(path, dest), [])
chk("copy written", os.path.exists(dest), True)
bad = report(99)
bad["error"]["message_shape"] = "C:\\Users\\x"
pb = Q.save(bad)
dest2 = dest + ".2"
reasons = Q.save_copy(pb, dest2)
chk("leaky copy refused", bool(reasons), True)
chk("nothing written", os.path.exists(dest2), False)

chk("broken file ignored", (open(os.path.join(FOLDER, "report-zzz.json"), "w").write("{"),
                            all(isinstance(d, dict) for _, d in Q.pending()))[1], True)

os.environ["LS_REPORTS_DIR"] = "off"
chk("off: no folder", Q.reports_dir(), None)
chk("off: nothing saved", Q.save(report(100)), None)
chk("off: nothing pending", Q.pending(), [])
os.environ["LS_REPORTS_DIR"] = FOLDER

print()
if FAILS:
    print(f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1)
print("all passed")
