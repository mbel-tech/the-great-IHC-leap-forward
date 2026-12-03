"""The upload relay accepts only well-formed example folders, and only adds."""

import io
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "relay"))
import _plainrun  # noqa: E402
import contrib as C  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64
GOOD = {"example.json": json.dumps({"schema": 1, "czi_file": "AN1_1a.czi"}).encode(),
        "image.png": PNG, "mask.png": PNG, "counterstain.png": PNG,
        "outline.geojson": b'{"type": "FeatureCollection", "features": []}'}
CODES = {"lab-7"}
MB = 2 ** 20


def bundle(files=None, folder="examples/tok_A_s1/v1/", extra=()):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in (files or GOOD).items():
            zf.writestr(folder + name, data)
        for name, data in extra:
            zf.writestr(name, data)
    return buf.getvalue()


def refused(blob, code="lab-7", existing=(), max_bytes=200 * MB):
    try:
        C.check(blob, CODES, code, set(existing), max_bytes)
    except C.Refused as e:
        return str(e)
    return None


def test_good_bundle_passes():
    got = C.check(bundle(), CODES, "lab-7", set(), 200 * MB)
    assert sorted(p for p, _ in got) == sorted("examples/tok_A_s1/v1/" + n for n in GOOD)


def test_marker_images_pass():
    files = dict(GOOD)
    del files["image.png"]
    files["image_AF568.png"] = PNG
    assert refused(bundle(files)) is None


def test_refusals():
    assert refused(bundle(), code="nope") == "unknown contributor code"
    assert refused(bundle(), code="") == "unknown contributor code"
    assert "too large" in refused(bundle(), max_bytes=10)
    assert refused(b"not a zip") == "not a zip file"
    assert "not an example file" in refused(bundle(extra=[("../evil.png", PNG)]))
    assert "not an example file" in refused(bundle(extra=[("README.md", b"x")]))
    assert "not an example file" in refused(bundle(folder="examples/../x/v1/"))
    assert "file type" in refused(bundle(extra=[("examples/tok_A_s1/v1/run.py", b"x")]))
    no_json = dict(GOOD)
    del no_json["example.json"]
    assert "no example.json" in refused(bundle(no_json))
    bad = dict(GOOD, **{"example.json": b'{"schema": 2}'})
    assert "schema 1" in refused(bundle(bad))
    leak = dict(GOOD, **{"example.json": json.dumps({"schema": 1, "src": "C:\\Users\\x\\a.czi"}).encode()})
    assert "folder path" in refused(bundle(leak))
    leak2 = dict(GOOD, **{"example.json": json.dumps({"schema": 1, "src": "/home/x"}).encode()})
    assert "folder path" in refused(bundle(leak2))
    fake = dict(GOOD, **{"mask.png": b"GIF89a"})
    assert "not a PNG" in refused(bundle(fake))
    got = C.check(bundle(), CODES, "lab-7", {"examples/tok_A_s1/v1/mask.png"}, 200 * MB)
    assert "examples/tok_A_s1/v1/mask.png" not in [p for p, _ in got] and len(got) == 4
    every = {"examples/tok_A_s1/v1/" + n for n in GOOD}
    assert C.check(bundle(), CODES, "lab-7", every, 200 * MB) == []


def test_zip_bomb_refused():
    files = dict(GOOD, **{"image.png": PNG + b"\0" * (8 * MB)})
    assert "unpacks" in refused(bundle(files))


def test_rate_limit():
    t = [0.0]
    lim = C.RateLimit(per_hour=20, clock=lambda: t[0])
    assert all(lim.allow("a") for _ in range(20))
    assert not lim.allow("a")
    assert lim.allow("b")
    t[0] = 3601
    assert lim.allow("a")


def test_endpoint_opens_a_pull_request():
    _plainrun.importorskip("fastapi")
    _plainrun.importorskip("httpx")
    _plainrun.importorskip("multipart")
    os.environ.update(DATASET="lab/ds", CONTRIBUTOR_CODES="lab-7,lab-8", HF_TOKEN="x")
    sys.modules.pop("app", None)
    import app as A
    from fastapi.testclient import TestClient

    calls = {}

    class FakeApi:
        def list_repo_files(self, repo, repo_type=None):
            return ["README.md"]

        def create_commit(self, **kw):
            calls.update(kw)
            return type("Info", (), {"pr_url": "https://hf.example/lab/ds/discussions/3"})()
    A.hf_api = FakeApi
    c = TestClient(A.app)
    r = c.post("/contribute", data={"code": "lab-8"},
               files={"bundle": ("b.zip", bundle(), "application/zip")})
    assert r.status_code == 200, r.text
    assert r.json() == {"pr": "https://hf.example/lab/ds/discussions/3", "files": 5}
    assert calls["create_pr"] is True and calls["repo_type"] == "dataset"
    assert calls["repo_id"] == "lab/ds" and len(calls["operations"]) == 5
    r = c.post("/contribute", data={"code": "bad"},
               files={"bundle": ("b.zip", bundle(), "application/zip")})
    assert r.status_code == 403


def test_the_apps_upload_is_what_the_relay_reads():
    """04t's own multipart body, sent through the relay's real endpoint."""
    _plainrun.importorskip("fastapi")
    _plainrun.importorskip("httpx")
    _plainrun.importorskip("multipart")
    from _fixture import temp_study, load_stage
    os.environ.update(DATASET="lab/ds", CONTRIBUTOR_CODES="lab-7", HF_TOKEN="x")
    sys.modules.pop("app", None)
    import app as A
    from fastapi.testclient import TestClient

    class FakeApi:
        def list_repo_files(self, repo, repo_type=None):
            return []

        def create_commit(self, **kw):
            return type("Info", (), {"pr_url": "https://hf.example/pr/1"})()
    A.hf_api = FakeApi
    client = TestClient(A.app)

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req, timeout=None):
        r = client.post("/contribute", content=req.data,
                        headers={"Content-Type": req.get_header("Content-type")})
        assert r.status_code == 200, r.text
        return Resp(r.content)
    with temp_study():
        T = load_stage("04t_share_training.py")
        assert T.send("http://relay", "lab-7", bundle(), opener) == {
            "pr": "https://hf.example/pr/1", "files": 5}


if __name__ == "__main__":
    _plainrun.main(globals())
