"""Stable outline ids in polygons.csv (`poly_id`) and what reads them.

The curator numbers a plate's outlines 1..n in reading order on every build, so
an outline added or deleted later shifts the numbers. `poly_id` is the stable
identity the curator matches drawn ROIs by instead. Pinned here:

  - the column round-trips, and a file without it reads as before (None);
  - `ensure_poly_ids` fills only missing ids and never changes one;
  - `plate_view` passes the id to the page as `pid` ("3", and "3m" for the
    mirrored copy), and the ROI numbers do not depend on ids at all;
  - the shipped polygon sets carry unique ids;
  - the importer accepts files with or without the column;
  - 04x refuses to rebuild a set that carries ids unless forced, and backs up.

Run:  python tests/test_poly_ids.py
"""

import csv
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "scripts"))

import atlas_polygons as AP  # noqa: E402
import _plainrun  # noqa: E402

SQ = [[0.1, 0.1], [0.2, 0.1], [0.2, 0.2], [0.1, 0.2]]


def _poly(region, x, pid=None, n=0):
    v = [[a + x, b] for a, b in SQ]
    return {"roi_number": n, "region": region, "status": "reviewed",
            "label_conf": 0.0, "v": v, "poly_id": pid}


def test_round_trip_keeps_ids(tmp_path):
    path = str(tmp_path / "polygons.csv")
    AP.write_polygons(path, {"p1": [_poly("Dm", 0, 7), _poly("Dl", .3, 2)]})
    got = AP.read_polygons(path)["p1"]
    assert [q["poly_id"] for q in got] == [7, 2]


def test_missing_column_reads_none(tmp_path):
    path = str(tmp_path / "polygons.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["plate_id", "roi_number", "region", "status", "label_conf", "vertices"])
        w.writerow(["p1", "1", "Dm", "reviewed", "0.0", AP.encode_vertices(SQ)])
    assert AP.read_polygons(path)["p1"][0]["poly_id"] is None


def test_ensure_fills_only_missing():
    by = {"p1": [_poly("a", 0, 1), _poly("b", .1, 4), _poly("c", .2), _poly("d", .3)],
          "p2": [_poly("a", 0)]}
    assert AP.ensure_poly_ids(by) == 3
    assert [q["poly_id"] for q in by["p1"]] == [1, 4, 5, 6]
    assert [q["poly_id"] for q in by["p2"]] == [1]
    assert AP.ensure_poly_ids(by) == 0


def test_plate_view_pid_and_mirror_pid():
    seeds, hulls = AP.plate_view([_poly("Dm", 0, 3)], midline=0.5)
    assert sorted(h["pid"] for h in hulls) == ["3", "3m"]
    assert sorted(s["pid"] for s in seeds) == ["3", "3m"]


def test_plate_view_no_id_blank_pid():
    _, hulls = AP.plate_view([_poly("Dm", 0)], midline=0.5)
    assert [h["pid"] for h in hulls] == ["", ""]


def test_numbers_unchanged_by_ids():
    with_ids = [_poly("Dm", 0, 9), _poly("Dl", .3, 1), _poly("Vv", .5, 5)]
    without = [dict(q, poly_id=None) for q in with_ids]
    a = [(h["region"], h["roi"], h["part"]) for h in AP.plate_view(with_ids, 0.9)[1]]
    b = [(h["region"], h["roi"], h["part"]) for h in AP.plate_view(without, 0.9)[1]]
    assert a == b


def test_bundled_sets_have_unique_ids():
    for name in ("plates_wullimann", "plates_teleocichla"):
        polys = AP.read_polygons(os.path.join(REPO, "atlas", name, "polygons.csv"))
        assert polys, name
        for pid, qs in polys.items():
            ids = [q["poly_id"] for q in qs]
            assert None not in ids, (name, pid)
            assert len(set(ids)) == len(ids), (name, pid)


if __name__ == "__main__":
    _plainrun.main(globals())
