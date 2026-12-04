"""Cutting a scene in two (ls_split): the line, the two halves, the record.

A scene that holds two tissue sections is cut in the ROI curator along a
polyline from one edge of the picture to the other. Everything after that
depends on three things being exact, so they are pinned here:

  * the two halves cover the scene rectangle with no pixel in both and none
    in neither, at every raster they are drawn on;
  * which half is "1" follows the rule the owner was told: the upper one,
    or the left one when the cut runs top to bottom;
  * a study with no cuts gets its scene rows back untouched - not equal,
    the SAME rows with no new keys - because studies already started must
    stay byte-identical.

Run:  python tests/test_split_geometry.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
sys.path.insert(0, HERE)

import numpy as np                                          # noqa: E402

import ls_split as SP                                       # noqa: E402

import _plainrun                                            # noqa: E402


def _area(poly):
    x = np.array([p[0] for p in poly], float)
    y = np.array([p[1] for p in poly], float)
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def _centroid(poly):
    return np.mean(np.array(poly, float), axis=0)


def test_straight_horizontal_cut():
    p1, p2 = SP.half_polygons([(0, 40), (100, 40)], 100, 80)
    assert abs(_area(p1) - 4000) <= 1 and abs(_area(p2) - 4000) <= 1
    assert _centroid(p1)[1] < 40 < _centroid(p2)[1]


def test_vertical_cut_left_is_one():
    p1, p2 = SP.half_polygons([(30, 0), (30, 80)], 100, 80)
    assert _centroid(p1)[0] < 30 < _centroid(p2)[0]


def test_line_drawn_backwards_same_numbering():
    a = SP.half_polygons([(0, 40), (100, 40)], 100, 80)
    b = SP.half_polygons([(100, 40), (0, 40)], 100, 80)
    assert _centroid(a[0])[1] < 40 and _centroid(b[0])[1] < 40


def test_short_line_extended():
    line = SP.extend_to_edges([(10, 40), (90, 42)], 100, 80)
    xs = [p[0] for p in line]
    assert min(xs) == 0 and max(xs) == 100
    assert len(line) == 2


def test_polyline_detour():
    line = [(0, 40), (40, 40), (50, 20), (60, 40), (100, 40)]
    m1 = SP.half_mask(line, (100, 80), 1)
    m2 = SP.half_mask(line, (100, 80), 2)
    assert m1.shape == (80, 100)
    assert not (m1 & m2).any() and (m1 | m2).all()
    # the notch above the line belongs to the lower half
    assert m2[30, 50] and m1[10, 50]


def test_mask_at_another_raster():
    line = [(0, 40), (100, 40)]
    m1 = SP.half_mask(line, (100, 80), 1, shape=(8, 10))
    assert m1[:4].all() and not m1[4:].any()


def test_mask_through_a_mapping():
    # a raster at twice the overview's resolution, offset by nothing
    line = [(0, 40), (100, 40)]
    m1 = SP.half_mask(line, (100, 80), 1, shape=(160, 200),
                      to_overview=lambda x, y: (x / 2.0, y / 2.0))
    assert m1[79].all() and not m1[80].any()


def test_self_crossing_refused():
    try:
        SP.extend_to_edges([(0, 10), (100, 70), (100, 10), (0, 70)], 100, 80)
    except SP.SplitError:
        return
    raise AssertionError("a self-crossing line was accepted")


def test_one_point_refused():
    try:
        SP.extend_to_edges([(10, 10)], 100, 80)
    except SP.SplitError:
        return
    raise AssertionError("a single point was accepted")


ROWS = [{"scene_uid": "LS1_s01a_sc00", "file": "LS1_1a.czi", "scene_index": "0"},
        {"scene_uid": "LS1_s01a_sc01", "file": "LS1_1a.czi", "scene_index": "1"},
        {"scene_uid": "LS1_s01a_sc02", "file": "LS1_1a.czi", "scene_index": "2"}]


def _rec():
    return {"version": 1, "cuts": {"LS1_s01a_sc01": {
        "line_overview_px": [[0, 40], [100, 40]], "overview_size": [100, 80],
        "halves": ["LS1_s01a_sc01-1", "LS1_s01a_sc01-2"]}}}


def test_expand_identity_without_cuts():
    out = SP.expand_scene_rows(ROWS, {"version": 1, "cuts": {}})
    assert out == ROWS and all(a is b for a, b in zip(out, ROWS))
    assert all("split_of" not in r for r in out)
    assert SP.expand_scene_rows(ROWS, None) == ROWS


def test_expand_and_collapse_roundtrip():
    out = SP.expand_scene_rows([dict(r) for r in ROWS], _rec())
    assert [r["scene_uid"] for r in out] == [
        "LS1_s01a_sc00", "LS1_s01a_sc01-1", "LS1_s01a_sc01-2", "LS1_s01a_sc02"]
    assert out[1]["split_of"] == "LS1_s01a_sc01" and out[2]["split_part"] == 2
    assert out[1]["scene_index"] == "1"
    parents, halves = SP.collapse_rows(out)
    assert [r["scene_uid"] for r in parents] == [r["scene_uid"] for r in ROWS]
    assert "split_of" not in parents[1]
    assert [h["scene_uid"] for h in halves["LS1_s01a_sc01"]] == [
        "LS1_s01a_sc01-1", "LS1_s01a_sc01-2"]


def test_names():
    assert SP.parent_of("LS1_s01a_sc01-2") == "LS1_s01a_sc01"
    assert SP.parent_of("LS1_s01a_sc01") is None
    assert SP.part_of("LS1_s01a_sc01-2") == 2
    assert SP.halves_of(_rec(), "LS1_s01a_sc01") == ["LS1_s01a_sc01-1", "LS1_s01a_sc01-2"]
    assert SP.halves_of(_rec(), "LS1_s01a_sc00") == []


def test_record_roundtrip(tmp_path):
    out_root = str(tmp_path)
    assert SP.load(out_root) == {"version": 1, "cuts": {}}
    SP.save(out_root, _rec())
    assert SP.load(out_root) == _rec()
    assert os.path.exists(os.path.join(out_root, "manifest", "scene_splits.json"))



def test_points_outside_are_clipped_along_their_segment():
    # The curator's square frame is a rotated, padded crop, so a click on the
    # picture's edge can land outside the overview. The line must cross the
    # border where the drawn segment does, not where the point is clamped to.
    line = SP.extend_to_edges([(-40, 0), (60, 100)], 100, 100)
    assert line[0] == (0.0, 40.0), line
    line = SP.extend_to_edges([(10, 20), (50, 50), (150, 50 + 100 * 0.3)], 100, 100)
    assert abs(line[-1][0] - 100) < 1e-9 and abs(line[-1][1] - 65) < 1e-9, line
    # wholly outside apart from one crossing segment
    line = SP.extend_to_edges([(-50, 50), (150, 50)], 100, 100)
    assert line == [(0.0, 50.0), (100.0, 50.0)], line


if __name__ == "__main__":
    _plainrun.main(globals())
