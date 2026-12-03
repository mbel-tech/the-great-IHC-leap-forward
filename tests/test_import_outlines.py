"""04q folds the curator's exported tissue outlines back into the seed state."""

import csv
import json
import os
import sys

HERE_ = __import__("os").path.dirname(__import__("os").path.abspath(__file__))
__import__("sys").path.insert(0, HERE_)
import _plainrun  # noqa: E402
try:
    import pytest  # noqa: E402
except ImportError:
    pytest = _plainrun

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from _fixture import temp_study, load_stage  # noqa: E402


def write(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def test_outline_round_trip(tmp_path):
    with temp_study():
        Q = load_stage("04q_import_curation.py")
        d = tmp_path / "exp"
        d.mkdir()
        stamp = "03.12.2026_16.00"
        pl = d / f"roi_plates_{stamp}.csv"
        write(pl, ["scene_uid", "marker", "plate_index", "plate_id", "status"],
              [["A_s1", "M", "0", "", "plate_only"]])
        write(d / f"roi_landmarks_{stamp}.csv", ["scene_uid"], [])
        write(d / f"roi_regions_{stamp}.csv", ["scene_uid", "roi_shape", "roi_kind"], [])
        write(d / f"tissue_outlines_{stamp}.csv",
              ["study", "scene_uid", "ring", "status", "edited", "src", "poly"],
              [["s", "A_s1", "0", "corrected", "1", "auto", "10 10;100 10;100 100;10 100"],
               ["s", "A_s1", "1", "corrected", "1", "auto", "150 150;200 150;200 200"],
               ["s", "B_s2", "0", "checked", "0", "auto", "5 5;50 5;50 50"]])
        out = tmp_path / "seed.json"
        rc = Q.main(["--plates", str(pl), "--landmarks", str(d / f"roi_landmarks_{stamp}.csv"),
                     "--regions", str(d / f"roi_regions_{stamp}.csv"),
                     "--out", str(out), "--write", "--no-rgb"])
        assert rc == 0
        got = json.loads(out.read_text())
        recs = next(iter(got["_studies"].values()))
        a = recs["A_s1"]["outline"]
        assert a["status"] == "corrected" and a["edited"] is True and a["frame"] == 256
        assert a["rings"][0] == [10, 10, 100, 10, 100, 100, 10, 100]
        assert len(a["rings"]) == 2
        # A section with only an outline in the export still gets it.
        assert recs["B_s2"]["outline"]["status"] == "checked"


def test_no_outline_file_is_fine(tmp_path):
    with temp_study():
        Q = load_stage("04q_import_curation.py")
        assert Q.outlines_file({"plates": str(tmp_path / "roi_plates.csv")}) is None
        assert Q.outlines([{"scene_uid": "x", "poly": "1 1;2 2"}]) == {}


if __name__ == "__main__":
    _plainrun.main(globals())
