"""04x cannot throw away outlines a person edited.

A plate set with a change list (changes.csv: written by the Atlas curator, and
by `04x --import-review`) has hand edits in polygons.csv. Rebuilding it from the
book's OCR would wipe them, so 04x refuses unless --force, and backs up first.
A merged review gets ids above every id its plate had, never reused ones.

Run:  python tests/test_04x_guard.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "scripts"))

from _fixture import use_temp_study  # noqa: E402
use_temp_study(atlas_source="wullimann1996")
from _fixture import load_stage  # noqa: E402
import atlas_polygons as AP  # noqa: E402
import _plainrun  # noqa: E402

X = load_stage("04x_wullimann_polygons.py", "x04g")
SQ = [[0.1, 0.1], [0.2, 0.1], [0.2, 0.2], [0.1, 0.2]]


def _set(tmp_path, edited):
    d = tmp_path / "atlas" / "plates_wullimann"
    d.mkdir(parents=True)
    AP.write_polygons(str(d / "polygons.csv"), {"p1": [
        {"roi_number": 1, "region": "Dm", "status": "reviewed", "label_conf": 0.0, "v": SQ, "poly_id": 4}]})
    if edited:
        X.log_changes(str(d), [{"time": "t", "plate_id": "p1", "poly_id": 4, "kind": "rename",
                                "old_name": "Om", "new_name": "Dm"}])
    return str(d)


def test_unedited_set_may_rebuild(tmp_path):
    assert X.guard_rebuild(_set(tmp_path, False), False) is None


def test_rebuild_refused_on_edited_set(tmp_path, capsys):
    d = _set(tmp_path, True)
    before = open(os.path.join(d, "polygons.csv")).read()
    assert X.guard_rebuild(d, False) == 2
    assert "Atlas curator" in capsys.readouterr().out
    assert open(os.path.join(d, "polygons.csv")).read() == before


def test_force_backs_up_first(tmp_path):
    d = _set(tmp_path, True)
    assert X.guard_rebuild(d, True) is None
    backups = os.path.join(os.path.dirname(d), "_backups")
    (one,) = os.listdir(backups)
    assert one.startswith("plates_wullimann_")
    assert sorted(os.listdir(os.path.join(backups, one))) == ["changes.csv", "polygons.csv"]


def test_import_review_new_ids_and_logged(tmp_path):
    d = _set(tmp_path, False)
    review = str(tmp_path / "review.csv")
    AP.write_polygons(review, {"p1": [
        {"roi_number": 0, "region": "Dm", "status": "reviewed", "label_conf": 0.0, "v": SQ, "poly_id": None},
        {"roi_number": 0, "region": "Dl", "status": "reviewed", "label_conf": 0.0,
         "v": [[x + .3, y] for x, y in SQ], "poly_id": None}]})
    X.import_review(d, review)
    ids = sorted(q["poly_id"] for q in AP.read_polygons(os.path.join(d, "polygons.csv"))["p1"])
    assert ids == [5, 6]
    assert X.edited_set(d)


if __name__ == "__main__":
    _plainrun.main(globals())
