"""A study with no treatment groups and no sampling sheet can finish Results.

Groups are optional: 06c, 06d and 06e build the spreadsheets with the
treatment left blank. 06b, the unblinding join, has nothing to join without a
sheet (it stops with "no workbook"), so it is Not used then - otherwise Results
could never reach Done and Next up would ask to unblind for good. A new study
also starts with no groups instead of the template's "<TREATMENT A>"/"<TREATMENT B>".

    python tests/test_no_groups_study.py
"""

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(REPO, "app"), os.path.join(REPO, "scripts"), HERE]

from _fixture import write_study                                # noqa: E402

TMP = tempfile.mkdtemp()
PATH = write_study(os.path.join(TMP, "s"))
os.environ["LS_CONFIG"] = PATH

import ls_paths                                                 # noqa: E402
import ls_sampling                                              # noqa: E402
import stages as S                                              # noqa: E402
import workflow as W                                            # noqa: E402

failures = []


def chk(name, got, want=True):
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {name:<66} {got!r}" + ("" if ok else f"  (wanted {want!r})"))
    if not ok:
        failures.append(name)


CFG = json.load(open(PATH))
CFG["source_dir"] = os.path.join(TMP, "slides")
os.makedirs(CFG["source_dir"], exist_ok=True)


def study(cfg=CFG):
    return W.Study(cfg["out_root"], ls_paths.Names(cfg["out_root"], ["AF568"], "multiplex"), cfg)


JOIN = S.BY_ID["join_sampling"]

ok, why = W.applies(JOIN, study())
chk("no sampling sheet: 06b is not used", ok, False)
chk("...and says why", "no sampling sheet" in why)
chk("...so Results does not count it", "join_sampling" in
    [sid for sid in W.screen_stages("results")
     if W.applies(S.BY_ID[sid], study())[0]], False)
chk("...and its row says Not used", W.state(JOIN, study()), "notused")

book = os.path.join(CFG["source_dir"], "sampling.xlsx")
open(book, "w").close()
chk("a sheet in the slides folder the study did not choose: not used",
    W.applies(JOIN, study())[0], False)
os.remove(book)

other = os.path.join(TMP, "chosen.csv")
open(other, "w").close()
cfg = json.loads(json.dumps(CFG))
cfg.setdefault("project", {}).setdefault("stage_options", {})["join_sampling"] = {"--xlsx": other}
chk("a sheet chosen for 06b (--xlsx): 06b is used", W.applies(JOIN, study(cfg))[0], True)
cfg["project"]["stage_options"]["join_sampling"]["--xlsx"] = os.path.join(TMP, "gone.xlsx")
chk("a chosen sheet that is not on disk: not used", W.applies(JOIN, study(cfg))[0], False)

for sid in ("excel_sample", "excel_slide", "build_results"):
    chk(f"the spreadsheets still run without groups: {sid}",
        W.applies(S.BY_ID[sid], study())[0], True)

import autodetect as AD                                         # noqa: E402
chk("a new study does not inherit the template's placeholder groups",
    "groups.order" in AD._TEMPLATE_ONLY, True)

print()
print("ALL PASS" if not failures else f"{len(failures)} FAILED")
sys.exit(1 if failures else 0)
