"""Plate brain silhouettes for the ROI curator's atlas proposals (ls_silhouette).

A silhouette is the plate's whole-brain outline as one ring in plate fractions.
The curator fits it to the section's tissue outline (04r) and carries the
region outlines through that fit.

Run:  python tests/test_silhouette.py
"""

import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "scripts")]

import _plainrun  # noqa: E402

import numpy as np
from PIL import Image, ImageDraw

import ls_silhouette as SIL


def area(ring):
    a = 0.0
    for i in range(len(ring)):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % len(ring)]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2


def _plate(path, w=400, h=300):
    im = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.ellipse((200 - 120, 150 - 80, 200 + 120, 150 + 80), fill=(90, 40, 120))
    d.ellipse((190, 140, 210, 160), fill=(255, 255, 255))         # a ventricle
    im.save(path)


def test_picture_blob_with_hole(tmp_path):
    p = str(tmp_path / "plate.png")
    _plate(p)
    ring = SIL.picture_silhouette(p)
    want = math.pi * 120 * 80 / (400 * 300)
    assert abs(area(ring) - want) / want < 0.03
    assert len(ring) <= SIL.MAX_POINTS
    assert all(0 <= x <= 1 and 0 <= y <= 1 for x, y in ring)


def test_picture_ignores_specks(tmp_path):
    p = str(tmp_path / "plate.png")
    _plate(p)
    im = Image.open(p)
    ImageDraw.Draw(im).rectangle((5, 5, 12, 12), fill=(0, 0, 0))  # a stray label dot
    im.save(p)
    ring = SIL.picture_silhouette(p)
    assert min(x for x, _ in ring) > 0.1


def test_polygon_union():
    a = [[0.1, 0.1], [0.5, 0.1], [0.5, 0.5], [0.1, 0.5]]
    b = [[0.5, 0.1], [0.9, 0.1], [0.9, 0.5], [0.5, 0.5]]
    ring = SIL.polygon_silhouette([a, b], size=(800, 600))
    assert abs(area(ring) - 0.32) / 0.32 < 0.01


def test_polygon_half_is_mirrored():
    # A plate drawing one hemisphere beside a micrograph: the outlines sit on
    # x < 0.5 only. Mirrored about the midline, the silhouette is the whole brain.
    a = [[0.2, 0.2], [0.5, 0.2], [0.5, 0.8], [0.2, 0.8]]
    ring = SIL.polygon_silhouette([a], size=(800, 600), midline=0.5)
    xs = [x for x, _ in ring]
    assert max(xs) > 0.78 and min(xs) < 0.22
    assert abs(area(ring) - 0.36) / 0.36 < 0.02


def test_cache_reused(tmp_path):
    p = tmp_path / "set"
    p.mkdir()
    _plate(str(p / "plate_001.png"))
    plates = [{"id": "plate_001", "image_file": "plate_001.png", "fp": "abc"}]
    first = SIL.silhouettes(str(p), plates)
    assert first["plate_001"]
    assert json.load(open(p / "silhouettes.json"))["plate_001"]["fp"] == "abc"
    real = SIL.picture_silhouette
    SIL.picture_silhouette = lambda *a, **k: (_ for _ in ()).throw(AssertionError("reopened"))
    try:
        again = SIL.silhouettes(str(p), plates)
    finally:
        SIL.picture_silhouette = real
    assert again == first
    plates[0]["fp"] = "changed"
    assert SIL.silhouettes(str(p), plates)["plate_001"]   # recomputed, no error


def test_missing_picture_gives_empty(tmp_path):
    plates = [{"id": "plate_009", "image_file": "nope.png", "fp": None}]
    assert SIL.silhouettes(str(tmp_path), plates) == {"plate_009": []}


def test_config_switch_defaults_off():
    import ls_config
    keys = {k.path: k for k in ls_config.SPEC}
    k = keys["roi_proposals.enabled"]
    assert k.default is False


if __name__ == "__main__":
    _plainrun.main(globals())
