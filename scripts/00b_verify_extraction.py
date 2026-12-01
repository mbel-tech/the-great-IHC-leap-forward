"""Stage 0b - verify the extracted CZIs against the zip central directories.

The transfer zips are STORED, so every member's uncompressed size and CRC are
already recorded in the central directory and can be checked without reading a
single byte of the archives.

Content (CRC) checking is the default. A size check alone passed a CZI whose
bytes were damaged in extraction, and a pixel stage then crashed reading it.
Reading every extracted file end to end is slow (~420 GB), so each file's CRC
is remembered in qc/extraction_crc_cache.json against its size and
modification time: a file is read once, and again only when it changes.
--size-only skips the content check; --crc is still accepted (the default).

A study of loose CZIs (no zips in source_dir) has nothing to check against:
the run says so plainly. 00d --deep checks such files by decoding every tile.

source_dir may hold loose CZIs, zips of CZIs (members may sit in a folder
inside the zip, STORED or compressed), or both. Every pixel stage reads loose
files only, so each slide that is only inside a zip is extracted into
source_dir under its own name: written under a temporary name, its CRC
checked as it is read, then renamed into place, and only after checking there
is room for all of them. A loose file already there is never overwritten,
whatever it holds - it is reported instead. --no-unpack leaves the zips as
they are and only says how many slides are still zipped and how much room
there is; --watch never unpacks (an extraction is running elsewhere).
--unpack is still accepted and changes nothing.

Run:  python 00b_verify_extraction.py              # unpack zipped slides, size + cached CRC
      python 00b_verify_extraction.py --no-unpack  # leave zipped slides zipped
      python 00b_verify_extraction.py --size-only  # quick, size alone
      python 00b_verify_extraction.py --watch      # poll until extraction ends
"""

import csv
import glob
import importlib.util
import json
import os
import shutil
import sys
import time
import zipfile
import zlib
from collections import defaultdict

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
# ls_config resolves LS_CONFIG, applies the defaults and validates once for
# the whole process. Imported, not re-implemented: this block used to be four
# lines copy-pasted into every stage.
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402

SOURCE_DIR = CONFIG["source_dir"]
OUT_ROOT = CONFIG["out_root"]
QC_DIR = os.path.join(OUT_ROOT, "qc")

_lsio = importlib.util.spec_from_file_location(
    "_lsio", os.path.join(os.path.dirname(os.path.abspath(__file__)), "ls_io.py"))
IO = importlib.util.module_from_spec(_lsio)
_lsio.loader.exec_module(IO)
# source_files matching, shared with 00_manifest so the two cannot drift.
_lssrc = importlib.util.spec_from_file_location(
    "_lssrc", os.path.join(os.path.dirname(os.path.abspath(__file__)), "ls_sources.py"))
SRC = importlib.util.module_from_spec(_lssrc)
_lssrc.loader.exec_module(SRC)

# The one shared ls_drive (None when it cannot be loaded, and then this stage
# behaves as it did before it existed): a read that fails because the USB
# drive went away waits for it and is done again.
DR = IO.drive_module()


def per_file(fn, *, label):
    """Run one self-contained archive or file check, redoing it after a
    dropped drive - also when the drive went during it without the check
    failing (ls_drive's per_slide_settled)."""
    return DR.per_slide_settled(fn, label=label) if DR is not None else fn()


def present(path, label):
    """os.path.exists for a file on the drive (ls_drive's present): one that is
    absent because the drive has dropped is waited for, not called missing."""
    return DR.present(path, label) if DR is not None else os.path.exists(path)


# check()'s columns, pinned: an inventory with nothing in it must still
# leave a file with a header rather than crash on rows[0].
STATUS_KEYS = ["file", "zip", "expected_bytes", "actual_bytes", "status", "crc_ok"]

WATCH_INTERVAL_S = 60
CRC_CHUNK = 1 << 24


def zip_inventory(problems=None):
    """member filename -> {size, crc, zip} for every CZI in every transfer zip.

    `problems`, a list, receives one line per archive that could not be read
    and per member that two archives disagree on. Both used to be printed and
    passed over, so a corrupt transfer zip - whose CZIs are then never checked
    at all - ended in a run that exited 0.

    A `source_files` list narrows this exactly as it narrows 00_manifest's
    discovery: a named zip takes every CZI in it, a named CZI takes that member
    of whichever zip holds it, and anything else in the folder is not this
    study's. Without that, a subset study - the case source_files exists for,
    where the rest of the folder is often never extracted - failed here on
    slides it never asked for. An unreadable archive nobody named is likewise
    not a problem of this run - unless a named CZI is then found nowhere
    (its only zip may be that archive), which is one, named with the archive.
    The matching is ls_sources', the one 00 uses.
    """
    problems = problems if problems is not None else []
    only = SRC.named(CONFIG.get("source_files"))
    inventory = {}
    folded = {}         # casefolded name -> the name first seen
    # A named CZI extracted loose is found; 00b only checks zip members, and a
    # loose file with no archive has nothing to be checked against.
    # The folder listed as one unit: a drive that has dropped lists as empty,
    # not as an error, and "no archives" would read as nothing to check.
    loose, zips = per_file(
        lambda: (sorted(glob.glob(os.path.join(SOURCE_DIR, "*.czi"))),
                 sorted(glob.glob(os.path.join(SOURCE_DIR, "*.zip")))),
        label=f"{SOURCE_DIR} (listing)")
    found = {os.path.basename(p) for p in loose}
    unreadable = []
    for zpath in zips:
        zname = os.path.basename(zpath)
        whole = SRC.takes_zip(zname, only)

        # One archive's central directory is the unit a dropped drive redoes:
        # opened afresh and read whole, the archive closed again either way.
        def unit(zpath=zpath):
            with zipfile.ZipFile(zpath) as zf:
                return zf.infolist()

        try:
            infos = per_file(unit, label=zname)
        except (zipfile.BadZipFile, OSError) as exc:
            if whole:
                print(f"  !! unreadable archive: {zname}")
                problems.append(f"unreadable archive {zname}: {exc}")
            else:
                unreadable.append(zname)
            continue
        if whole:
            found.add(zname)
        for info in infos:
            name = os.path.basename(info.filename)
            if not SRC.takes_member(info.filename, whole, only):
                continue
            found.add(name)
            if name in inventory and (inventory[name]["size"] != info.file_size
                                      or inventory[name]["crc"] != info.CRC):
                print(f"  !! {name} differs between archives - keeping first")
                problems.append(f"{name} differs between {inventory[name]['zip']} "
                                f"and {os.path.basename(zpath)}")
                continue
            twin = folded.setdefault(name.casefold(), name)
            if twin != name:
                # One file on Windows: unpacked, one would be written and the
                # other reported damaged for ever.
                problems.append(f"{name} ({os.path.basename(zpath)}) and {twin} "
                                f"differ only in case: rename one")
                continue
            inventory.setdefault(
                name,
                {
                    "size": info.file_size,
                    "crc": info.CRC,
                    "zip": os.path.basename(zpath),
                    "member": info.filename,
                    "compress_type": info.compress_type,
                },
            )
    # Only with a source_files list, as in 00: a named file found nowhere -
    # used to be skipped silently, so a CZI whose only zip would not open was
    # never checked and the run said the extraction was verified.
    if only:
        for name, why in SRC.unfound(only, found, unreadable, SOURCE_DIR):
            print(f"  !! {name}: {why}")
            problems.append(f"{name}: {why}")
    return inventory


def file_crc(path):
    crc = 0
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(CRC_CHUNK)
            if not chunk:
                break
            crc = zlib.crc32(chunk, crc)
    return crc & 0xFFFFFFFF


CRC_CACHE_NAME = "extraction_crc_cache.json"

# A slide being unpacked is written under this suffix, which the *.czi globs
# every stage lists source_dir with do not match, and renamed only once whole.
UNPACK_SUFFIX = ".unpacking"
# Room left on the drive after unpacking, so the drive is never filled to 0.
UNPACK_HEADROOM = 2 * 1024 ** 3
# What reading a damaged or unsupported zip member raises. Not Exception: a
# stop (ls_drive.Stopped) must pass through.
UNPACK_ERRORS = (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError,
                 RuntimeError, OSError, KeyError)


class CrcCache:
    """name -> {size, mtime_ns, crc}: each file's own CRC as last computed.

    The file's CRC is kept, not the verdict, so a file is compared afresh with
    whatever archive lists it. An entry counts only while the file's size and
    modification time are unchanged, in the same folder; a file rewritten
    (re-extracted) is read again. A remembered CRC that fails its archive is
    read again too before the file is called damaged (`fresh`): extracting
    or copying anew often keeps the size and date. Saved after every file
    read, so a stopped run keeps what it did.
    """

    def __init__(self, path):
        self.path = path
        try:
            with open(path, encoding="utf-8") as fh:
                self.data = json.load(fh)
            if not isinstance(self.data, dict):
                self.data = {}
        except (OSError, ValueError):
            self.data = {}

    def crc(self, path, name, fresh=False):
        st = os.stat(path)
        folder = os.path.dirname(os.path.abspath(path))
        e = self.data.get(name)
        # Entries from before "dir" was kept count for any folder.
        if (not fresh and isinstance(e, dict) and e.get("size") == st.st_size
                and e.get("mtime_ns") == st.st_mtime_ns and "crc" in e
                and e.get("dir", folder) == folder):
            return e["crc"]
        value = file_crc(path)
        self.data[name] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns,
                           "crc": value, "dir": folder}
        self.save()
        return value

    def save(self):
        if not self.path:
            return
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with IO.atomic_save(self.path) as tmp:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, sort_keys=True)


def still_zipped(inventory):
    """{name: meta} for every slide in the archives with no loose file yet."""
    return {n: m for n, m in inventory.items()
            if not os.path.exists(os.path.join(SOURCE_DIR, n))}


def unpack_one(name, meta):
    """Extract one zipped slide to SOURCE_DIR/<name>. Returns its CRC.

    Written to <name>.unpacking and renamed only when every byte is in and the
    CRC matches the archive's, so a stopped or failed unpack never leaves a
    file a stage would read. A loose file already there is left alone (None),
    so a redo after a drop that came after the rename does nothing - and the
    content check that follows reads the file written, from disk.
    """
    path = os.path.join(SOURCE_DIR, name)
    if os.path.exists(path):
        return None
    tmp = path + UNPACK_SUFFIX
    crc = size = 0
    try:
        with zipfile.ZipFile(os.path.join(SOURCE_DIR, meta["zip"])) as zf, \
                zf.open(meta["member"]) as src, open(tmp, "wb") as dst:
            while True:
                chunk = src.read(CRC_CHUNK)
                if not chunk:
                    break
                crc = zlib.crc32(chunk, crc)
                size += len(chunk)
                dst.write(chunk)
            dst.flush()
            os.fsync(dst.fileno())
        crc &= 0xFFFFFFFF
        # zipfile already raises on a CRC mismatch at the end of the member;
        # checked again here against the inventory, which is what 00b reports.
        if size != meta["size"] or crc != meta["crc"]:
            raise OSError(f"unpacked {size} bytes with CRC {crc:08x}, the archive "
                          f"lists {meta['size']} bytes with CRC {meta['crc']:08x}")
        def swap():
            if os.path.exists(path):
                raise FileExistsError(f"{path} appeared while unpacking; left as it is")
            os.replace(tmp, path)
        # Retried: an antivirus scan of the fresh file can hold it a moment.
        IO.retry(swap, path, 5, what="rename into")
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return crc


def unpack(inventory, problems):
    """Extract every zipped slide that has no loose file yet. Returns the count.

    Nothing is written unless there is room for all of them plus
    UNPACK_HEADROOM on the drive. A member that fails (damaged in the archive,
    drive full) is a problem of this run, and the others still unpack.
    """
    for stale in glob.glob(os.path.join(SOURCE_DIR, "*" + UNPACK_SUFFIX)):
        try:
            os.remove(stale)
            print(f"  removed an unfinished unpack: {os.path.basename(stale)}")
        except OSError as exc:
            problems.append(f"cannot remove unfinished unpack {stale}: {exc}")
    todo = still_zipped(inventory)
    if not todo:
        print("  every zipped slide is already unpacked")
        return 0
    need = sum(m["size"] for m in todo.values())
    try:
        free = shutil.disk_usage(SOURCE_DIR).free
    except OSError as exc:
        problems.append(f"not unpacked: cannot read the free space of {SOURCE_DIR} "
                        f"({exc}). Nothing was written.")
        return 0
    if need + UNPACK_HEADROOM > free:
        problems.append(
            f"not unpacked: {len(todo)} slide(s) need {need / 1e9:.1f} GB plus "
            f"{UNPACK_HEADROOM / 1e9:.0f} GB headroom, and {SOURCE_DIR} has "
            f"{free / 1e9:.1f} GB free. Nothing was written.")
        return 0
    print(f"  unpacking {len(todo)} slide(s), {need / 1e9:.1f} GB, "
          f"into {SOURCE_DIR} ({free / 1e9:.1f} GB free)")
    done = 0
    for i, (name, meta) in enumerate(sorted(todo.items()), 1):
        t0 = time.time()
        try:
            got = per_file(lambda name=name, meta=meta: unpack_one(name, meta),
                           label=name)
        except UNPACK_ERRORS as exc:
            print(f"  !! {name}: not unpacked: {exc}")
            problems.append(f"{name} from {meta['zip']} not unpacked: {exc}")
            continue
        if got is None:
            continue        # a loose file appeared meanwhile: checked as it is
        done += 1
        print(f"  [{i}/{len(todo)}] {name}  {meta['size'] / 1e9:.1f} GB  "
              f"{time.time() - t0:.0f}s", flush=True)
    return done


def zipped_hint(inventory):
    """One line saying how many slides are still zipped and how to unpack them."""
    todo = still_zipped(inventory)
    if not todo:
        return None
    need = sum(m["size"] for m in todo.values())
    try:
        free = f"{shutil.disk_usage(SOURCE_DIR).free / 1e9:.1f} GB free"
    except OSError:
        free = "free space unknown"
    return (f"{len(todo)} slide(s), {need / 1e9:.1f} GB, are still inside zips "
            f"({free} in {SOURCE_DIR}). Every later step reads unpacked CZIs: "
            f"run this step without --no-unpack (in the app: untick 'Leave "
            f"zipped slides zipped') to extract them.")


def check_one(name, meta, do_crc=False, cache=None):
    """One extracted CZI's status row: missing, size, and with `do_crc` its
    bytes (through `cache`, a CrcCache, when given). A file absent because
    the drive has dropped is waited for."""
    path = os.path.join(SOURCE_DIR, name)
    row = {
        "file": name,
        "zip": meta["zip"],
        "expected_bytes": meta["size"],
        "actual_bytes": "",
        "status": "",
        "crc_ok": "",
    }
    if not present(path, name):
        row["status"] = "missing"
    else:
        actual = os.path.getsize(path)
        row["actual_bytes"] = actual
        if actual != meta["size"]:
            # A file still being written is short, not corrupt.
            row["status"] = "in_progress" if actual < meta["size"] else "size_mismatch"
        else:
            row["status"] = "ok"
            if do_crc:
                got = cache.crc(path, name) if cache is not None else file_crc(path)
                if got != meta["crc"] and cache is not None:
                    got = cache.crc(path, name, fresh=True)    # never failed from memory
                row["crc_ok"] = int(got == meta["crc"])
                if not row["crc_ok"]:
                    row["status"] = "crc_mismatch"
    return row


def check(inventory, do_crc=False, cache=None):
    # One file is the unit a dropped drive redoes: looked for, sized and
    # (CRC) read again from its first byte, its row added once.
    return [per_file(lambda name=name, meta=meta: check_one(name, meta, do_crc, cache),
                     label=name)
            for name, meta in sorted(inventory.items())]


def summarise(rows, inventory):
    counts = defaultdict(int)
    for r in rows:
        counts[r["status"]] += 1

    total_bytes = sum(m["size"] for m in inventory.values())
    done_bytes = sum(r["actual_bytes"] or 0 for r in rows if r["status"] == "ok")
    return counts, total_bytes, done_bytes


def report(rows, inventory, do_crc):
    counts, total_bytes, done_bytes = summarise(rows, inventory)
    print()
    print("=" * 72)
    print(f"CZIs listed in the archives : {len(rows)}")
    for status in ("ok", "in_progress", "missing", "size_mismatch", "crc_mismatch"):
        if counts.get(status):
            print(f"  {status:<14}: {counts[status]}")
    print(
        f"extracted so far            : {done_bytes / 1e9:.1f} GB of {total_bytes / 1e9:.1f} GB "
        f"({100.0 * done_bytes / max(total_bytes, 1):.1f}%)"
    )

    bad = [r for r in rows if r["status"] in ("size_mismatch", "crc_mismatch")]
    if bad:
        print(f"\n  CORRUPT - re-extract these {len(bad)}:")
        for r in bad[:20]:
            print(f"    {r['file']}  from {r['zip']}  ({r['actual_bytes']} vs {r['expected_bytes']})")

    pending = [r for r in rows if r["status"] in ("missing", "in_progress")]
    if pending:
        remaining = sum(
            inventory[r["file"]]["size"] - (r["actual_bytes"] or 0) for r in pending
        )
        print(f"\n  still to extract: {len(pending)} files, {remaining / 1e9:.1f} GB")
        by_zip = defaultdict(int)
        for r in pending:
            by_zip[r["zip"]] += 1
        for z, n in sorted(by_zip.items(), key=lambda kv: -kv[1]):
            print(f"    {n:>3} from {z}")
    elif not bad and rows:
        print("\n  extraction complete and every "
              + ("file's content matches its archive." if do_crc else
                 "size matches.  (content not checked: run without --size-only)"))
    print("=" * 72)
    return counts


def verdict(counts, problems):
    """Why this run must exit non-zero, or None when every CZI checked out.

    A verification that finds a corrupt, missing or half-written file, or an
    archive it could not read, has not verified the extraction - and it used
    to say so in its table and then exit 0, so the app showed the step done.
    """
    bad = {s: counts.get(s, 0) for s in
           ("size_mismatch", "crc_mismatch", "missing", "in_progress")}
    parts = [f"{n} {s.replace('_', ' ')}" for s, n in bad.items() if n]
    if problems:
        parts.append(f"{len(problems)} archive problem(s)")
    if not parts:
        return None
    return ("extraction not verified: " + ", ".join(parts)
            + " - see qc/extraction_status.csv")


def main():
    do_crc = "--size-only" not in sys.argv
    watch = "--watch" in sys.argv
    # On by default: every later step reads unpacked CZIs. --unpack, the
    # old opt-in, is still accepted and changes nothing.
    leave_zipped = "--no-unpack" in sys.argv
    do_unpack = not leave_zipped
    if do_unpack and watch:
        # --watch is for an extraction running elsewhere; writing the same
        # files from here would race it.
        if "--unpack" in sys.argv:
            print("  !! --unpack is ignored with --watch: an extraction is running elsewhere")
        do_unpack = False
    cache = CrcCache(os.path.join(QC_DIR, CRC_CACHE_NAME)) if do_crc else None

    print(f"Reading zip central directories in {SOURCE_DIR} ...")
    problems = []
    inventory = zip_inventory(problems)
    stored = sum(1 for m in inventory.values() if m["compress_type"] == 0)
    print(f"  {len(inventory)} CZI members ({stored} STORED)")
    if not inventory:
        # Not a failure: a study of loose CZIs has nothing to check against.
        # But "0 checked" must not read as "verified": say it, and where the
        # files can be checked instead.
        print("  !! no zip archives in source_dir: 0 files were checked against an "
              "archive. Loose CZIs are not verified here - run 00d with --deep to "
              "decode every tile of every file.")
    elif do_crc:
        cached = sum(1 for n in inventory if n in cache.data)
        print(f"  content check on: each file is read once and remembered "
              f"({cached} already in {CRC_CACHE_NAME})")
    if inventory and do_unpack:
        unpack(inventory, problems)

    while True:
        rows = check(inventory, do_crc, cache)
        counts = report(rows, inventory, do_crc)

        os.makedirs(QC_DIR, exist_ok=True)
        out = os.path.join(QC_DIR, "extraction_status.csv")
        IO.atomic_write_csv(out, rows, STATUS_KEYS)
        print(f"  wrote {out}")

        if not watch or not (counts.get("missing") or counts.get("in_progress")):
            break
        print(f"  waiting {WATCH_INTERVAL_S}s ...\n")
        time.sleep(WATCH_INTERVAL_S)

    for line in problems:
        print(f"  !! {line}")
    hint = zipped_hint(inventory) if not watch else None
    if hint:
        print(f"  {hint}")
    # No archives is not a failure: a study of loose CZIs has nothing to check
    # against, and the empty table says exactly that.
    reason = verdict(counts, problems)
    if reason:
        print(reason)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
