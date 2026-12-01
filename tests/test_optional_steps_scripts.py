"""Optional steps, in the stage scripts: a step switched off is passed by, even
with the files an earlier run left on the drive.

Run:  python tests/test_optional_steps_scripts.py
"""
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from _fixture import private_home, temp_study, load_stage  # noqa: E402

private_home()
fails = 0


def chk(label, got, want=True):
    global fails
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {label:66} {'' if ok else f'{got!r} != {want!r}'}")
    if not ok:
        fails += 1


def write(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def masks(RF, uid):
    """An artifact mask and a censor mask for `uid`, as 04g and 04j leave them."""
    import numpy as np
    from PIL import Image
    for sub, suffix in (("artifacts", "_artifact.png"), ("censor", "_censor.png")):
        p = os.path.join(RF.OUT_ROOT, sub, uid + suffix)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        Image.fromarray(np.full((8, 8), 255, np.uint8)).save(p)


PAIRED = {"acquisition": {"layout": "paired", "channels": [],
                          "markers": ["AF568", "AF488"]}}
UID = "LS01_s01b_sc00"


def study_with(steps):
    return temp_study(steps=steps, **PAIRED)


print("--- 04a: every step on (the fixture's default) ---")
with temp_study(**PAIRED):
    RF = load_stage("04a_reformat.py")
    masks(RF, UID)
    write(RF.CANDIDATES_CSV, [{"uid": UID, "proposed": "1", "reason": "no tissue"}])
    chk("the artifact mask is read", RF.load_artifact(UID, (8, 8)) is not None, True)
    chk("the censor mask is read", RF.load_censor(UID, (8, 8)) is not None, True)
    chk("04f's proposals are the exclusions",
        sorted(RF.load_overrides(RF.marker_paths("AF488"))[1]), [UID])

print("--- 04a: all three switched off, the files still on the drive ---")
with study_with({"mask_artifacts": False, "censor_clipped": False,
                 "propose_exclusions": False}):
    RF = load_stage("04a_reformat.py")
    masks(RF, UID)
    write(RF.CANDIDATES_CSV, [{"uid": UID, "proposed": "1", "reason": "no tissue"}])
    chk("the artifact mask is passed by", RF.load_artifact(UID, (8, 8)), None)
    chk("the censor mask is passed by", RF.load_censor(UID, (8, 8)), None)
    chk("no proposal is applied", RF.load_overrides(RF.marker_paths("AF488"))[1], {})

print("--- a config that says nothing: the output folder answers ---")
with temp_study(steps={}, **PAIRED):
    RF = load_stage("04a_reformat.py")
    masks(RF, UID)
    chk("never ran 04g (no summary): off, a stray mask is passed by",
        RF.load_artifact(UID, (8, 8)), None)
    write(os.path.join(RF.OUT_ROOT, "artifacts", "artifact_summary.csv"),
          [{"scene_uid": UID}])
    chk("04g's summary is there: the study ran it, and it stays on",
        RF.load_artifact(UID, (8, 8)) is not None, True)

print("--- 04m: with censoring off no section is set aside or unmeasured ---")
with study_with({"censor_clipped": False}):
    DS = load_stage("04m_sections_dataset.py")
    chk("no analysis-set row: in the set", DS.fate(None), ("analysis_set", ""))
    chk("a row an earlier run left saying 'out' is not consulted",
        DS.fate({"in_analysis_set": "0", "reason": "12% clipped"}), ("analysis_set", ""))
with study_with({"censor_clipped": True}):
    DS = load_stage("04m_sections_dataset.py")
    chk("on: set aside as before",
        DS.fate({"in_analysis_set": "0", "reason": "12% clipped"}),
        ("censored_out", "12% clipped"))

print()
print("ALL PASS" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
