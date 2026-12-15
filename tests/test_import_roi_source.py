"""04q brings an accepted atlas proposal's source back from roi_regions.csv.

An ROI that started as an atlas proposal carries `roi_source`,
`roi_source_score` and `roi_source_iou` in the export. Importing that export
must give the polygon its `src`, `src_score` and `src_iou` again, so the next
export says the same thing. An export without the columns imports exactly as
before: no `src*` key at all.

Run:  python tests/test_import_roi_source.py
"""

import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from _fixture import use_temp_study  # noqa: E402

STUDY = use_temp_study()
_spec = importlib.util.spec_from_file_location(
    "q4", os.path.join(SCRIPTS, "04q_import_curation.py"))
Q = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(Q)

PLATES = [{"scene_uid": "A_s01a_sc00", "marker": "AF568", "plate_id": "plate_010",
           "plate_index": "9", "plate_fp": "", "plate_px": "100x200",
           "status": "registered", "favorite": "0",
           "view_rotation_deg": "0.0", "excluded": "0"}]
POLY = {"scene_uid": "A_s01a_sc00", "roi_kind": "roi", "roi_shape": "polygon",
        "region": "Dl", "part": "1", "sec_x": "15.00", "sec_y": "15.00",
        "sec_r": "", "roi_n": "1", "landmarks_at_draw": "0",
        "sec_poly": "10.00 10.00;20.00 10.00;20.00 20.00;10.00 20.00"}


def k_of(uid, marker):
    return 1.0


def test_source_comes_back():
    row = dict(POLY, roi_source="atlas_fit", roi_source_score="0.8312",
               roi_source_iou="0.912")
    state, _ = Q.build(PLATES, [], [row], k_of)
    pg = state["A_s01a_sc00"]["polys"][0]
    assert pg["src"] == "atlas_fit"
    assert abs(pg["src_score"] - 0.8312) < 1e-9
    assert abs(pg["src_iou"] - 0.912) < 1e-9


def test_landmark_source_has_no_score():
    row = dict(POLY, roi_source="landmarks", roi_source_score="", roi_source_iou="1")
    state, _ = Q.build(PLATES, [], [row], k_of)
    pg = state["A_s01a_sc00"]["polys"][0]
    assert pg["src"] == "landmarks"
    assert pg["src_score"] is None
    assert pg["src_iou"] == 1.0


def test_hand_drawn_row_in_a_new_export_has_no_source():
    row = dict(POLY, roi_source="", roi_source_score="", roi_source_iou="")
    state, _ = Q.build(PLATES, [], [row], k_of)
    pg = state["A_s01a_sc00"]["polys"][0]
    assert not any(k.startswith("src") for k in pg)


def test_old_export_without_columns():
    state, _ = Q.build(PLATES, [], [dict(POLY)], k_of)
    pg = state["A_s01a_sc00"]["polys"][0]
    assert not any(k.startswith("src") for k in pg)


if __name__ == "__main__":
    import _plainrun
    _plainrun.main(globals())
