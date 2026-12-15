"""The Atlas curator page (scripts/atlas_curator.py) and its --apply route.

Pinned: the page is built for the study's own copy of its atlas (outline or
dot atlas), carries ids, legend, mirror and side, points at the set's images
without copying them; `--apply` writes edits saved as text through the same
engine the app uses (backup + change list).

Run:  python tests/test_atlas_curator_page.py
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "scripts"))

from _fixture import use_temp_study  # noqa: E402
STUDY = use_temp_study(atlas_source="wullimann1996")
from _fixture import load_stage  # noqa: E402
import atlas_polygons as AP  # noqa: E402
import ls_atlas as AT  # noqa: E402
from ls_config import CONFIG  # noqa: E402
import _plainrun  # noqa: E402

Y = load_stage("atlas_curator.py", "atlascur")

# The suites turn bundle seeding off (LS_ATLAS_BUNDLE); give the study its copy.
import shutil  # noqa: E402
if not os.path.isdir(AT.plate_dir(CONFIG)):
    shutil.copytree(os.path.join(REPO, "atlas", "plates_wullimann"), AT.plate_dir(CONFIG))


def _data(path):
    html = open(path, encoding="utf-8").read()
    return json.loads(re.search(r"const DATA = (.*?);\n", html, re.S).group(1))


def test_builds_for_the_study_copy():
    plate_dir = AT.plate_dir(CONFIG)
    out = Y.build(plate_dir)
    assert out == os.path.join(CONFIG["out_root"], "atlas", "atlas_curator.html")
    d = _data(out)
    assert d["set"] == "plates_wullimann" and d["kind"] == "polygons"
    assert d["mirror"] is True and d["drawing_side"] == "left"
    assert d["img_dir"] == "plates_wullimann/"
    p71 = next(p for p in d["plates"] if p["id"] == "wplate_071")
    assert p71["level"] == "71" and "Dm" in p71["legend"]
    assert all(isinstance(o["id"], int) for o in p71["outlines"])
    assert "__DATA__" not in open(out, encoding="utf-8").read()


def test_apply_route(tmp_path):
    plate_dir = AT.plate_dir(CONFIG)
    d = _data(Y.build(plate_dir))
    p71 = next(p for p in d["plates"] if p["id"] == "wplate_071")
    outs = p71["outlines"]
    vl = [o for o in outs if o["name"] == "Vl"]
    assert len(vl) == 2
    vl[0]["name"] = "Dl"
    edits = tmp_path / "e.json"
    edits.write_text(json.dumps({"plates": {"wplate_071": {"outlines": outs}}}))
    assert Y.main(["--apply", str(edits)]) == 0
    names = [q["region"] for q in AP.read_polygons(os.path.join(plate_dir, "polygons.csv"))["wplate_071"]]
    assert sorted(names).count("Vl") == 1 and "Dl" in names
    assert [r["kind"] for r in AP.read_changes(plate_dir)] == ["rename"]
    assert AP.plate_renames(plate_dir) == {}          # Vl is still on the plate: not followed


if __name__ == "__main__":
    _plainrun.main(globals())
