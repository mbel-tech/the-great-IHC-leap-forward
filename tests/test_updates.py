"""In-app updates: the release package, the check, the swap and the undo.

Everything here runs on a throwaway copy or a fake install folder, never on the
repository itself or anyone's studies. The network is never touched: release
assets are served from file:// URLs.

Run:  python tests/test_updates.py
"""

import hashlib
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "packaging"))
sys.path.insert(0, os.path.join(REPO, "app"))

import make_update as MU                                    # noqa: E402
import updates as UP                                        # noqa: E402
import update_apply as UA                                   # noqa: E402

os.environ["no_proxy"] = os.environ["NO_PROXY"] = "127.0.0.1,localhost"

failures = []

# What build.ps1 writes: pip freeze, then the interpreter and R.
BUNDLE_VERSIONS = "numpy==2.3.1\nPySide6==6.9.0\ntensorflow==2.20.0\npython==3.13.5\nR==4.5.1\n"


def chk(name, got, want):
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {name:60} {got!r}")
    if not ok:
        failures.append(name)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


def fake_repo(root):
    """A tiny app/ and a BUNDLE_VERSIONS.txt, enough to build a package from."""
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, "BUNDLE_VERSIONS.txt"), "w") as fh:
        fh.write(BUNDLE_VERSIONS)
    for part in ("app", "scripts", "analysis", "atlas"):
        os.makedirs(os.path.join(root, part, "__pycache__"), exist_ok=True)
        with open(os.path.join(root, part, "marker.txt"), "w") as fh:
            fh.write(part)
        with open(os.path.join(root, part, "__pycache__", "x.cpython-313.pyc"), "wb") as fh:
            fh.write(b"\0")
    with open(os.path.join(root, "app", "__main__.py"), "w") as fh:
        fh.write("print('ok')\n")
    for f in ("config.example.json", "README.md"):
        with open(os.path.join(root, f), "w") as fh:
            fh.write("{}" if f.endswith(".json") else "# readme\n")
    return root


TMP = tempfile.mkdtemp(prefix="ls-updates-")
try:
    # ------------------------------------------------------------ the package
    # Built from a small fake repo: the real atlas is 250 MB.
    src = fake_repo(os.path.join(TMP, "src"))
    out = os.path.join(TMP, "dist")
    zpath, apath, mpath = MU.build_package(src, "9.9.9", out, src)
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        version_file = json.loads(z.read("VERSION.json"))
    with zipfile.ZipFile(apath) as z:
        atlas_names = z.namelist()
    chk("code package holds app/__main__.py", "app/__main__.py" in names, True)
    chk("code package holds scripts/", any(n.startswith("scripts/") for n in names), True)
    chk("code package leaves atlas/ out", any(n.startswith("atlas/") for n in names), False)
    chk("atlas package holds only atlas/", all(n.startswith("atlas/") for n in atlas_names)
        and bool(atlas_names), True)
    chk("code package holds config.example.json", "config.example.json" in names, True)
    chk("no __pycache__", any("__pycache__" in n or n.endswith(".pyc")
                              for n in names + atlas_names), False)
    chk("no runtime/", any(n.startswith("runtime/") for n in names), False)
    chk("VERSION.json version", version_file["version"], "9.9.9")
    chk("code package name", os.path.basename(zpath), "The-Great-IHC-Leap-Forward-code-9.9.9.zip")
    chk("atlas package name", os.path.basename(apath), "The-Great-IHC-Leap-Forward-atlas-9.9.9.zip")
    chk("manifest name", os.path.basename(mpath), "update-9.9.9.json")

    manifest = json.load(open(mpath))
    for kind, path in (("code", zpath), ("atlas", apath)):
        entry = manifest["packages"][kind]
        chk(f"manifest {kind} size", entry["size"], os.path.getsize(path))
        chk(f"manifest {kind} sha256", entry["sha256"], sha256(path))
        chk(f"manifest {kind} name", entry["name"], os.path.basename(path))
    for key in ("runtime_fingerprint", "atlas_fingerprint"):
        chk(f"manifest {key} = VERSION.json's", manifest[key], version_file[key])

    fa0 = MU.atlas_fingerprint(src)
    with open(os.path.join(src, "atlas", "marker.txt"), "a") as fh:
        fh.write("changed")
    chk("atlas fingerprint changes with a plate", MU.atlas_fingerprint(src) != fa0, True)

    # ------------------------------------------------------------ the fingerprint
    # Of the libraries actually built into the runtime, not of the requirement
    # files: those say ">=", so two builds of the same files can differ.
    b1 = fake_repo(os.path.join(TMP, "b1"))
    fp = MU.runtime_fingerprint(b1)
    chk("fingerprint stable", MU.runtime_fingerprint(b1), fp)
    chk("fingerprint is sha256 hex", len(fp), 64)
    vf = os.path.join(b1, "BUNDLE_VERSIONS.txt")
    open(vf, "w", newline="\r\n").write("".join(reversed(BUNDLE_VERSIONS.splitlines(True))))
    chk("fingerprint ignores line order and CRLF", MU.runtime_fingerprint(b1), fp)
    open(vf, "w").write(BUNDLE_VERSIONS.replace("numpy==2.3.1", "numpy==2.4.0"))
    chk("fingerprint changes with a library version", MU.runtime_fingerprint(b1) != fp, True)
    open(vf, "w").write(BUNDLE_VERSIONS.replace("python==3.13.5", "python==3.13.6"))
    chk("fingerprint changes with the Python version", MU.runtime_fingerprint(b1) != fp, True)
    open(vf, "w").write(BUNDLE_VERSIONS.replace("R==4.5.1", "R==4.5.2"))
    chk("fingerprint changes with the R version", MU.runtime_fingerprint(b1) != fp, True)
    try:
        MU.runtime_fingerprint(os.path.join(TMP, "no-bundle"))
        chk("no BUNDLE_VERSIONS.txt is an error", "no error", "error")
    except OSError:
        chk("no BUNDLE_VERSIONS.txt is an error", "error", "error")

    b2 = fake_repo(os.path.join(TMP, "b2"))
    vpath = MU.write_version_file(b2, "1.2", src)
    chk("write_version_file", json.load(open(vpath)),
        {"version": "1.2", "runtime_fingerprint": fp,
         "atlas_fingerprint": MU.atlas_fingerprint(src)})

    # ------------------------------------------------------------ versions
    chk("v1 < v1.1", UP.parse_version("v1") < UP.parse_version("v1.1"), True)
    chk("v1.1 < v1.2.3", UP.parse_version("v1.1") < UP.parse_version("v1.2.3"), True)
    chk("v1.10 > v1.9", UP.parse_version("v1.10") > UP.parse_version("v1.9"), True)
    chk("v1.0 == v1", UP.parse_version("v1.0") == UP.parse_version("v1"), True)
    chk("nightly is not a version", UP.parse_version("nightly"), None)
    chk("v1-beta is not a version", UP.parse_version("v1-beta"), None)

    # ------------------------------------------------------------ deciding
    def url(path):
        return "file://" + os.path.abspath(path).replace(os.sep, "/")

    rel_dir = os.path.join(TMP, "release")
    src2 = fake_repo(os.path.join(TMP, "src2"))
    code_zip, atlas_zip, man = MU.build_package(src2, "1.3", rel_dir, src2)
    manifest = json.load(open(man))
    release = {
        "tag_name": "v1.3", "body": "What changed", "html_url": "https://example/rel",
        "assets": [{"name": os.path.basename(p), "browser_download_url": url(p)}
                   for p in (code_zip, atlas_zip, man)]
                  + [{"name": "The-Great-IHC-Leap-Forward-Setup-1.3.exe",
                      "browser_download_url": "https://example/setup.exe"}],
    }
    same = {"version": "1.2", "runtime_fingerprint": manifest["runtime_fingerprint"],
            "atlas_fingerprint": manifest["atlas_fingerprint"]}

    d = UP.decide(dict(same, version="1.3"), release, manifest)
    chk("same version -> current", d.kind, "current")
    d = UP.decide(dict(same, version="2.0"), release, manifest)
    chk("older release -> current (never a downgrade)", d.kind, "current")
    d = UP.decide(same, release, manifest)
    chk("newer, same runtime -> code", d.kind, "code")
    chk("code: only the code package when the atlas is the same",
        [x["name"] for x in d.downloads], [os.path.basename(code_zip)])
    chk("code: notes and version", (d.version, d.notes), ("1.3", "What changed"))
    d = UP.decide(dict(same, atlas_fingerprint="old"), release, manifest)
    chk("atlas changed -> both packages", len(d.downloads), 2)
    d = UP.decide(dict(same, runtime_fingerprint="old"), release, manifest)
    chk("runtime changed -> installer", d.kind, "installer")
    chk("installer url", d.installer_url, "https://example/setup.exe")
    mac_release = dict(release, assets=release["assets"] + [
        {"name": "The-Great-IHC-Leap-Forward-1.3-mac.dmg",
         "browser_download_url": "https://example/app.dmg"}])
    d = UP.decide(dict(same, runtime_fingerprint="mac"), mac_release, manifest, platform="darwin")
    chk("mac: installer url is the disk image", d.installer_url, "https://example/app.dmg")
    d = UP.decide(dict(same, runtime_fingerprint="mac"), mac_release, manifest, platform="win32")
    chk("windows: installer url is still the Setup .exe", d.installer_url,
        "https://example/setup.exe")
    chk("mac interpreter path", UP.runtime_python("R", "darwin").replace(os.sep, "/"),
        "R/runtime/bin/python3")
    chk("windows interpreter path", UP.runtime_python("R", "win32").replace(os.sep, "/"),
        "R/runtime/python.exe")
    d = UP.decide(same, release, None)
    chk("no manifest -> installer", d.kind, "installer")
    d = UP.decide(same, dict(release, tag_name="nightly"), manifest)
    chk("unversioned tag -> current", d.kind, "current")
    d = UP.decide(same, release, dict(manifest, version="1.4"))
    chk("manifest for another version -> installer", d.kind, "installer")

    t0 = __import__("time").time()
    try:
        UP.fetch_latest(timeout=5, url="http://127.0.0.1:9/")
        chk("offline -> UpdateError", "no error", "UpdateError")
    except UP.UpdateError:
        chk("offline -> UpdateError", "UpdateError", "UpdateError")
    chk("offline fails fast", __import__("time").time() - t0 < 6, True)
    chk("fetch_manifest from the release", UP.fetch_manifest(release)["version"], "1.3")

    # check(): a manifest that cannot be fetched, or an install folder that
    # cannot be written, means the installer rather than a failed check.
    inst0 = os.path.join(TMP, "check-inst")
    os.makedirs(inst0)
    with open(os.path.join(inst0, "VERSION.json"), "w") as fh:
        json.dump(same, fh)
    broken = dict(release, assets=[a if not a["name"].startswith("update-") else
                                   dict(a, browser_download_url="http://127.0.0.1:9/m.json")
                                   for a in release["assets"]])
    rel_json = os.path.join(TMP, "release.json")
    json.dump(broken, open(rel_json, "w"))
    chk("manifest unreachable -> installer", UP.check(inst0, url=url(rel_json)).kind, "installer")
    json.dump(release, open(rel_json, "w"))
    chk("check() end to end -> code", UP.check(inst0, url=url(rel_json)).kind, "code")
    real_writable = UP._writable
    UP._writable = lambda root: False
    try:
        chk("install folder not writable -> installer",
            UP.check(inst0, url=url(rel_json)).kind, "installer")
    finally:
        UP._writable = real_writable
    chk("a writable folder is writable", UP._writable(inst0), True)

    # ------------------------------------------------------------ staging
    def fake_install(path, version="1.2"):
        fake_repo(path)
        os.makedirs(os.path.join(path, "runtime"), exist_ok=True)
        open(os.path.join(path, "runtime", "python.exe"), "w").close()
        with open(os.path.join(path, "VERSION.json"), "w") as fh:
            json.dump(dict(same, version=version), fh)
        return path

    inst = fake_install(os.path.join(TMP, "install"))
    d = UP.decide(UP.installed_info(inst), release, manifest)
    new = UP.stage(inst, d)
    chk("staged into updates/new-1.3", os.path.relpath(new, inst).replace(os.sep, "/"),
        "updates/new-1.3")
    chk("staged app/__main__.py", os.path.exists(os.path.join(new, "app", "__main__.py")), True)
    chk("staged VERSION.json", UP.installed_info(new)["version"], "1.3")
    chk("staged leaves the live install alone",
        UP.installed_info(inst)["version"], "1.2")

    # What stage() reports: every download first, then unpacking, then the
    # check, so a progress bar fed from it only ever moves forward.
    heard = []
    both = UP.decide(dict(UP.installed_info(inst), atlas_fingerprint="old"), release, manifest)
    chk("code and atlas both downloaded", len(both.downloads), 2)
    UP.stage(inst, both, lambda name, done, size: heard.append((name, done, size)))
    steps = [n if n.startswith("@") else "download" for n, _d, _s in heard]
    first_unpack = steps.index(UP.UNPACK)
    chk("all downloads come before any unpacking",
        set(steps[:first_unpack]), {"download"})
    chk("unpacking is followed only by the check",
        steps[first_unpack:], [UP.UNPACK] * (len(steps) - first_unpack - 1) + [UP.CHECK])
    unpacked = [(d, s) for n, d, s in heard if n == UP.UNPACK]
    chk("unpack count goes up one file at a time",
        [d for d, _s in unpacked], list(range(1, len(unpacked) + 1)))
    chk("unpack total covers both packages and ends full",
        {s for _d, s in unpacked}, {unpacked[-1][0]})

    bad = UP.decide(UP.installed_info(inst), release,
                    dict(manifest, packages=dict(manifest["packages"],
                         code=dict(manifest["packages"]["code"], sha256="0" * 64))))
    try:
        UP.stage(inst, bad)
        chk("bad hash refused", "staged", "UpdateError")
    except UP.UpdateError:
        chk("bad hash refused", "UpdateError", "UpdateError")
    left = sorted(os.listdir(os.path.join(inst, "updates")))
    chk("bad hash leaves no new-* or download", [n for n in left if n.startswith("new-")
                                                  or n == "download"], [])

    other_dir = os.path.join(TMP, "release-other")
    oc, oa, om = MU.build_package(src2, "1.4", other_dir, src2)
    wrong = dict(release, assets=[{"name": os.path.basename(code_zip),
                                    "browser_download_url": url(oc)}])
    om_d = json.load(open(om))
    wrong_manifest = dict(manifest, packages={"code": dict(om_d["packages"]["code"],
                                                          name=os.path.basename(code_zip))})
    try:
        UP.stage(inst, UP.decide(UP.installed_info(inst), wrong, wrong_manifest))
        chk("package for another version refused", "staged", "UpdateError")
    except UP.UpdateError:
        chk("package for another version refused", "UpdateError", "UpdateError")

    os.makedirs(os.path.join(inst, "updates"), exist_ok=True)
    with open(os.path.join(inst, "updates", "last-result.txt"), "w") as fh:
        fh.write("Updated to 1.3")
    chk("last_result read once", UP.last_result(inst), "Updated to 1.3")
    chk("last_result then gone", UP.last_result(inst), None)
    chk("source tree is not an install", UP.installed_info(REPO) is None
        or not os.path.exists(os.path.join(REPO, "runtime", "python.exe")), True)

    # ------------------------------------------------------------ applying
    def snapshot(root, skip=("updates",) + UA.PARTS):
        """Every file outside the managed parts and updates/, with its content."""
        out = {}
        for dirpath, dirnames, filenames in os.walk(root):
            rel = os.path.relpath(dirpath, root)
            if rel != "." and rel.split(os.sep)[0] in skip:
                continue
            for n in filenames:
                if rel == "." and n in skip:
                    continue
                out[os.path.join(rel, n)] = open(os.path.join(dirpath, n), "rb").read()
        return out

    def marker(root, part="app"):
        return open(os.path.join(root, part, "marker.txt")).read()

    def make_update(inst):
        """A staged new-1.3 whose markers say 'new', and which drops scripts/old.py."""
        new = os.path.join(inst, "updates", "new-1.3")
        shutil.rmtree(new, ignore_errors=True)
        for part in ("app", "scripts", "analysis"):
            os.makedirs(os.path.join(new, part))
            with open(os.path.join(new, part, "marker.txt"), "w") as fh:
                fh.write("new " + part)
        shutil.copyfile(os.path.join(inst, "README.md"), os.path.join(new, "README.md"))
        with open(os.path.join(new, "VERSION.json"), "w") as fh:
            json.dump(dict(same, version="1.3"), fh)
        return new

    def fresh_install(name):
        inst = fake_install(os.path.join(TMP, name))
        with open(os.path.join(inst, "scripts", "old.py"), "w") as fh:
            fh.write("gone in 1.3")
        os.makedirs(os.path.join(inst, "studies"))
        with open(os.path.join(inst, "studies", "study.json"), "w") as fh:
            fh.write("{}")
        return inst

    inst = fresh_install("apply-ok")
    before = snapshot(inst)
    ok = UA.apply(inst, make_update(inst), check=lambda r: True)
    chk("apply: returns ok", ok, "ok")
    chk("apply: new app in place", marker(inst), "new app")
    chk("apply: version is 1.3", UP.installed_info(inst)["version"], "1.3")
    chk("apply: file the release dropped is gone",
        os.path.exists(os.path.join(inst, "scripts", "old.py")), False)
    chk("apply: atlas (not in the update) kept", marker(inst, "atlas"), "atlas")
    chk("apply: old app kept in previous/", marker(os.path.join(inst, "updates", "previous")), "app")
    chk("apply: undo possible", UP.can_undo(inst), True)
    chk("apply: staged folder removed", os.path.exists(os.path.join(inst, "updates", "new-1.3")), False)
    chk("apply: nothing else touched", snapshot(inst) == before, True)

    ok = UA.undo(inst, check=lambda r: True)
    chk("undo: returns ok", ok, "ok")
    chk("undo: old app back", marker(inst), "app")
    chk("undo: version is 1.2", UP.installed_info(inst)["version"], "1.2")
    chk("undo: dropped file back", os.path.exists(os.path.join(inst, "scripts", "old.py")), True)
    chk("undo: atlas kept", marker(inst, "atlas"), "atlas")
    chk("undo: nothing else touched", snapshot(inst) == before, True)

    inst = fresh_install("apply-check-fails")
    ok = UA.apply(inst, make_update(inst), check=lambda r: False)
    chk("check fails: returns undone", ok, "undone")
    chk("check fails: old app back", marker(inst), "app")
    chk("check fails: old scripts back", marker(inst, "scripts"), "scripts")
    chk("check fails: version is 1.2", UP.installed_info(inst)["version"], "1.2")
    chk("check fails: no undo offered", UP.can_undo(inst), False)

    inst = fresh_install("apply-move-fails")
    real_move = UA._move

    def locked(src, dst):
        if os.path.basename(src) == "analysis" and "updates" not in os.path.relpath(src, inst):
            raise PermissionError("locked by another program")
        return real_move(src, dst)

    UA._move, UA.RETRY_DELAY = locked, 0
    try:
        ok = UA.apply(inst, make_update(inst), check=lambda r: True)
    finally:
        UA._move, UA.RETRY_DELAY = real_move, 1.0
    chk("move fails: returns undone", ok, "undone")
    chk("move fails: app back", marker(inst), "app")
    chk("move fails: scripts back", marker(inst, "scripts"), "scripts")
    chk("move fails: analysis untouched", marker(inst, "analysis"), "analysis")
    chk("move fails: version is 1.2", UP.installed_info(inst)["version"], "1.2")

    # A failed update keeps the undo of the update before it.
    inst = fresh_install("apply-twice")
    UA.apply(inst, make_update(inst), check=lambda r: True)
    second = make_update(inst)
    with open(os.path.join(second, "VERSION.json"), "w") as fh:
        json.dump(dict(same, version="1.4"), fh)
    chk("second update fails", UA.apply(inst, second, check=lambda r: False), "undone")
    chk("second fails: still on 1.3", UP.installed_info(inst)["version"], "1.3")
    chk("second fails: undo to 1.2 still there", UP.can_undo(inst), True)
    chk("second fails: previous is 1.2",
        UP.installed_info(os.path.join(inst, "updates", "previous"))["version"], "1.2")

    # Rolling back can itself be blocked (antivirus scanning the new app/).
    # Then the old parts must survive somewhere, and the result must say so.
    inst = fresh_install("rollback-blocked")
    new = make_update(inst)

    def stuck(src, dst):
        if os.path.relpath(src, inst) == "app" and "new-" in dst:
            raise PermissionError("still being scanned")
        return real_move(src, dst)

    UA._move, UA.RETRY_DELAY = stuck, 0
    try:
        ok = UA.apply(inst, new, check=lambda r: False)
    finally:
        UA._move, UA.RETRY_DELAY = real_move, 1.0
    chk("rollback blocked: returns stuck", ok, "stuck")
    kept = [os.path.join(dp, "marker.txt") for dp, dn, fn in os.walk(os.path.join(inst, "updates"))
            if "marker.txt" in fn and os.path.basename(dp) == "app"]
    chk("rollback blocked: the old app is kept under updates/",
        any(open(p).read() == "app" for p in kept), True)
    chk("rollback blocked: the rest was put back", marker(inst, "scripts"), "scripts")
    chk("rollback blocked: result names the folder",
        "updates" in UA.result_text("apply", ok, "1.2", "1.3", inst), True)

    # The helper dies half way (power cut, killed): nothing in-process catches that, so it is
    # simulated by a move raising something that is not an OSError.
    class Killed(BaseException):
        pass

    journal = UA.journal_path

    def kill_on(pred):
        def move(src, dst):
            if pred(src, dst):
                raise Killed()
            return real_move(src, dst)
        return move

    # Between the two moves of `app`: the live one is parked, the new one not yet in.
    inst = fresh_install("killed-between-moves")
    new = make_update(inst)
    UA._move = kill_on(lambda src, dst: os.path.relpath(src, inst).startswith("updates")
                       and os.path.basename(src) == "app")
    try:
        UA.apply(inst, new, check=lambda r: True)
        chk("killed: the swap was interrupted", "finished", "killed")
    except Killed:
        pass
    finally:
        UA._move = real_move
    chk("killed: no app folder is left, as in the field",
        os.path.exists(os.path.join(inst, "app")), False)
    chk("killed: the journal says what was going on", os.path.exists(journal(inst)), True)
    text, moved = UA.recover(inst)
    chk("recover: the old app is back", marker(inst), "app")
    chk("recover: the whole install is the old version again",
        (marker(inst, "scripts"), marker(inst, "analysis"), UP.installed_info(inst)["version"]),
        ("scripts", "analysis", "1.2"))
    chk("recover: reports the parts it moved", moved, ["app"])
    chk("recover: the journal and the empty parked folder are gone",
        (os.path.exists(journal(inst)),
         [n for n in os.listdir(os.path.join(inst, "updates")) if n.startswith("parked-")]), (False, []))
    chk("recover: the next start says what happened", "reversed" in (UP.last_result(inst) or ""), True)
    chk("recover: a second call has nothing to do", UA.recover(inst), (None, []))
    chk("recover: the update can be applied again afterwards",
        (UA.apply(inst, make_update(inst), check=lambda r: True), marker(inst)), ("ok", "new app"))

    # Later: app swapped, killed while moving scripts. Everything goes back, the new app too.
    inst = fresh_install("killed-later")
    new = make_update(inst)
    UA._move = kill_on(lambda src, dst: os.path.relpath(src, inst) == "scripts")
    try:
        UA.apply(inst, new, check=lambda r: True)
    except Killed:
        pass
    finally:
        UA._move = real_move
    chk("killed later: the new app was already in", marker(inst), "new app")
    text, moved = UA.recover(inst)
    chk("recover later: back to the old app and scripts",
        (marker(inst), marker(inst, "scripts"), UP.installed_info(inst)["version"]), ("app", "scripts", "1.2"))
    chk("recover later: the new app is back where it was staged", marker(new), "new app")

    # A journal whose helper is still running is left alone (the helper starts interpreters
    # of its own, for the check and compileall, and each one runs this at start-up).
    import subprocess as _sp
    inst = fresh_install("helper-alive")
    UA._move = kill_on(lambda src, dst: os.path.relpath(src, inst).startswith("updates")
                       and os.path.basename(src) == "app")
    try:
        UA.apply(inst, make_update(inst), check=lambda r: True)
    except Killed:
        pass
    finally:
        UA._move = real_move
    with open(journal(inst), encoding="utf-8") as fh:
        j = json.load(fh)
    helper = _sp.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        with open(journal(inst), "w", encoding="utf-8") as fh:
            json.dump(dict(j, pid=helper.pid), fh)
        chk("a live helper's journal is not touched",
            (UA.recover(inst), os.path.exists(os.path.join(inst, "app"))), ((None, []), False))
    finally:
        helper.kill()
        helper.wait()
    chk("...and once it is gone, recovery runs", (UA.recover(inst)[1], marker(inst)), (["app"], "app"))

    # A hand-over to previous/ that fails (files held open on Windows) must not lose the
    # version just replaced, nor leave a half-deleted undo copy.
    inst = fresh_install("handover-fails")
    UA.apply(inst, make_update(inst), check=lambda r: True)          # previous/ = 1.2
    second = make_update(inst)
    with open(os.path.join(second, "VERSION.json"), "w") as fh:
        json.dump(dict(same, version="1.4"), fh)
    UA._move, UA.RETRY_DELAY = kill_on(lambda src, dst: False), 0

    def handover_locked(src, dst):
        if os.path.basename(src).startswith("parked-") and os.path.basename(dst) == "previous":
            raise PermissionError("in use")
        return real_move(src, dst)

    UA._move = handover_locked
    try:
        ok = UA.apply(inst, second, check=lambda r: True)
    finally:
        UA._move, UA.RETRY_DELAY = real_move, 1.0
    chk("hand-over fails: the update itself is ok", (ok, UP.installed_info(inst)["version"]), ("ok", "1.4"))
    parked_left = [n for n in os.listdir(os.path.join(inst, "updates")) if n.startswith("parked-")]
    chk("hand-over fails: parked (1.3) is kept",
        [UP.installed_info(os.path.join(inst, "updates", n))["version"] for n in parked_left], ["1.3"])
    chk("hand-over fails: the old undo copy is whole again",
        UP.installed_info(os.path.join(inst, "updates", "previous"))["version"], "1.2")
    chk("hand-over fails: the message says where the replaced version is",
        parked_left[0] in UA.result_text("apply", ok, "1.3", "1.4", inst), True)
    chk("hand-over fails: no journal is left to undo a good update", os.path.exists(journal(inst)), False)

    # The bundled runtime runs the recovery before `-m app` is looked for - and only when `app`
    # is missing, since every interpreter it starts (stages, workers) passes through there.
    for plat in ("windows", "macos"):
        site = open(os.path.join(REPO, "packaging", plat, "sitecustomize.py")).read()
        chk("%s sitecustomize recovers an interrupted update, only without app/" % plat,
            ("swap-journal.json" in site, "recover(" in site,
             'not os.path.isdir(os.path.join(_root, "app"))' in site), (True, True, True))

    def new_start():
        """A fresh process: recovery is attempted at most once per process per install."""
        for k in [k for k in os.environ if k.startswith(UA.TRIED_ENV)]:
            del os.environ[k]

    def results(inst):
        p = os.path.join(inst, "updates", "last-result.txt")
        return open(p, encoding="utf-8").read().splitlines() if os.path.exists(p) else []

    # Killed after the check passed, while filing the old version as previous/ ("swapped").
    inst = fresh_install("killed-swapped")
    UA._move = kill_on(lambda src, dst: os.path.basename(src).startswith("parked-")
                       and os.path.basename(dst) == "previous")
    try:
        UA.apply(inst, make_update(inst), check=lambda r: True)
    except Killed:
        pass
    finally:
        UA._move = real_move
    with open(journal(inst), encoding="utf-8") as fh:
        chk("swapped: the journal says the new version passed", json.load(fh)["phase"], "swapped")
    new_start()
    text, moved = UA.recover(inst)
    chk("swapped: recovery keeps the new version and files the old one",
        (moved, marker(inst), UP.installed_info(inst)["version"],
         marker(os.path.join(inst, "updates", "previous")), UP.can_undo(inst)),
        ([], "new app", "1.3", "app", True))
    chk("swapped: no journal or parked folder left",
        (os.path.exists(journal(inst)),
         [n for n in os.listdir(os.path.join(inst, "updates")) if n.startswith("parked-")]), (False, []))
    chk("swapped: the next start says so", "finished" in (text or ""), True)

    # Undo killed between its two `app` moves: recovery puts 1.3 back and previous/ is whole again.
    inst = fresh_install("undo-killed")
    UA.apply(inst, make_update(inst), check=lambda r: True)
    UA._move = kill_on(lambda src, dst: os.path.basename(os.path.dirname(src)) == "previous"
                       and os.path.basename(src) == "app")
    try:
        UA.undo(inst, check=lambda r: True)
    except Killed:
        pass
    finally:
        UA._move = real_move
    chk("undo killed: no app folder", os.path.exists(os.path.join(inst, "app")), False)
    new_start()
    text, moved = UA.recover(inst)
    chk("undo killed: recovery puts the version it was on back",
        (moved, marker(inst), UP.installed_info(inst)["version"]), (["app"], "new app", "1.3"))
    chk("undo killed: previous/ is whole again, so Undo still works",
        (marker(os.path.join(inst, "updates", "previous")), UP.can_undo(inst),
         UA.undo(inst, check=lambda r: True), marker(inst)), ("app", True, "ok", "app"))
    chk("undo killed: the message names the undo", "undo of the last update" in (text or ""), True)

    def interrupted(name):
        inst = fresh_install(name)
        UA._move = kill_on(lambda src, dst: os.path.relpath(src, inst).startswith("updates")
                           and os.path.basename(src) == "app")
        try:
            UA.apply(inst, make_update(inst), check=lambda r: True)
        except Killed:
            pass
        finally:
            UA._move = real_move
        new_start()
        return inst

    # Only one process recovers at a time: a lock held by a live process is respected, a dead
    # one's (a crash mid-recovery) is taken over.
    inst = interrupted("lock-held")
    holder = _sp.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    lock = os.path.join(inst, "updates", UA.LOCK)
    try:
        with open(lock, "w") as fh:
            fh.write(str(holder.pid))
        chk("a lock held by a running process: recovery waits for it",
            (UA.recover(inst), os.path.exists(os.path.join(inst, "app"))), ((None, []), False))
    finally:
        holder.kill()
        holder.wait()
    new_start()
    chk("a dead holder's lock is taken over, and released after",
        (UA.recover(inst)[1], marker(inst), os.path.exists(lock)), (["app"], "app", False))

    # A reversal that fails (a locked folder) while the app can start is said once, retried on
    # later starts, and given up after MAX_ATTEMPTS with a single "run the installer".
    inst = fresh_install("recover-locked")
    UA._move = kill_on(lambda src, dst: os.path.relpath(src, inst) == "scripts")   # app swapped, then killed
    try:
        UA.apply(inst, make_update(inst), check=lambda r: True)
    except Killed:
        pass
    finally:
        UA._move = real_move
    new_start()

    def new_app_locked(src, dst):
        if os.path.relpath(src, inst) == "app" and "new-" in dst:
            raise PermissionError("in use")
        return real_move(src, dst)

    UA._move, UA.RETRY_DELAY = new_app_locked, 0
    try:
        first = UA.recover(inst)
        again = UA.recover(inst)                     # same process: sitecustomize, then __main__
        lines = [results(inst)]
        for _ in range(UA.MAX_ATTEMPTS):
            new_start()
            UA.recover(inst)
            lines.append(results(inst))
    finally:
        UA._move, UA.RETRY_DELAY = real_move, 1.0
    chk("failed reversal: the app can still start on what is there", marker(inst), "new app")
    chk("failed reversal: said once, with the reason", ("tried again" in (first[0] or ""), len(lines[0])), (True, 1))
    chk("...not attempted twice in one process", again, (None, []))
    chk("...retried quietly, then given up once, then left alone",
        [len(x) for x in lines], [1, 1, 2, 2])
    chk("...and the last word is to run the installer", "run the installer" in lines[-1][-1], True)
    chk("...the journal is kept for the installer's sake", os.path.exists(journal(inst)), True)

    # Without app/ nothing can start and no screen shows a message, so there is no giving up:
    # every launch tries again (sitecustomize, once each), and when the lock clears it works.
    inst = interrupted("recover-locked-no-app")

    def parked_locked(src, dst):
        if "parked-" in src:
            raise PermissionError("in use")
        return real_move(src, dst)

    UA._move, UA.RETRY_DELAY = parked_locked, 0
    try:
        tells = []
        for _ in range(UA.MAX_ATTEMPTS + 2):
            new_start()
            UA.recover(inst)
            tells.append(len(results(inst)))
    finally:
        UA._move, UA.RETRY_DELAY = real_move, 1.0
    chk("no app/: failing launches are not counted, and said only once",
        (tells, os.path.exists(os.path.join(inst, "app"))), ([1] * (UA.MAX_ATTEMPTS + 2), False))
    new_start()
    chk("...and the launch after the lock clears puts app back", (UA.recover(inst)[1], marker(inst)),
        (["app"], "app"))
    chk("...leaving no journal or count behind",
        (os.path.exists(journal(inst)), os.path.exists(journal(inst) + ".tries")), (False, False))

    # If the journal cannot be rewritten the count goes to a side file; if nothing can be
    # written, the first-failure message is not repeated on every start.
    inst = fresh_install("tries-side-file")
    UA._move = kill_on(lambda src, dst: os.path.relpath(src, inst) == "scripts")
    try:
        UA.apply(inst, make_update(inst), check=lambda r: True)
    except Killed:
        pass
    finally:
        UA._move = real_move
    real_wj = UA._write_journal

    def journal_locked(root, data):
        raise PermissionError("journal in use")

    UA._write_journal, UA._move, UA.RETRY_DELAY = journal_locked, new_app_locked, 0
    try:
        lines = []
        for _ in range(UA.MAX_ATTEMPTS + 1):
            new_start()
            UA.recover(inst)
            lines.append(len(results(inst)))
        with open(journal(inst) + ".tries", encoding="utf-8") as fh:
            side = json.load(fh)
    finally:
        UA._write_journal, UA._move, UA.RETRY_DELAY = real_wj, real_move, 1.0
    chk("journal not writable: counted in a side file, said once, then given up once",
        (lines, side), ([1, 1, 2, 2], {"attempts": UA.MAX_ATTEMPTS, "told": True}))

    # A count left beside an earlier journal must not carry over to a new swap: read with
    # the new journal, an interrupted update would give up at once without trying.
    inst = fresh_install("tries-left-over")
    os.makedirs(os.path.join(inst, "updates"), exist_ok=True)
    with open(journal(inst) + ".tries", "w", encoding="utf-8") as fh:
        json.dump({"attempts": UA.MAX_ATTEMPTS, "told": True}, fh)
    UA._move = kill_on(lambda src, dst: os.path.relpath(src, inst) == "scripts")
    try:
        UA.apply(inst, make_update(inst), check=lambda r: True)
    except Killed:
        pass
    finally:
        UA._move = real_move
    chk("a new swap clears an old journal's recovery count",
        os.path.exists(journal(inst) + ".tries"), False)
    new_start()
    chk("...so the interrupted update is put back on the next start",
        (UA.recover(inst)[1] != [], marker(inst)), (True, "app"))

    # A stale lock is taken over by renaming it aside; one that turned fresh in between (another
    # process took it over) is given back. The lock is released only if it is still ours.
    inst = fresh_install("lock-race")
    os.makedirs(os.path.join(inst, "updates"), exist_ok=True)
    lock = os.path.join(inst, "updates", UA.LOCK)
    with open(lock, "w") as fh:
        fh.write("999999999")                                  # a dead holder
    real_holder = UA._lock_holder
    calls = []

    def racing_holder(path):
        got = real_holder(path)
        calls.append(path)
        if len(calls) == 1:                                    # judged stale... then taken over
            os.remove(lock)
            with open(lock, "w") as fh:
                fh.write(str(holder2.pid))
        return got

    holder2 = _sp.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    UA._lock_holder = racing_holder
    try:
        took = UA._take_lock(inst)
        held = open(lock).read()
    finally:
        UA._lock_holder = real_holder
        holder2.kill()
        holder2.wait()
    chk("a lock taken over between judging and renaming is given back",
        (took, held), (None, str(holder2.pid)))

    # ...but never over a THIRD process's lock written at the path while it was aside:
    # "it is free" checked, then that process writes its lock, then the put-back. The
    # check is made to say "free" once, which is that window.
    with open(lock, "w") as fh:
        fh.write("999999999")
    calls.clear()
    third = "777777777"

    def racing_holder3(path):
        got = real_holder(path)
        calls.append(path)
        if len(calls) == 1:
            os.remove(lock)
            with open(lock, "w") as fh:
                fh.write(str(holder2.pid))
        elif len(calls) == 2:                                  # the aside is being checked
            with open(lock, "w") as fh:
                fh.write(third)
        return got

    real_exists = UA.os.path.exists
    UA.os.path.exists = lambda p: False if p == lock else real_exists(p)
    holder2 = _sp.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    UA._lock_holder = racing_holder3
    try:
        took = UA._take_lock(inst)
        held = open(lock).read()
    finally:
        UA._lock_holder = real_holder
        UA.os.path.exists = real_exists
        holder2.kill()
        holder2.wait()
    chk("a third process's fresh lock is never overwritten by the put-back",
        (took, held), (None, third))
    for _n in os.listdir(os.path.dirname(lock)):
        if ".stale-" in _n:
            os.remove(os.path.join(os.path.dirname(lock), _n))
    with open(lock, "w") as fh:
        fh.write(str(holder2.pid + 1 if holder2.pid + 1 != os.getpid() else holder2.pid + 2))
    UA._release_lock(lock)
    chk("another process's lock is never released by us", os.path.exists(lock), True)
    os.remove(lock)
    mine = UA._take_lock(inst)
    UA._release_lock(mine)
    chk("our own lock is released", (mine == lock, os.path.exists(lock)), (True, False))

    # A journal that cannot be read: set aside, said once, nothing moved.
    inst = fresh_install("bad-journal")
    os.makedirs(os.path.join(inst, "updates"), exist_ok=True)
    with open(journal(inst), "w") as fh:
        json.dump({"phase": "swapping", "parts": [["app"]], "parked": 1}, fh)
    new_start()
    text, moved = UA.recover(inst)
    chk("a malformed journal is set aside, not acted on",
        (moved, os.path.exists(journal(inst)), marker(inst),
         any(n.startswith(UA.JOURNAL + ".bad-") for n in os.listdir(os.path.join(inst, "updates")))),
        ([], False, "app", True))
    chk("...and the next start says so", "cannot be read" in (text or ""), True)

    src_main = open(os.path.join(REPO, "app", "__main__.py")).read()
    chk("app/__main__.py handles --check-install", "--check-install" in src_main, True)

    # --check-install must build the main window (an update whose window cannot
    # be built would otherwise be kept, and then Help > Undo is unreachable),
    # on a throwaway study: never the person's own.
    try:
        import PySide6                                      # noqa: F401
    except ImportError:
        pass
    else:
        import subprocess
        home = os.path.join(TMP, "home")
        os.makedirs(home)
        cwd = os.path.join(TMP, "cwd")
        os.makedirs(cwd)
        env = dict(os.environ, LS_HOME=home, QT_QPA_PLATFORM="offscreen",
                   PYTHONPATH=REPO, QTWEBENGINE_CHROMIUM_FLAGS="--no-sandbox")
        env.pop("LS_CONFIG", None)
        r = subprocess.run([sys.executable, "-m", "app", "--check-install"], cwd=cwd, env=env,
                           capture_output=True, text=True, timeout=180)
        chk("--check-install exits 0", r.returncode, 0)
        chk("--check-install built the window", "window built" in r.stdout, True)
        chk("--check-install left LS_HOME alone", os.listdir(home), [])
        chk("--check-install wrote nothing in the working folder", os.listdir(cwd), [])

    # ------------------------------------------------------------ the window side
    try:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication, QMainWindow
    except ImportError:
        print("(PySide6 not installed here: skipping the window-side checks)")
    else:
        import update_ui as UI
        qapp = QApplication.instance() or QApplication([])
        said = []

        def make(root):
            win = QMainWindow()
            u = UI.Updater(win, root)
            u._say = lambda title, text: said.append(text)
            menu = u.build_menu(win.menuBar())
            return win, u, menu

        win, u, menu = make(None)
        labels = [a.text() for a in menu.actions() if a.text()]
        chk("Help menu entries", labels, ["Check for updates…", "Undo last update", "About…"])
        chk("from source: undo disabled", u.undo_action.isEnabled(), False)
        u.check_now()
        chk("from source: check says git", "git pull" in (said[-1] if said else ""), True)
        chk("from source: banner hidden", u.banner.isHidden(), True)

        inst = fresh_install("ui")
        win, u, menu = make(inst)
        u.show_decision(UP.Decision("code", version="1.3", notes="n"))
        chk("code update: banner shown", u.banner.isHidden(), False)
        chk("code update: banner text", "Version 1.3 is ready to install" in u.banner_text.text(), True)
        u.show_decision(UP.Decision("current", version="1.2"))
        chk("up to date on start: banner hidden", u.banner.isHidden(), True)
        u.show_decision(UP.Decision("current", version="1.2"), quiet=False)
        chk("up to date from the menu: says so", said[-1], "You have the newest version (1.2).")
        os.makedirs(os.path.join(inst, "updates"), exist_ok=True)
        with open(os.path.join(inst, "updates", "last-result.txt"), "w") as fh:
            fh.write("Updated to 1.3.")
        u.report_last_result()
        chk("result of the last update shown once", said[-1], "Updated to 1.3.")

        # Downloaded, but the person said no to closing this time: no hand-over.
        launched = []
        real_launch = UP.launch_apply
        UP.launch_apply = lambda *a, **k: launched.append(a)
        u._ready_to_close = lambda verb: False
        try:
            u._staged("somewhere")
        finally:
            UP.launch_apply = real_launch
        chk("no hand-over when closing is declined", launched, [])

        # The download window blocks the app while it runs.
        import threading
        from PySide6.QtCore import Qt
        gate = threading.Event()
        real_stage = UP.stage
        UP.stage = lambda root, d, p=None: gate.wait(5) and None
        try:
            u._stage(UP.Decision("code", version="1.3"))
            chk("download window is modal", u._progress.windowModality(), Qt.ApplicationModal)
        finally:
            gate.set()
            UP.stage = real_stage

        # The download window: the bar only moves forward through download,
        # unpack and check, the text says which step it is on, and once it is
        # done it says the app closes and reopens before handing over.
        import time as _time
        seen = []

        class Recording(UI._ProgressWindow):
            def setValue(self, v):
                super().setValue(v)
                seen.append(("value", self.value()))

            def setLabelText(self, t):
                super().setLabelText(t)
                seen.append(("text", t))

        def fake_stage(root, d, p=None):
            for done in (400_000, 800_000):
                p("code.zip", done, 800_000)
            for done in (1, 2, 3, 4):
                p(UP.UNPACK, done, 4)
            p(UP.CHECK, 0, 0)
            return "new-dir"

        launched = []
        real_dialog, real_stage, real_launch = UI._ProgressWindow, UP.stage, UP.launch_apply
        UI._ProgressWindow, UP.stage = Recording, fake_stage
        UP.launch_apply = lambda *a, **k: launched.append(a)
        real_exit = UI.QApplication.exit
        UI.QApplication.exit = staticmethod(lambda *a: launched.append("exit"))
        u._ready_to_close = lambda verb: True
        u.CLOSE_DELAY_MS = 50
        try:
            u._stage(UP.Decision("code", version="1.3", downloads=[{"name": "code.zip",
                                                                    "size": 800_000}]))
            t_end = _time.time() + 10
            while "exit" not in launched and _time.time() < t_end:
                qapp.processEvents()
                _time.sleep(0.01)
        finally:
            UI._ProgressWindow, UP.stage, UP.launch_apply = real_dialog, real_stage, real_launch
            UI.QApplication.exit = real_exit
        values = [v for k, v in seen if k == "value"]
        texts = [t for k, t in seen if k == "text"]
        chk("bar never goes back", values == sorted(values), True)
        closing = next(i for i, (k, t) in enumerate(seen)
                       if k == "text" and "opens again by itself" in t)
        working = [v for k, v in seen[:closing] if k == "value"]
        chk("bar stops short of full while working", max(working) < 1000, True)
        chk("bar full when closing", values[-1], 1000)
        chk("download line shows MB", "0.8 MB of 0.8 MB" in " ".join(texts), True)
        chk("unpacking shown", "Unpacking version 1.3… (4 of 4 files)" in texts, True)
        chk("checking shown", "Checking version 1.3…" in texts, True)
        chk("says the app reopens", "opens again by itself" in texts[-1], True)
        chk("hands over after the closing line", launched[-1], "exit")
        chk("mb text", (UI._mb(812_345), UI._mb(12_340_000), UI._mb(251_400_000)),
            ("0.8 MB", "12.3 MB", "251 MB"))

        # Closing the app while a check is still running must not abort it.
        import subprocess
        prog = (
            "import sys, time; sys.path.insert(0, %r)\n"
            "from PySide6.QtCore import QTimer\n"
            "from PySide6.QtWidgets import QApplication, QMainWindow\n"
            "import update_ui as UI\n"
            "app = QApplication([])\n"
            "w = QMainWindow(); u = UI.Updater(w, None)\n"
            "u._run(lambda p: time.sleep(3), lambda r: None, lambda e: None)\n"
            "QTimer.singleShot(100, app.quit)\n"
            "app.exec()\n"
            "del u, w\n"
            "print('exited cleanly')\n"
        ) % os.path.join(REPO, "app")
        r = subprocess.run([sys.executable, "-c", prog], capture_output=True, text=True,
                           timeout=60, env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
        chk("closing during a check does not abort", (r.returncode, "exited cleanly" in r.stdout),
            (0, True))
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print()
print("PASS" if not failures else f"FAIL: {len(failures)}: {failures}")
sys.exit(1 if failures else 0)
