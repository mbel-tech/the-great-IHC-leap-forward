"""00b unpacking: slides that exist only inside a zip are extracted into
source_dir, byte for byte, from STORED and compressed zips alike and from a
folder inside the zip; nothing half-written, nothing overwritten, nothing at
all when there is no room.

Run:  python tests/test_verify_unpack.py
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import zipfile
from collections import namedtuple

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from _fixture import use_temp_study  # noqa: E402

STUDY = use_temp_study()

_spec = importlib.util.spec_from_file_location(
    "v", os.path.join(SCRIPTS, "00b_verify_extraction.py"))
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)

fails = 0


def chk(label, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(("ok   " if ok else "FAIL ") + label.ljust(58)
          + ("" if ok else f" {got!r}   want {want!r}"))


A = b"ZISRAWFILE" + os.urandom(3000)        # compressed, in a folder
B = b"ZISRAWFILE" + bytes(5000)             # stored, at the top
C = b"ZISRAWFILE" + os.urandom(700)         # already unzipped, wrong bytes


def build(src):
    with zipfile.ZipFile(os.path.join(src, "deflated.zip"), "w",
                         zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("Slides folder/A_1a.czi", A)
        zf.writestr("Slides folder/notes.txt", b"not a slide")
    with zipfile.ZipFile(os.path.join(src, "stored.zip"), "w",
                         zipfile.ZIP_STORED) as zf:
        zf.writestr("B_1a.czi", B)
        zf.writestr("C_1a.czi", C)
    with zipfile.ZipFile(os.path.join(src, "zz_more.zip"), "w") as zf:
        zf.writestr("B_1a.czi", B[:-1] + b"Z")  # same name and size, other bytes
        zf.writestr("a_1A.CZI", b"ZISRAWFILE case twin")  # A_1a.czi but for case
        zf.writestr("E_1a.czi", b"ZISRAWFILE e")
    with open(os.path.join(src, "C_1a.czi"), "wb") as fh:
        fh.write(C[:-1] + b"X")             # same size, one byte off
    with open(os.path.join(src, "D_1a.czi"), "wb") as fh:
        fh.write(b"ZISRAWFILE loose only")  # loose, in no zip


def read(path):
    with open(path, "rb") as fh:
        return fh.read()


saved_src, saved_qc, saved_argv = V.SOURCE_DIR, V.QC_DIR, sys.argv
with tempfile.TemporaryDirectory() as tmp:
    src = os.path.join(tmp, "src")
    os.makedirs(src)
    build(src)
    V.SOURCE_DIR = src
    V.QC_DIR = os.path.join(tmp, "qc")
    try:
        problems = []
        inv = V.zip_inventory(problems)
        chk("inventory: the CZIs of the zips, not the .txt",
            sorted(inv), ["A_1a.czi", "B_1a.czi", "C_1a.czi", "E_1a.czi"])
        chk("inventory: same name, same size, other CRC is a problem",
            any("B_1a.czi differs" in p for p in problems), True)
        chk("inventory: names differing only in case are a problem",
            any("differ only in case" in p for p in problems), True)
        chk("inventory: the first of each kept",
            (inv["B_1a.czi"]["zip"], inv["A_1a.czi"]["zip"]), ("stored.zip", "deflated.zip"))
        # E only matters for the end-to-end run below.
        del inv["E_1a.czi"]
        chk("inventory: member path inside its folder kept",
            inv["A_1a.czi"]["member"], "Slides folder/A_1a.czi")
        chk("still zipped: A and B only", sorted(V.still_zipped(inv)),
            ["A_1a.czi", "B_1a.czi"])
        hint = V.zipped_hint(inv)
        chk("with --no-unpack: the hint names the count and the option",
            bool(hint and hint.startswith("2 slide(s)") and "--no-unpack" in hint), True)

        # A stale half-written unpack from a stopped run is removed.
        with open(os.path.join(src, "A_1a.czi" + V.UNPACK_SUFFIX), "wb") as fh:
            fh.write(b"half")
        cache = V.CrcCache(os.path.join(V.QC_DIR, V.CRC_CACHE_NAME))
        problems = []
        chk("unpack: two slides extracted", V.unpack(inv, problems), 2)
        chk("unpack: no problems", problems, [])
        chk("compressed member in a folder: identical bytes",
            read(os.path.join(src, "A_1a.czi")) == A, True)
        chk("stored member: identical bytes", read(os.path.join(src, "B_1a.czi")) == B, True)
        chk("no temporary file left",
            [f for f in os.listdir(src) if f.endswith(V.UNPACK_SUFFIX)], [])
        chk("a loose file already there is not overwritten",
            read(os.path.join(src, "C_1a.czi")) == C[:-1] + b"X", True)
        chk("the folder inside the zip is not recreated",
            os.path.exists(os.path.join(src, "Slides folder")), False)
        chk("nothing remembered: the check reads the written files back",
            sorted(cache.data), [])

        rows = {r["file"]: r["status"] for r in V.check(inv, True, cache)}
        chk("check after unpack: A, B ok; C still a CRC mismatch",
            rows, {"A_1a.czi": "ok", "B_1a.czi": "ok", "C_1a.czi": "crc_mismatch"})

        problems = []
        chk("rerun: nothing to unpack", V.unpack(inv, problems), 0)
        chk("rerun: no hint once all are unzipped", V.zipped_hint(inv), None)

        # A member whose bytes do not match its archive leaves nothing behind.
        os.remove(os.path.join(src, "A_1a.czi"))
        bad = dict(inv)
        bad["A_1a.czi"] = dict(inv["A_1a.czi"], crc=inv["A_1a.czi"]["crc"] ^ 1)
        problems = []
        chk("damaged member: not unpacked", V.unpack(bad, problems), 0)
        chk("damaged member: reported as a problem",
            len(problems) == 1 and "A_1a.czi" in problems[0], True)
        chk("damaged member: no file and no temporary left",
            [f for f in os.listdir(src) if f.startswith("A_1a")], [])

        # What zipfile raises on an unsupported or damaged member (Deflate64,
        # a broken deflate stream) is that slide's problem; the others go on.
        os.remove(os.path.join(src, "B_1a.czi"))
        real_one = V.unpack_one

        def flaky(name, meta):
            if name == "A_1a.czi":
                raise NotImplementedError("That compression method is not supported")
            return real_one(name, meta)
        V.unpack_one = flaky
        try:
            problems = []
            chk("unsupported member: the others still unpack", V.unpack(inv, problems), 1)
            chk("unsupported member: reported",
                len(problems) == 1 and "not supported" in problems[0], True)
        finally:
            V.unpack_one = real_one

        # Not enough room: nothing at all is written.
        Usage = namedtuple("Usage", "total used free")
        real = shutil.disk_usage
        V.shutil.disk_usage = lambda p: Usage(10 ** 12, 10 ** 12, 10)
        try:
            problems = []
            chk("no room: nothing unpacked", V.unpack(inv, problems), 0)
            chk("no room: the problem says nothing was written",
                len(problems) == 1 and "Nothing was written" in problems[0], True)
            chk("no room: the slide is still absent",
                os.path.exists(os.path.join(src, "A_1a.czi")), False)
        finally:
            V.shutil.disk_usage = real

        # The whole stage: by default it extracts, then fails on C's mismatch and
        # on the two archive problems above.
        for z in ("zz_more.zip",):
            os.remove(os.path.join(src, z))
        sys.argv = ["00b", "--no-unpack"]
        code = V.main()
        chk("main --no-unpack: A left zipped", os.path.exists(os.path.join(src, "A_1a.czi")), False)
        sys.argv = ["00b"]
        code = V.main()
        chk("main, by default: A extracted again", read(os.path.join(src, "A_1a.czi")) == A, True)
        chk("main: exits 1 for the mismatched loose C", code, 1)
        os.remove(os.path.join(src, "C_1a.czi"))
        chk("main: a clean folder exits 0", V.main(), 0)
        chk("main: C extracted from its zip",
            read(os.path.join(src, "C_1a.czi")) == C, True)

        # --watch never writes: an extraction is running elsewhere.
        os.remove(os.path.join(src, "B_1a.czi"))
        sys.argv = ["00b", "--watch"]
        V.WATCH_INTERVAL_S = 0
        real_sleep = V.time.sleep
        V.time.sleep = lambda s: (_ for _ in ()).throw(KeyboardInterrupt)
        try:
            V.main()
        except KeyboardInterrupt:
            pass
        finally:
            V.time.sleep = real_sleep
        chk("--watch: never unpacks, B not written",
            os.path.exists(os.path.join(src, "B_1a.czi")), False)
    finally:
        V.SOURCE_DIR, V.QC_DIR, sys.argv = saved_src, saved_qc, saved_argv

print()
print("FAILURES" if fails else "ALL PASS")
sys.exit(1 if fails else 0)
