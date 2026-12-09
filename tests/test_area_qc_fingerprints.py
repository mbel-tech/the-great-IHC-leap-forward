"""The columns 05a appends for the ROI area check (plate_id, side, part,
roi_n, plate_interpolated) must not change the fingerprints that let 05c
crops and 06i pictures be kept: a study measured before the check, then
re-run through 05a, keeps its pictures. Also: 05d with nothing to check
still writes its CSV (header only), so the stage counts as done."""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, SCRIPTS)
import ls_overlay as LO  # noqa: E402

FAIL = []


def chk(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok:
        FAIL.append(msg)


old = [{"scene_uid": "F01_1a_s1", "marker": "Mk1", "region": "Dl_left",
        "kind": "poly", "area_um2": "1234.5", "sec_poly": "1 2;3 4;5 6"}]
new = [dict(old[0], plate_id="plate_010", side="left", part="1", roi_n="1",
            plate_interpolated="0")]
args = ([["a", "b"]], 7.5, None, {"scene_uid": "F01_1a_s1"}, None, "F01", "1a")
a = LO.data_fingerprint(args[0], args[1], old, *args[3:])
b = LO.data_fingerprint(args[0], args[1], new, *args[3:])
chk(a == b, "05c crop fingerprint ignores the area-check box columns")
moved = [dict(new[0], sec_poly="1 2;3 4;5 7")]
chk(LO.data_fingerprint(args[0], args[1], moved, *args[3:]) != a,
    "05c crop fingerprint still sees a moved outline")
# the old (pre-change) hash, byte for byte
chk(json.dumps(LO.box_signature(old)) ==
    json.dumps([sorted(b.items()) for b in old]),
    "box signature of an old box row is what was hashed before")
chk(LO.box_signature(new) == LO.box_signature(old),
    "box signature drops plate_id/side/part/roi_n/plate_interpolated")

src = open(os.path.join(SCRIPTS, "06i_detection_overlays.py"),
           encoding="utf-8").read()
chk("sorted(b.items()) for b in boxes" not in src
    and "LO.box_signature(boxes)" in src,
    "06i hashes boxes through ls_overlay.box_signature")

# 05d, nothing to check: header-only CSV
sys.path.insert(0, HERE)
from _fixture import use_temp_study, load_stage  # noqa: E402
import contextlib  # noqa: E402
import io  # noqa: E402
use_temp_study(acquisition={"layout": "paired", "markers": ["Mk1", "Mk2"]})
QC = load_stage("05d_roi_area_qc.py", name="lsstage_05d_empty_test")
with contextlib.redirect_stdout(io.StringIO()):
    rc = QC.main()
chk(rc == 0, "05d exits 0 with nothing to check")
chk(os.path.exists(QC.QC_CSV), "05d writes roi_area_qc.csv with nothing to check")
if os.path.exists(QC.QC_CSV):
    with open(QC.QC_CSV, newline="") as f:
        got = list(csv.reader(f))
    chk(len(got) == 1 and got[0] == QC.COLUMNS,
        "the empty report holds the header only")

sys.exit(1 if FAIL else 0)
