"""00b's content check: on by default, cached by size and mtime, and still
catching a file whose bytes differ from its archive's CRC.

Run:  python tests/test_verify_crc_cache.py
"""

import importlib.util
import os
import sys
import tempfile
import zlib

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


def bump_mtime(path):
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))


with tempfile.TemporaryDirectory() as tmp:
    src = os.path.join(tmp, "src")
    os.makedirs(src)
    f = os.path.join(src, "a.czi")
    with open(f, "wb") as fh:
        fh.write(b"hello")
    good = zlib.crc32(b"hello") & 0xFFFFFFFF
    meta = {"zip": "z.zip", "size": 5, "crc": good}
    saved = V.SOURCE_DIR
    V.SOURCE_DIR = src
    try:
        cache = V.CrcCache(os.path.join(tmp, "qc", V.CRC_CACHE_NAME))
        row = V.check_one("a.czi", meta, True, cache)
        chk("matching bytes are ok", (row["status"], row["crc_ok"]), ("ok", 1))
        chk("entry cached on disk", V.CrcCache(cache.path).data["a.czi"]["crc"], good)

        # Reused while size and mtime are unchanged (the planted value proves
        # the file was not read again)...
        cache.data["a.czi"]["crc"] = 123
        chk("cache reused while file unchanged", cache.crc(f, "a.czi"), 123)
        # A remembered CRC that fails the archive is read again first: the
        # file is never called damaged from memory.
        row = V.check_one("a.czi", meta, True, cache)
        chk("wrong remembered CRC: read again, ok", (row["status"], row["crc_ok"]), ("ok", 1))
        chk("wrong remembered CRC: corrected", cache.data["a.czi"]["crc"], good)
        # An entry for a file of that name in another folder is not used.
        cache.data["a.czi"]["crc"] = 123
        cache.data["a.czi"]["dir"] = os.path.join(tmp, "elsewhere")
        chk("other folder: read again", cache.crc(f, "a.czi"), good)

        # ...and recomputed once the file is rewritten.
        with open(f, "wb") as fh:
            fh.write(b"jello")
        bump_mtime(f)
        row = V.check_one("a.czi", meta, True, V.CrcCache(cache.path))
        chk("rewritten file with wrong bytes -> crc_mismatch",
            (row["status"], row["crc_ok"]), ("crc_mismatch", 0))

        row = V.check_one("a.czi", meta, False)
        chk("--size-only: content not checked", (row["status"], row["crc_ok"]), ("ok", ""))

        row = V.check_one("a.czi", meta, True)
        chk("no cache: CRC still computed", row["status"], "crc_mismatch")

        with open(cache.path, "w", encoding="utf-8") as fh:
            fh.write("not json")
        chk("corrupt cache reads as empty", V.CrcCache(cache.path).data, {})
    finally:
        V.SOURCE_DIR = saved

print()
print("FAILURES" if fails else "ALL PASS")
sys.exit(1 if fails else 0)
