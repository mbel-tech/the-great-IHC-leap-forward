"""ls_roi_pictures: the settings, colours and drawing 04u (ROI pictures for articles) uses."""

import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import _plainrun  # noqa: E402
try:
    import pytest  # noqa: E402
except ImportError:
    pytest = _plainrun

import ls_roi_pictures as RP  # noqa: E402


def test_defaults():
    s = RP.settings({})
    assert s["scale_bar"] is True              # the owner asked for it on by default
    assert s["strip"] is True and s["labels"] is True and s["whole_section"] is True
    assert s["roi_closeups"] is False and s["by_group"] is False
    assert s["real_group_names"] is False
    assert s["mode"] == "colour" and s["line_um"] == 3.0 and s["closeup_margin_um"] == 50.0
    assert RP.channels_on(s) == ["counterstain", "marker"]


def test_settings_override_and_refusals():
    s = RP.settings({"roi_pictures": {"channels": {"counterstain": False}, "mode": "grey",
                                      "scale_bar": False}})
    assert RP.channels_on(s) == ["marker"] and s["mode"] == "grey" and not s["scale_bar"]
    for bad in ({"mode": "sepia"}, {"channels": {"counterstain": False, "marker": False}},
                {"whole_section": False, "roi_closeups": False}, {"line_um": 0},
                {"range": {"marker": "5"}}, {"range": {"marker": "9,3"}},
                {"tissue": "green"}, {"by_group": True},
                {"region_colours": {"Dm": "red"}}):
        with pytest.raises(ValueError):
            RP.settings({"roi_pictures": bad})


def test_parse_range():
    assert RP.parse_range("") is None and RP.parse_range("auto") is None
    assert RP.parse_range("100, 4000") == (100.0, 4000.0)


def test_region_colours_stable_and_overridable():
    a = RP.region_colours(["Dm", "Vv", "Dl"], {})
    b = RP.region_colours(["Vv", "Dl", "Dm", ""], {})
    assert a == b and len(set(a.values())) == 3
    assert a["Dl"] == RP._rgb(RP.PALETTE[0], "x")          # sorted: Dl, Dm, Vv
    c = RP.region_colours(["Dm", "Vv"], {"region_colours": {"Vv": "#102030"}})
    assert c["Vv"] == (16, 32, 48)
    d = RP.region_colours(["Dm"], {"roi_pictures": {"region_colours": {"Dm": "#010203"}}})
    assert d["Dm"] == (1, 2, 3)


def test_combine_uses_max():
    g = {"counterstain": np.full((2, 2), 200, np.uint8), "marker": np.full((2, 2), 100, np.uint8)}
    out = RP.combine(g, {"counterstain": (0., 0., 1.), "marker": (1., 0., 1.)})
    assert out[0, 0].tolist() == [100, 0, 200]


def test_histogram_and_range():
    v = np.array([[0, 1, 2], [3, 4, 1000]])
    h = RP.histogram(v)
    assert h[0] == 0 and h.sum() == 5 and h[1000] == 1
    h2 = RP.histogram(v, mask=v < 4)
    assert h2.sum() == 3
    lo, hi = RP.range_from(np.bincount(np.arange(1, 1001), minlength=65536))
    assert lo == 10 and hi == 998
    assert RP.range_from(np.zeros(10)) is None


def test_thick_line_band_independent():
    ring = np.array([[10.3, 12.0], [80.0, 15.5], [60.0, 70.2], [5.0, 50.0]])
    whole = RP.thick_line_mask([ring], 0, 0, 90, 100, 2.5)
    bands = np.vstack([RP.thick_line_mask([ring], 0, r0, 30, 100, 2.5)
                       for r0 in (0, 30, 60)])
    assert np.array_equal(whole, bands)
    assert whole.any() and not whole[40, 40]               # outline only, no fill
    # a vertex's pixel is on the line; the pixel index is the coordinate
    assert whole[12, 10]
    long_edge = np.array([[0.0, 0.0], [5000.0, 3000.0], [0.0, 3000.0]])
    a = RP.thick_line_mask([long_edge], 1000, 600, 40, 60, 2.0)
    b = RP.thick_line_mask([RP._split_long(long_edge, 10_000)], 1000, 600, 40, 60, 2.0)
    assert np.array_equal(a, b) and a.any()                # splitting changes nothing


def test_favourite_regions():
    plates = [{"scene_uid": "A", "favorite": "1"}, {"scene_uid": "B", "favorite": "0"}]
    regions = [{"scene_uid": "A", "roi_kind": "roi", "region": "Vv"},
               {"scene_uid": "A", "roi_kind": "background", "region": "__background__"},
               {"scene_uid": "B", "roi_kind": "roi", "region": "Dl"}]
    assert RP.favourite_regions(plates, regions) == ["Vv"]


def test_names_and_folders():
    assert RP.picture_name("pERK", "AN1_s01a_sc00", "section", plate="plate_020") == \
        "pERK_AN1_s01a_sc00_plate_020_section.png"
    assert RP.picture_name("pERK", "u", "roi", 3, "Dm / 2", "counterstain", plate="") == \
        "pERK_u_noplate_roi03_Dm_2_counterstain.png"
    assert RP.plate_tag("12") == "plate_12"
    assert RP.group_folder("Group A") == "Group_A" and RP.group_folder("") == "ungrouped"


def test_strip_and_bar():
    s = RP.strip(600, ["AN1 s01a", "plate 10"], [("Dm", (230, 159, 0))], 0.65, True,
                 tissue_colour=(0, 255, 0))
    assert s.shape[1] == 600 and s.dtype == np.uint8 and s.shape[0] > 40
    assert (s == np.array([230, 159, 0], np.uint8)).all(axis=2).any()
    got = RP.bar_patch(0.65, 8000, labelled=False)
    mask, um = got
    assert um == 1000 and mask.shape[1] == round(1000 / 0.65)
    assert RP.bar_patch(0.65, 5, False) is None


def test_label_tag():
    t, a = RP.label_tag("Dm", (255, 0, 0), 20)
    assert t.ndim == 3 and t.shape[2] == 3 and (t[:, :, 0] > 0).any()
    assert a.shape == t.shape[:2] and a.any() and not a.all()   # letters only, no box


if __name__ == "__main__":
    _plainrun.main(globals())
