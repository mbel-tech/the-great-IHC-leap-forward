"""04s: tissue outlines carried to the slide, and training examples when switched on."""

import csv
import json
import os
import re
import sys
import zipfile

import numpy as np
HERE_ = __import__("os").path.dirname(__import__("os").path.abspath(__file__))
__import__("sys").path.insert(0, HERE_)
import _plainrun  # noqa: E402
try:
    import pytest  # noqa: E402
except ImportError:
    pytest = _plainrun
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
from _fixture import temp_study, load_stage  # noqa: E402
import ls_imagej_roi as IJ  # noqa: E402

STAMP = "03.12.2026_16.00"
M = np.array([[4.0, 0.3, 1000.0], [-0.2, 4.1, 2000.0]])
RECT = (900, 1900, 1500, 1500)
SQ = "10 10;100 10;100 100;10 100"


def write(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def lay_out(study, outline=SQ, plate="plate_010", status="corrected"):
    ref = os.path.join(study.out_root, "reformatted")
    os.makedirs(ref, exist_ok=True)
    write(os.path.join(ref, f"roi_plates_{STAMP}.csv"),
          ["scene_uid", "marker", "plate_set", "plate_id", "view_rotation_deg"],
          [["A_s1", "M", "salmon", plate, "90"], ["B_s2", "M", "salmon", "plate_011", "0"]])
    write(os.path.join(ref, f"roi_landmarks_{STAMP}.csv"), ["scene_uid"], [])
    write(os.path.join(ref, f"roi_regions_{STAMP}.csv"),
          ["scene_uid", "roi_kind", "region", "sec_x", "sec_y", "sec_r", "sec_poly"],
          [["A_s1", "roi", "Dm", "50", "50", "5", ""]])
    write(os.path.join(ref, f"tissue_outlines_{STAMP}.csv"),
          ["study", "scene_uid", "ring", "status", "edited", "src", "poly"],
          [["s", "A_s1", "0", status, "1", "auto", outline]])
    # B_s2 has only its automatic outline (768 picture, so /3 on the grid).
    auto = os.path.join(study.out_root, "outlines", "auto")
    os.makedirs(auto, exist_ok=True)
    with open(os.path.join(auto, "B_s2.json"), "w") as fh:
        json.dump({"rings": [[[30, 30], [300, 30], [300, 300]]], "size": [768, 768],
                   "method": "log-otsu"}, fh)
    rgb = os.path.join(ref, "sections_M_rgb")
    os.makedirs(rgb, exist_ok=True)
    os.makedirs(rgb + "_nuc", exist_ok=True)
    Image.fromarray(np.full((768, 768, 3), 40, np.uint8)).save(os.path.join(rgb, "A_s1.png"))
    Image.fromarray(np.full((768, 768), 900, np.uint16)).save(os.path.join(rgb + "_nuc", "A_s1.png"))
    os.makedirs(os.path.join(study.out_root, "curation"), exist_ok=True)
    with open(os.path.join(study.out_root, "curation", "curator_sections.json"), "w") as fh:
        json.dump({"version": 1, "sections": [
            {"uid": "A_s1", "marker": "M", "img": "sections_M_rgb/A_s1.png", "rgb": True}]}, fh)


def stage(study):
    S = load_stage("04s_export_outlines.py")
    S.GEO.frame_tables = lambda: ({}, {}, {})

    def frame(uid, *_a):
        return {"f": {"animal": "A"}, "m": {}, "rep": {"angle": 12.5, "flip": 0},
                "extra": 0.0, "um_px": 2.6, "czi": "A_1.czi", "si": 0,
                "rect": RECT, "M": M}, None
    S.GEO.section_frame = frame
    return S


def expect_czi(u, v):
    g = np.array([u - 0.5, v - 0.5])
    return M[:, :2] @ g + M[:, 2]


def test_geojson_in_slide_um_and_imagej_scene_pixels():
    with temp_study() as study:
        lay_out(study)
        S = stage(study)
        assert S.main([]) == 0
        px = S.PX_UM
        with open(os.path.join(study.out_root, "outlines", "geojson", "A_s1.geojson")) as fh:
            gj = json.load(fh)
        ring = gj["features"][0]["geometry"]["coordinates"][0]
        assert ring[0] == ring[-1] and len(ring) == 5
        assert ring[1] == pytest.approx(list(expect_czi(100, 10) * px), abs=0.01)
        assert gj["features"][0]["properties"]["status"] == "corrected"
        with zipfile.ZipFile(os.path.join(study.out_root, "outlines", "imagej", "A_s1.zip")) as zf:
            assert zf.namelist() == ["A_s1_tissue_0.roi"]
            xs, ys, name = IJ.read_polygon_roi(zf.read("A_s1_tissue_0.roi"))
        x, y = expect_czi(100, 100)
        assert (xs[2], ys[2]) == pytest.approx((x - RECT[0], y - RECT[1]), abs=1e-3)
        rows = list(csv.DictReader(open(os.path.join(study.out_root, "outlines", "outlines.csv"))))
        assert {r["scene_uid"]: r["status"] for r in rows} == {"A_s1": "corrected", "B_s2": "auto"}


def test_auto_outline_scaled_to_the_grid():
    with temp_study() as study:
        lay_out(study)
        S = stage(study)
        S.main([])
        with open(os.path.join(study.out_root, "outlines", "geojson", "B_s2.geojson")) as fh:
            ring = json.load(fh)["features"][0]["geometry"]["coordinates"][0]
        assert ring[1] == pytest.approx(list(expect_czi(100, 10) * S.PX_UM), abs=0.01)


def test_training_off_writes_nothing():
    with temp_study() as study:
        lay_out(study)
        S = stage(study)
        S.main([])
        assert not os.path.exists(os.path.join(study.out_root, "training"))


def examples(study):
    root = os.path.join(study.out_root, "training", "examples")
    return {n: sorted(os.listdir(os.path.join(root, n))) for n in os.listdir(root)}


def test_training_versions():
    with temp_study(training={"save_examples": True}) as study:
        lay_out(study)
        S = stage(study)
        S.main([])
        ex = examples(study)
        assert len(ex) == 1 and list(ex.values()) == [["v1"]]     # B_s2 is auto: not trained
        name = next(iter(ex))
        assert name.endswith("_A_s1")
        v1 = os.path.join(study.out_root, "training", "examples", name, "v1")
        assert sorted(os.listdir(v1)) == ["counterstain.png", "example.json", "image.png",
                                          "mask.png", "outline.geojson"]
        src = os.path.join(study.out_root, "reformatted", "sections_M_rgb", "A_s1.png")
        assert open(os.path.join(v1, "image.png"), "rb").read() == open(src, "rb").read()
        mask = np.asarray(Image.open(os.path.join(v1, "mask.png")))
        assert mask.shape == (768, 768) and mask[150, 150] == 255 and mask[400, 400] == 0
        ex1 = json.load(open(os.path.join(v1, "example.json")))
        assert ex1["schema"] == 1 and ex1["atlas"]["plate_id"] == "plate_010"
        assert ex1["rotation"]["view_rotation_deg"] == 90.0
        assert len(ex1["rois"]) == 1 and ex1["rois"][0]["shape"] == "disc"
        # picture_to_slide_um maps a picture position the same way the rings were.
        A = np.array(ex1["picture_to_slide_um"])
        p = A @ np.array([300.0, 30.0, 1.0])
        assert list(p) == pytest.approx(ex1["outline"]["rings_um"][0][1], abs=0.01)
        # No absolute path anywhere.
        strings = re.findall(r'"([^"]*)"', json.dumps(ex1))
        assert not [s for s in strings if s.startswith("/") or re.match(r"^[A-Za-z]:[\\/]", s)]
        # Rerun: no v2. Changed outline: v2.
        S.main([])
        assert list(examples(study).values()) == [["v1"]]
        lay_out(study, outline="10 10;120 10;120 100;10 100")
        S.main([])
        assert list(examples(study).values()) == [["v1", "v2"]]
        idx = list(csv.DictReader(open(os.path.join(study.out_root, "training", "index.csv"))))
        assert [r["version"] for r in idx] == ["1", "2"]


def test_plate_change_is_a_new_version():
    with temp_study(training={"save_examples": True}) as study:
        lay_out(study)
        S = stage(study)
        S.main([])
        lay_out(study, plate="plate_012")
        S.main([])
        assert list(examples(study).values()) == [["v1", "v2"]]


def test_done_runs_the_export_once_the_outlines_land():
    pytest.importorskip("PySide6")
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "app"))
    import screens

    class Sig:
        def __init__(self):
            self.got = []

        def emit(self, x):
            self.got.append(x)

    class Fake:
        _waiting, _outlines_due = False, True
        run_requested = Sig()
    f = Fake()
    screens.CurateScreen._landed(f, "/x/roi_plates_03.12.2026_16.00.csv")
    assert f.run_requested.got == []
    screens.CurateScreen._landed(f, "/x/tissue_outlines_03.12.2026_16.00.csv")
    assert f.run_requested.got == [["export_outlines"]] and f._outlines_due is False
    # A plain Export (not Done) runs nothing.
    screens.CurateScreen._landed(f, "/x/tissue_outlines_03.12.2026_16.00.csv")
    assert f.run_requested.got == [["export_outlines"]]


if __name__ == "__main__":
    _plainrun.main(globals())
