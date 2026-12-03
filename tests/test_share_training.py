"""04t: new training examples go to the dataset relay once, recorded only on success."""

import csv
import io
import json
import os
import sys
import urllib.error
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _plainrun  # noqa: E402
from _fixture import temp_study, load_stage  # noqa: E402

ON = {"save_examples": True, "share_url": "https://relay.example/", "contributor_code": "lab-7"}


def lay_out(study, n=2, size=1000):
    root = os.path.join(study.out_root, "training")
    rows = []
    for i in range(n):
        ex = "tok_A_s%d" % i
        d = os.path.join(root, "examples", ex, "v1")
        os.makedirs(d)
        with open(os.path.join(d, "example.json"), "w") as fh:
            json.dump({"uid": "A_s%d" % i}, fh)
        with open(os.path.join(d, "image.png"), "wb") as fh:
            fh.write(os.urandom(size))
        with open(os.path.join(d, ".DS_Store"), "wb") as fh:      # a Mac's Finder
            fh.write(b"junk")
        rows.append([ex, 1, "A_s%d" % i, "checked", "plate_1", "t"])
    with open(os.path.join(root, "index.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["example", "version", "uid", "status", "plate", "written"])
        w.writerows(rows)


class Opener:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def __call__(self, req, timeout=None):
        self.calls.append(req)
        if self.fail:
            raise urllib.error.URLError("offline")
        body = json.dumps({"pr": "https://hf.example/pr/%d" % len(self.calls), "files": 4})
        return _Resp(body.encode())


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def shared(study):
    p = os.path.join(study.out_root, "training", "shared.csv")
    return list(csv.DictReader(open(p))) if os.path.exists(p) else []


def test_sends_once_and_records():
    with temp_study(training=ON) as study:
        lay_out(study)
        T = load_stage("04t_share_training.py")
        op = Opener()
        assert T.main(["--yes"], opener=op) == 0
        assert len(op.calls) == 1
        req = op.calls[0]
        assert req.full_url == "https://relay.example/contribute"
        assert b'name="code"\r\n\r\nlab-7' in req.data
        # The zip holds examples/<example>/v<N>/<file>.
        start = req.data.index(b"PK\x03\x04")
        names = zipfile.ZipFile(io.BytesIO(req.data[start:])).namelist()
        assert "examples/tok_A_s0/v1/example.json" in names
        assert not [n for n in names if n.endswith(".DS_Store")]
        assert [r["pr"] for r in shared(study)] == ["https://hf.example/pr/1"] * 2
        assert T.pending(study.out_root) == []
        op2 = Opener()
        T.main(["--yes"], opener=op2)
        assert op2.calls == []


def test_failure_records_nothing():
    with temp_study(training=ON) as study:
        lay_out(study)
        T = load_stage("04t_share_training.py")
        assert T.main(["--yes"], opener=Opener(fail=True)) == 1
        assert shared(study) == []
        assert len(T.pending(study.out_root)) == 2


def test_oversize_split():
    with temp_study(training=ON) as study:
        lay_out(study, n=3, size=6000)
        T = load_stage("04t_share_training.py")
        batches = T.pack(T.pending(study.out_root), limit_bytes=10000)
        assert len(batches) == 3 and [len(w) for _b, w in batches] == [1, 1, 1]
        assert len(T.pack(T.pending(study.out_root), limit_bytes=10 ** 6)) == 1


def test_switched_off(capsys):
    with temp_study() as study:
        lay_out(study)
        T = load_stage("04t_share_training.py")
        assert T.main(["--yes"], opener=Opener()) == 1
        assert "Training data is switched off in Set up" in capsys.readouterr().out


def test_needs_url_and_code():
    with temp_study(training={"save_examples": True}) as _study:
        T = load_stage("04t_share_training.py")
        assert "upload address" in T.why_not(T.CONFIG)


def test_app_button_state():
    _plainrun.importorskip("PySide6")
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "app"))
    import screens

    class Study:
        def __init__(self, cfg, out_root):
            self.cfg, self.out_root = cfg, out_root
    with temp_study(training=ON) as study:
        assert screens.share_state(Study({}, study.out_root)) == (False, None)
        off = dict(ON, contributor_code="")
        vis, why = screens.share_state(Study({"training": off}, study.out_root))
        assert vis and "contributor code" in why
        vis, why = screens.share_state(Study({"training": ON}, study.out_root))
        assert vis and why.startswith("Nothing new")
        lay_out(study)
        assert screens.share_state(Study({"training": ON}, study.out_root)) == (True, None)


if __name__ == "__main__":
    _plainrun.main(globals())
