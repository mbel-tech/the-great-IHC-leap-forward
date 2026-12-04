"""Set up > ROI pictures for articles: the treatment-column list and the region colours.

Run:  python tests/test_roi_pictures_ui.py
"""
import csv
import json
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, os.path.join(REPO, "app"))
sys.path.insert(0, os.path.join(REPO, "tests"))

from _fixture import write_study                                # noqa: E402

TMP = tempfile.mkdtemp()
PATH = write_study(TMP, sampling={"id_column": "Fish", "group_columns": ["Treatment", "Tank"]})
os.environ["LS_CONFIG"] = PATH
os.environ.pop("LS_CONFIG_STRICT", None)
with open(PATH, encoding="utf-8") as fh:
    CFG = json.load(fh)

try:
    from PySide6.QtWidgets import QApplication                  # noqa: E402
    import config_dialog as CD                                  # noqa: E402
except ImportError as exc:
    print("SKIP the window (%s)" % exc)
    sys.exit(0)

app = QApplication.instance() or QApplication([])
FAILED = 0


def check(what, got, want=True):
    global FAILED
    ok = got == want
    FAILED += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {what:66s} {got!r}" + ("" if ok else f"  (wanted {want!r})"))


ref = os.path.join(CFG["out_root"], "reformatted")
os.makedirs(ref, exist_ok=True)
stamp = "04.12.2026_06.00"


def write(name, header, rows):
    with open(os.path.join(ref, name), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


write(f"roi_plates_{stamp}.csv", ["scene_uid", "favorite"], [["A", "1"], ["B", "0"]])
write(f"roi_landmarks_{stamp}.csv", ["scene_uid"], [])
write(f"roi_regions_{stamp}.csv", ["scene_uid", "roi_kind", "region"],
      [["A", "roi", "Vv"], ["A", "roi", "Dm"], ["A", "background", "__background__"],
       ["B", "roi", "Dl"]])

import ls_roi_pictures as RP                                    # noqa: E402
check("regions listed are the favourites' ROIs only", RP.export_regions([ref]), ["Dm", "Vv"])
check("no export, no regions", RP.export_regions([os.path.join(TMP, "nothing")]), [])

keys = [k.path for k in CD.LC.SPEC if k.path.startswith("roi_pictures.")]
form = CD.SettingsForm(REPO, path=PATH, keys=keys)
combo = form.widgets["roi_pictures.group_column"]
check("treatment columns offered from Match the sheet",
      [combo.itemText(i) for i in range(combo.count())], ["", "Treatment", "Tank"])
rc = form.widgets["roi_pictures.region_colours"]
check("one colour button per favourite region", sorted(rc.buttons), ["Dm", "Vv"])
check("untouched, nothing is stored", form.rows["roi_pictures.region_colours"][1](), None)
rc.picked["Vv"] = "#123456"
check("a picked colour is stored", form.rows["roi_pictures.region_colours"][1](),
      {"Vv": "#123456"})
check("scale bar ticked by default", form.widgets["roi_pictures.scale_bar"].isChecked())
combo.setCurrentText("Tank")
check("the chosen column is stored", form.rows["roi_pictures.group_column"][1](), "Tank")

print("ALL PASS" if not FAILED else f"FAILED: {FAILED}")
sys.exit(1 if FAILED else 0)
