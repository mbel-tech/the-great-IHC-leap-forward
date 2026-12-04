"""04u: ROI pictures for articles, favourites only, on a synthetic study.

A stand-in CZI (pixels a function of position and channel) and 05a's
section_frame replaced by a fixed map, as tests/test_export_outlines.py does.

Run:  python tests/test_roi_pictures_stage.py
"""

import csv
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
from PIL import Image  # noqa: E402

from _fixture import temp_study, load_stage  # noqa: E402

STAMP = "04.12.2026_06.00"
M = np.array([[4.0, 0.3, 1000.0], [-0.2, 4.1, 2000.0]])
RECT = (900, 1900, 1500, 1300)
SQ = "10 10;200 10;200 200;10 200"


def write(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


class FakeDoc:
    reads = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, roi, plane, scene, zoom=1.0):
        FakeDoc.reads += 1
        x, y, w, h = roi
        ys, xs = np.mgrid[y:y + h, x:x + w]
        c = plane["C"]
        v = ((xs + 2 * ys) % 1000 + 100 * (c + 1)).astype(np.uint16)
        return v[:, :, None]


class FakePyczi:
    @staticmethod
    def open_czi(path, **kw):
        return FakeDoc()


def lay_out(study, favs=("A_s1",), regions_extra=()):
    ref = os.path.join(study.out_root, "reformatted")
    os.makedirs(ref, exist_ok=True)
    write(os.path.join(ref, f"roi_plates_{STAMP}.csv"),
          ["scene_uid", "animal", "marker", "plate_set", "plate_id", "favorite"],
          [["A_s1", "A", "M", "salmon", "plate_010", "1" if "A_s1" in favs else "0"],
           ["B_s2", "B", "M", "salmon", "plate_011", "1" if "B_s2" in favs else "0"],
           ["C_s3", "C", "M", "salmon", "plate_012", "0"]])
    write(os.path.join(ref, f"roi_landmarks_{STAMP}.csv"), ["scene_uid"], [])
    write(os.path.join(ref, f"roi_regions_{STAMP}.csv"),
          ["scene_uid", "roi_kind", "region", "sec_x", "sec_y", "sec_r", "sec_poly"],
          [["A_s1", "roi", "Dm", "50", "50", "5", ""],
           ["A_s1", "background", "__background__", "80", "80", "5", ""],
           ["A_s1", "roi", "Vv", "", "", "", "100 100;120 100;120 120;100 120"],
           ["B_s2", "roi", "Dm", "60", "60", "5", ""]] + list(regions_extra))
    write(os.path.join(ref, f"tissue_outlines_{STAMP}.csv"),
          ["study", "scene_uid", "ring", "status", "edited", "src", "poly"],
          [["s", "A_s1", "0", "corrected", "1", "auto", SQ]])


def stage():
    S = load_stage("04u_roi_pictures.py")
    S.GEO.frame_tables = lambda: ({}, {}, {})

    def frame(uid, *_a):
        return {"f": {"animal": uid[0]}, "m": {}, "rep": {}, "extra": 0.0, "um_px": 2.6,
                "czi": uid[0] + "_1.czi", "si": 0, "rect": RECT, "M": M}, None
    S.GEO.section_frame = frame
    S.PYCZI = FakePyczi
    S.BAND_ROWS = 256
    return S


def to_czi(u, v):
    return M[:, :2] @ np.array([u - 0.5, v - 0.5]) + M[:, 2]


def index(study):
    with open(os.path.join(study.out_root, "roi_pictures", "index.csv"), newline="") as fh:
        return list(csv.DictReader(fh))


def pic(study, rel):
    return np.asarray(Image.open(os.path.join(study.out_root, "roi_pictures", *rel.split("/"))))


def test_only_favourites_and_roi_drawn_where_05a_puts_it(capsys):
    with temp_study(roi_pictures={"strip": False, "scale_bar": False, "labels": False}) as study:
        lay_out(study)
        S = stage()
        assert S.main([]) == 0
        out = capsys.readouterr().out
        assert "FAVOURITE sections only" in out.splitlines()[0]
        rows = index(study)
        assert [r["scene_uid"] for r in rows] == ["A_s1"]
        a = pic(study, rows[0]["file"])
        assert a.shape == (RECT[3], RECT[2], 3)            # native pixels, no strip
        # the Dm disc's edge: centre (50,50) r 5 on the grid -> CZI
        x, y = to_czi(55, 50)
        col = tuple(a[int(y) - RECT[1], int(x) - RECT[0]])
        dm = S.RP.region_colours(["Dm", "Vv"], {})["Dm"]
        near = [tuple(a[int(y) - RECT[1] + dy, int(x) - RECT[0] + dx])
                for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
        assert dm in near, (col, dm)
        # the centre is not filled
        cx, cy = to_czi(50, 50)
        assert tuple(a[int(cy) - RECT[1], int(cx) - RECT[0]]) != dm
        # the background disc is not drawn as an ROI
        assert rows[0]["file"] == "M/A/M_A_s1_plate_010_section.png"   # plate in the name
        info = Image.open(os.path.join(study.out_root, "roi_pictures",
                                       *rows[0]["file"].split("/"))).info
        assert "dpi" in info                                  # pHYs written


def test_shared_range_in_index_and_rerun_skips():
    with temp_study() as study:
        lay_out(study, favs=("A_s1", "B_s2"))
        S = stage()
        assert S.main([]) == 0
        rows = index(study)
        assert len(rows) == 2
        assert rows[0]["range_counterstain"] == rows[1]["range_counterstain"] != ""
        assert rows[0]["range_marker"] == rows[1]["range_marker"] != ""
        p = os.path.join(study.out_root, "roi_pictures", *rows[0]["file"].split("/"))
        t = os.path.getmtime(p)
        FakeDoc.reads = 0
        S2 = stage()
        assert S2.main([]) == 0
        assert os.path.getmtime(p) == t and FakeDoc.reads == 0   # cache + fingerprint


def test_grey_two_channels_two_files_and_closeups():
    with temp_study(roi_pictures={"mode": "grey", "roi_closeups": True}) as study:
        lay_out(study)
        S = stage()
        assert S.main([]) == 0
        files = sorted(r["file"] for r in index(study))
        names = [f.split("/")[-1] for f in files]
        assert "M_A_s1_plate_010_section_counterstain.png" in names
        assert "M_A_s1_plate_010_section_M.png" in names
        assert "M_A_s1_plate_010_roi01_Dm_counterstain.png" in names
        # numbered as 05a/05c number boxes: the background disc is box 2
        assert "M_A_s1_plate_010_roi03_Vv_M.png" in names
        a = pic(study, [f for f in files if f.endswith("section_M.png")][0])
        body = a[-RECT[3]:]
        assert (body[:, :, 0] == body[:, :, 1]).mean() > 0.9  # grey, bar the outlines


def test_no_favourites_refuses(capsys):
    with temp_study() as study:
        lay_out(study, favs=())
        S = stage()
        assert S.main([]) == 1
        assert "Mark sections with f" in capsys.readouterr().out


def test_unfavoured_section_picture_removed():
    with temp_study() as study:
        lay_out(study, favs=("A_s1", "B_s2"))
        S = stage()
        S.main([])
        b = [r["file"] for r in index(study) if r["scene_uid"] == "B_s2"][0]
        lay_out(study, favs=("A_s1",))
        S = stage()
        S.main([])
        assert not os.path.exists(os.path.join(study.out_root, "roi_pictures", *b.split("/")))
        assert [r["scene_uid"] for r in index(study)] == ["A_s1"]


def test_group_folders_blinded_and_real():
    sheet_cfg = {"id_column": "Fish", "group_columns": ["treatment"], "match": "exact"}
    for real, want in ((False, ("Group_",)), (True, ("CD", "CO"))):
        with temp_study(sampling=sheet_cfg,
                        roi_pictures={"by_group": True, "group_column": "treatment",
                                      "real_group_names": real}) as study:
            book = os.path.join(study.source_dir, "sheet.csv")
            os.makedirs(study.source_dir, exist_ok=True)
            write(book, ["Fish", "treatment"], [["A", "CD"], ["B", "CO"]])
            import json
            with open(study.path) as fh:
                cfg = json.load(fh)
            cfg.setdefault("project", {}).setdefault("stage_options", {})["join_sampling"] = \
                {"--xlsx": book}
            with open(study.path, "w") as fh:
                json.dump(cfg, fh)
            lay_out(study, favs=("A_s1", "B_s2"))
            S = stage()
            assert S.main([]) == 0
            groups = {r["scene_uid"]: r["group"] for r in index(study)}
            assert all(g.startswith(want) for g in groups.values()), groups
            if real:
                assert groups == {"A_s1": "CD", "B_s2": "CO"}
            assert groups["A_s1"] != groups["B_s2"]
            assert index(study)[0]["file"].split("/")[1] == groups[index(study)[0]["scene_uid"]]


def test_strip_on_top_with_bar_default():
    with temp_study() as study:
        lay_out(study)
        S = stage()
        S.main([])
        r = index(study)[0]
        a = pic(study, r["file"])
        assert a.shape[0] > RECT[3] and a.shape[1] == RECT[2]
        assert int(r["height_px"]) == a.shape[0]
        strip = a[:a.shape[0] - RECT[3]]
        assert (strip == 255).all(axis=2).any()               # white text / bar


def test_narrowed_run_and_unplaced_section_keep_other_pictures():
    with temp_study() as study:
        lay_out(study, favs=("A_s1", "B_s2"))
        S = stage()
        S.main([])
        files = {r["scene_uid"]: r["file"] for r in index(study)}
        S = stage()
        assert S.main(["--animal", "A"]) == 0
        assert os.path.exists(os.path.join(study.out_root, "roi_pictures",
                                           *files["B_s2"].split("/")))
        assert {r["scene_uid"] for r in index(study)} == {"A_s1", "B_s2"}
        S = stage()
        real = S.GEO.section_frame
        S.GEO.section_frame = lambda uid, *a: (None, "CZI gone") if uid == "B_s2" \
            else real(uid, *a)
        assert S.main([]) == 0
        assert os.path.exists(os.path.join(study.out_root, "roi_pictures",
                                           *files["B_s2"].split("/")))


def test_region_colour_same_whichever_sections_run():
    with temp_study(roi_pictures={"strip": False, "labels": False, "scale_bar": False,
                                  "tissue": "off"}) as study:
        lay_out(study, favs=("A_s1", "B_s2"),
                regions_extra=[["B_s2", "roi", "Aa", "30", "30", "5", ""]])
        S = stage()
        S.main(["--animal", "A"])
        a = pic(study, [r["file"] for r in index(study) if r["scene_uid"] == "A_s1"][0])
        want = S.RP.region_colours(["Aa", "Dm", "Vv"], {})["Dm"]
        assert (a == np.array(want, np.uint8)).all(axis=2).any()


def test_channel_colour_change_redraws():
    with temp_study() as study:
        lay_out(study)
        S = stage()
        S.main([])
        S = stage()
        S.channel_colours = lambda m: {"counterstain": (0., 1., 0.), "marker": (1., 0., 0.)}
        FakeDoc.reads = 0
        S.main([])
        assert FakeDoc.reads > 0


if __name__ == "__main__":
    _plainrun.main(globals())
