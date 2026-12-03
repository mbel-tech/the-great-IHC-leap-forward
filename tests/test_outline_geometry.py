"""Tissue outline geometry: tracing, simplifying, filling, and 04a's scaled rule."""

import math
import os
import sys

import numpy as np
HERE_ = __import__("os").path.dirname(__import__("os").path.abspath(__file__))
__import__("sys").path.insert(0, HERE_)
import _plainrun  # noqa: E402
try:
    import pytest  # noqa: E402
except ImportError:
    pytest = _plainrun

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
sys.path.insert(0, HERE)

import ls_outline as LO  # noqa: E402


def disc(shape, cx, cy, r):
    yy, xx = np.mgrid[:shape[0], :shape[1]]
    return (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= r * r


def test_disc_area_within_1pct():
    rings = LO.mask_to_rings(disc((1000, 1000), 500, 500, 300))
    assert len(rings) == 1
    assert abs(LO.ring_area(rings[0]) - math.pi * 300 ** 2) / (math.pi * 300 ** 2) < 0.01


def test_corner_count():
    rings = LO.mask_to_rings(disc((1000, 1000), 500, 500, 300))
    assert 20 <= len(rings[0]) <= 400


def test_two_pieces_two_rings_largest_first():
    m = disc((600, 1200), 300, 300, 200) | disc((600, 1200), 900, 300, 120)
    rings = LO.mask_to_rings(m)
    assert len(rings) == 2
    assert LO.ring_area(rings[0]) > LO.ring_area(rings[1])


def test_holes_ignored():
    m = disc((600, 600), 300, 300, 250) & ~disc((600, 600), 300, 300, 60)
    rings = LO.mask_to_rings(m)
    assert len(rings) == 1
    assert LO.rings_to_mask(rings, m.shape)[300, 300]


def test_round_trip_mask():
    m = disc((800, 800), 400, 380, 300) | disc((800, 800), 600, 600, 150)
    back = LO.rings_to_mask(LO.mask_to_rings(m), m.shape)
    iou = (m & back).sum() / (m | back).sum()
    assert iou > 0.98


def test_edge_convention():
    m = np.zeros((20, 20), bool)
    m[5:15, 5:15] = True
    (ring,) = LO.mask_to_rings(m, tol=0.1)
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    assert min(xs) == pytest.approx(5.0, abs=0.51)
    assert max(xs) == pytest.approx(15.0, abs=0.51)
    assert min(ys) == pytest.approx(5.0, abs=0.51)


def test_no_self_crossing():
    rng = np.random.default_rng(1)
    m = disc((500, 500), 250, 250, 200)
    m ^= rng.random(m.shape) < 0.02     # ragged edge
    for ring in LO.mask_to_rings(m):
        assert not LO.ring_crosses(ring)


def test_ring_crosses_bowtie():
    assert LO.ring_crosses([(0, 0), (10, 10), (10, 0), (0, 10)])
    assert not LO.ring_crosses([(0, 0), (10, 0), (10, 10), (0, 10)])


def test_empty():
    assert LO.mask_to_rings(np.zeros((10, 10), bool)) == []


# ---- 04a's rule, scaled ----------------------------------------------------

def _make_RF():
    from _fixture import temp_study, load_stage
    with temp_study():
        yield load_stage("04a_reformat.py")


if pytest is not _plainrun:
    RF = pytest.fixture(name="RF")(_make_RF)


def tissue_picture(shape, seed=0):
    rng = np.random.default_rng(seed)
    v = rng.gamma(2.0, 2.0, shape).astype(np.float32)          # background
    tissue = disc(shape, shape[1] * 0.5, shape[0] * 0.5, min(shape) * 0.35)
    v[tissue] += rng.gamma(4.0, 30.0, int(tissue.sum()))
    return v, tissue


def test_default_scale_unchanged(RF):
    v, _ = tissue_picture((400, 400))
    a = RF.tissue_mask(v, False)
    b = RF.tissue_mask(v, False, scale=1.0)
    assert a is not None and np.array_equal(a, b)


def test_scaled_rule_outlines_tissue(RF):
    v, tissue = tissue_picture((1600, 1600), seed=3)
    rings = LO.outline_from_counterstain(v, RF.tissue_mask, RF.WORK_SIZE)
    assert rings and len(rings) == 1
    got = LO.rings_to_mask(rings, v.shape)
    iou = (got & tissue).sum() / (got | tissue).sum()
    assert iou > 0.97


if __name__ == "__main__":
    _plainrun.main(globals())
