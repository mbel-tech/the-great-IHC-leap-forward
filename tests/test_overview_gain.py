"""The Review pane's per-section marker brightness (scripts/ls_overview_gain.py).

Pinned: a section the frozen study-wide range left dark gets a factor that
brings its in-tissue staining up to TARGET; a bright one is never darkened; the
factor is capped; the tissue mask is used when it fits the overview; the cache
is reused while the file is unchanged and redone when 01 rewrites it.

Run:  python tests/test_overview_gain.py
"""

import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "scripts"))

import ls_overview_gain as OG  # noqa: E402

import _plainrun  # noqa: E402


def _dark(top=20, shape=(200, 200)):
    m = np.zeros(shape, np.uint8)
    m[50:150, 50:150] = np.linspace(1, top, 100 * 100).reshape(100, 100).astype(np.uint8)
    return m


def test_dark_section_is_brightened():
    g = OG.mark_gain(_dark(20))
    assert 10 < g < 13, g             # 230 / ~20


def test_bright_section_is_left_alone():
    assert OG.mark_gain(_dark(250)) == 1.0


def test_capped():
    assert OG.mark_gain(_dark(3)) == OG.GAIN_MAX


def test_empty_is_one():
    assert OG.mark_gain(np.zeros((50, 50), np.uint8)) == 1.0


def test_tissue_mask_used_when_it_fits():
    m = _dark(20)
    m[0:20, 0:20] = 255               # a bright pen mark outside the tissue
    tissue = np.zeros_like(m)
    tissue[50:150, 50:150] = 255
    assert OG.mark_gain(m, tissue) > 10
    # A mask in another frame is ignored rather than misapplied.
    assert OG.mark_gain(m, np.ones((10, 10), np.uint8)) == OG.mark_gain(m)


def test_cache_reused_and_redone(tmp_path):
    from PIL import Image
    out = str(tmp_path)
    p = OG.mark_path(out, "A1", "M1", "A1_s01a_sc00")
    os.makedirs(os.path.dirname(p))
    Image.fromarray(_dark(20)).save(p)
    rows = [{"scene_uid": "A1_s01a_sc00", "animal": "A1", "marker": "M1"},
            {"scene_uid": "A1_s01a_sc01", "animal": "A1", "marker": "M1"}]
    cache = os.path.join(out, "qc", "gain.csv")
    g1 = OG.gains(rows, out, cache)
    assert set(g1) == {"A1_s01a_sc00"}      # no overview -> no entry
    assert os.path.exists(cache)
    # Unchanged file: the cached value is used, even if the image would say otherwise.
    txt = open(cache, encoding="utf-8").read().replace(repr(g1["A1_s01a_sc00"]), "7.0")
    open(cache, "w", encoding="utf-8").write(txt)
    assert OG.gains(rows, out, cache)["A1_s01a_sc00"] == 7.0
    # 01 rewrites the overview: worked out again.
    Image.fromarray(_dark(250)).save(p)
    os.utime(p, ns=(1, 1))
    assert OG.gains(rows, out, cache)["A1_s01a_sc00"] == 1.0


if __name__ == "__main__":
    _plainrun.main(globals())
