"""04l records which sections its page carries, for 04r to outline exactly those."""

import json
import os
import subprocess
import sys
import tempfile

HERE_ = __import__("os").path.dirname(__import__("os").path.abspath(__file__))
__import__("sys").path.insert(0, HERE_)
import _plainrun  # noqa: E402
try:
    import pytest  # noqa: E402
except ImportError:
    pytest = _plainrun

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from _curator_study import write_curator_study  # noqa: E402


def build(extra_args=()):
    tmp = tempfile.mkdtemp()
    cfg_path = write_curator_study(tmp)
    with open(cfg_path, encoding="utf-8") as fh:
        out_root = json.load(fh)["out_root"]
    env = dict(os.environ, LS_CONFIG=cfg_path)
    env.pop("LS_ATLAS_BUNDLE", None)
    r = subprocess.run([sys.executable, os.path.join(REPO, "scripts", "04l_roi_curator.py"),
                        "--worklist", "--rgb", "--no-seed", *extra_args],
                       env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-500:]
    return out_root


def page_uids(out_root):
    with open(os.path.join(out_root, "reformatted", "roi_curator.html"), encoding="utf-8") as fh:
        line = [ln for ln in fh if ln.startswith("const DATA = ")][0]
    data, _ = json.JSONDecoder().raw_decode(line[len("const DATA = "):])
    return [(d["uid"], d["m"]) for d in data]


def test_curator_sections_written():
    out_root = build()
    path = os.path.join(out_root, "curation", "curator_sections.json")
    with open(path, encoding="utf-8") as fh:
        got = json.load(fh)
    assert got["version"] == 1
    assert [(s["uid"], s["marker"]) for s in got["sections"]] == page_uids(out_root)
    assert all(set(s) == {"uid", "marker", "img", "rgb"} for s in got["sections"])


def test_other_out_not_recorded():
    tmp = tempfile.mkdtemp()
    out_root = build(["--out", os.path.join(tmp, "copy.html")])
    assert not os.path.exists(os.path.join(out_root, "curation", "curator_sections.json"))


if __name__ == "__main__":
    _plainrun.main(globals())
