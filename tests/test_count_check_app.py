"""05e in the app: a Measure stage on request, and a Curate tab once its page exists.

What is guaranteed:
  - the stage is in Quantification, after 05c, needs 05c, and is never run by
    Run all remaining (Prepare builds curator pages, and this one waits on 05c);
  - the Count check tab appears only once the page is built, and never counts
    in Curate's progress or becomes "the next thing to do";
  - a stamped points export in the export folder counts as decided;
  - the page's storage key is mirrored into the project.

    python tests/test_count_check_app.py
"""

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(REPO, "app"), os.path.join(REPO, "scripts"), HERE]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from _fixture import write_study                                # noqa: E402

failures = []


def chk(name, got, want=True):
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {name:<70} {got!r}" + ("" if ok else f"  (wanted {want!r})"))
    if not ok:
        failures.append(name)


TMP = tempfile.mkdtemp()
PATH = write_study(os.path.join(TMP, "s"))
os.environ["LS_CONFIG"] = PATH
os.environ["LS_HOME"] = os.path.join(TMP, "home")

import json                                                     # noqa: E402
import ls_paths                                                 # noqa: E402
import stages as S                                              # noqa: E402
import workflow as W                                            # noqa: E402
import state as ST                                              # noqa: E402

CFG = json.load(open(PATH, encoding="utf-8"))
OUT = CFG["out_root"]


def study():
    markers = CFG.get("acquisition", {}).get("markers") or ["AF568", "AF488"]
    names = ls_paths.Names(OUT, markers, CFG.get("acquisition", {}).get("layout"))
    return W.Study(OUT, names, CFG)


st = S.BY_ID.get("count_check")
chk("the stage exists", st is not None)
order = [s.sid for s in S.STAGES]
chk("in 05c's group", st.group, S.BY_ID["detect"].group)
chk("after 05d and 05c", order.index("count_check") > max(order.index("roi_area_qc"),
                                                          order.index("detect")))
chk("needs 05c", st.needs, ["detect"])
chk("its page and sample are its outputs", sorted(st.outputs),
    ["count_check/count_check.html", "results/qc/count_check_sample.csv"])
chk("on the Measure screen", W.screen_of("count_check"), "measure")
chk("on request, never in Run all remaining", "count_check" in W.BY_HAND)
s0 = study()
chk("...not planned by Prepare", "count_check" in W.run_plan("prepare", s0)[0], False)
chk("...nor held there", "count_check" in W.run_plan("prepare", s0)[1], False)
chk("...nor by Measure", "count_check" in W.run_plan("measure", s0)[0], False)

print("--- the Curate tab ---")
chk("no tab before the page is built", "count_check" in W.curators(s0), False)
page = os.path.join(OUT, "count_check", "count_check.html")
os.makedirs(os.path.dirname(page), exist_ok=True)
open(page, "w").close()
s1 = study()
chk("a tab once it is built", W.curators(s1)[-1], "count_check")
chk("...but not one Curate's progress counts", "count_check" in W.required_curators(s1), False)
chk("Curate's progress is unchanged by it", W.step_progress("curate", s1),
    W.step_progress("curate", s0))
chk("not decided before an export", W.decided("count_check", s1), False)
stamp = "13.12.2026_10.00"
exp = os.path.join(CFG["export_dir"], stamp)
os.makedirs(exp, exist_ok=True)
open(os.path.join(exp, f"count_check_points_ann_{stamp}.csv"), "w").close()
chk("a stamped points export decides it", W.decided("count_check", study()), True)
chk("plain words", bool(W.PLAIN.get("count_check", "").strip()))
chk("curator help", "Click" in W.CURATOR_HELP.get("count_check", "")
    or "click" in W.CURATOR_HELP.get("count_check", ""))
chk("the page's storage key is mirrored", "ls_count_check_v1" in ST.KEYS)

print("--- 06m, the report ---")
rp = S.BY_ID.get("count_check_report")
chk("the report stage exists", rp is not None)
if rp is not None:
    chk("...in the same group, after 05e", (rp.group, order.index("count_check_report")
                                           > order.index("count_check")),
        (st.group, True))
    chk("...needs 05e", rp.needs, ["count_check"])
    chk("...its summary is its output", rp.outputs, ["results/qc/count_check_summary.csv"])
    chk("...on the Measure screen", W.screen_of("count_check_report"), "measure")
    chk("...on request, never in Run all remaining", "count_check_report" in W.BY_HAND)
    chk("...nor planned by Measure", "count_check_report" in W.run_plan("measure", s0)[0],
        False)
    chk("...an Open report button for its md", W.REPORTS.get("count_check_report"),
        ("Open report", os.path.join("results", "qc", "count_check_report.md")))
    chk("...plain words", bool(W.PLAIN.get("count_check_report", "").strip()))

print()
if failures:
    print(f"{len(failures)} FAILED: " + ", ".join(failures))
    sys.exit(1)
print("ALL PASS")
