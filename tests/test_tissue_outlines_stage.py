"""04r: an automatic tissue outline for each section the curator carries."""

import json
import os
import sys

import numpy as np
from PIL import Image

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

SIDE = 1200


def disc(cx, cy, r):
    yy, xx = np.mgrid[:SIDE, :SIDE]
    return (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= r * r


def counterstain(seed):
    rng = np.random.default_rng(seed)
    v = rng.gamma(2.0, 20.0, (SIDE, SIDE))
    t = disc(600, 600, 400)
    v[t] += rng.gamma(4.0, 400.0, int(t.sum()))
    return v, t


def lay_out(study, uids, nuc=(), marker_colour=None):
    """Composites (and 16-bit counterstains for `nuc`) plus the curator list."""
    ref = os.path.join(study.out_root, "reformatted")
    rgb = os.path.join(ref, "sections_AF568_rgb")
    os.makedirs(rgb, exist_ok=True)
    os.makedirs(rgb + "_nuc", exist_ok=True)
    truth = {}
    for i, uid in enumerate(uids):
        v, t = counterstain(i)
        truth[uid] = t
        blue = np.clip(v / v.max() * 255 * 4, 0, 255).astype(np.uint8)
        pic = np.zeros((SIDE, SIDE, 3), np.uint8)
        pic[..., 2] = blue
        Image.fromarray(pic).save(os.path.join(rgb, uid + ".png"))
        if uid in nuc:
            Image.fromarray(np.clip(v, 0, 65535).astype(np.uint16)).save(
                os.path.join(rgb + "_nuc", uid + ".png"))
    with open(os.path.join(rgb + "_render.csv"), "w", encoding="utf-8") as fh:
        fh.write("scene_uid,source,um_per_px,side_px,czi_file,reader\n")
        for uid in uids:
            fh.write(f"{uid},czi,2.6,{SIDE},x.czi,pylibCZIrw\n")
    os.makedirs(os.path.join(study.out_root, "curation"), exist_ok=True)
    entries = [{"uid": u, "marker": m, "img": f"sections_AF568_rgb/{u}.png", "rgb": True}
               for u in uids for m in ("AF568", "AF488")]          # each uid twice
    with open(os.path.join(study.out_root, "curation", "curator_sections.json"), "w") as fh:
        json.dump({"version": 1, "sections": entries}, fh)
    return truth


def run(R, *argv):
    return R.main(list(argv))


def outline(study, uid):
    with open(os.path.join(study.out_root, "outlines", "auto", uid + ".json")) as fh:
        return json.load(fh)


def test_outlines_from_both_sources():
    with temp_study() as study:
        truth = lay_out(study, ["A_s1", "A_s2"], nuc={"A_s1"})
        R = load_stage("04r_tissue_outlines.py")
        run(R)
        a, b = outline(study, "A_s1"), outline(study, "A_s2")
        assert a["source"] == "counterstain16" and b["source"] == "composite_blue"
        assert a["size"] == [SIDE, SIDE] and a["um_per_px"] == 2.6
        LO = R.LO
        for rec, uid in ((a, "A_s1"), (b, "A_s2")):
            got = LO.rings_to_mask([[tuple(p) for p in r] for r in rec["rings"]], (SIDE, SIDE))
            t = truth[uid]
            assert (got & t).sum() / (got | t).sum() > 0.95


def test_rerun_keeps_and_force_rewrites(capsys):
    with temp_study() as study:
        lay_out(study, ["A_s1"], nuc={"A_s1"})
        R = load_stage("04r_tissue_outlines.py")
        run(R)
        run(R)
        assert "0 written, 1 already there" in capsys.readouterr().out
        run(R, "--force")
        assert "1 written" in capsys.readouterr().out


def test_magenta_marker_composite_skipped(capsys):
    with temp_study(display={"colours": {"Marker1": "magenta"}}) as study:
        lay_out(study, ["A_s1", "A_s2"], nuc={"A_s1"})
        R = load_stage("04r_tissue_outlines.py")
        run(R)
        out = capsys.readouterr().out
        assert "A_s2: no counterstain picture" in out
        assert not os.path.exists(os.path.join(study.out_root, "outlines", "auto", "A_s2.json"))
        assert os.path.exists(os.path.join(study.out_root, "outlines", "auto", "A_s1.json"))


def test_one_outline_per_uid(capsys):
    with temp_study() as study:
        lay_out(study, ["A_s1"], nuc={"A_s1"})
        R = load_stage("04r_tissue_outlines.py")
        run(R)
        assert "1 sections in the curator" in capsys.readouterr().out


def test_switched_off_does_nothing(capsys):
    with temp_study(steps={"tissue_outlines": False}) as study:
        lay_out(study, ["A_s1"], nuc={"A_s1"})
        R = load_stage("04r_tissue_outlines.py")
        run(R)
        assert "switched off" in capsys.readouterr().out
        assert not os.path.exists(os.path.join(study.out_root, "outlines"))


if __name__ == "__main__":
    _plainrun.main(globals())
