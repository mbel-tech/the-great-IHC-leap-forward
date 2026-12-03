"""Run a stage's per-section work in several worker processes, and resume it.

Used by 04o, 01g and 04g behind `--workers N`. N = 1 runs in one child
process where a separate interpreter exists (`isolate_single`), so a native
crash in a compiled reader costs one item, not the stage; in this process
otherwise, exactly as before.

Why processes launched by hand rather than `multiprocessing`: the app runs
every stage in-process, loaded by file path on a worker thread (app/runner.py).
A pool's worker function would not be importable in a spawned child, and on
Windows a spawned child re-executes the parent's `__main__` - the app, or a
harness running the whole stage chain. Here each worker is the stage script
itself, run as a plain command line with `--shard-file`, so it builds its own
state exactly as a one-process run does.

Stopping and resuming
---------------------
* Every finished item is written to a journal: one small JSON file per item,
  written to a temp name and swapped in with os.replace, so a kill at any point
  leaves either the whole entry or none. Leftover `*.tmp` files are ignored.
* Nothing in an entry names the code version, so a run stopped under one
  version resumes under the next. Entries carry the size and mtime of the
  inputs the item was computed from (`fingerprint`); one whose inputs changed
  since is redone.
* A `STOP` file in the stage's output folder, the app's Stop (the file named
  by env LS_STOP_FILE) or Ctrl+C on the command line asks every worker to finish the item it is on and exit. The parent removes
  the STOP file once all have exited, keeps the journal, prints how to resume
  and fails the stage.
* Workers stop when their stdin closes. The parent closes it to ask, and the
  operating system closes it when the parent dies - so closing the app or
  killing the parent never leaves workers writing on their own.
"""

import json
import os
import queue
import signal
import subprocess
import sys
import threading


import ls_progress as PG

STOP_NAME = "STOP"
SHARD_FLAG = "--shard-file"
#: Env var a restarted worker finds the items that took a worker down in, as
#: a comma list (crashed_items). A stage can build those a slower, safer way.
CRASHED_ENV = "LS_CRASHED_ITEMS"
DONE_MARK = "@@done "
PEAK_MARK = "@@peak "
# Printed by a worker that stops early on request, just before it exits 3.
# Exit 3 alone is not enough: with PYTHONFAULTHANDLER set, a native abort()
# also exits 3 on Windows.
STOPPED_MARK = "@@stopped"
#: Free RAM left to everything else on the computer.
RAM_HEADROOM = 1.0e9


# ---------------------------------------------------------------------------
# How many workers
# ---------------------------------------------------------------------------

def available_ram():
    """Bytes of RAM free now (page file not counted), or None when unknown."""
    try:
        import psutil
        return int(psutil.virtual_memory().available)
    except Exception:  # noqa: BLE001 - psutil is optional
        pass
    if sys.platform == "win32":
        try:
            import ctypes

            class _Status(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            st = _Status()
            st.dwLength = ctypes.sizeof(_Status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return int(st.ullAvailPhys)
        except Exception:  # noqa: BLE001
            return None
    return None


def peak_rss():
    """This process's peak working set in bytes (Windows), or None."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class _Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t)]
        c = _Counters()
        c.cb = ctypes.sizeof(_Counters)
        k32, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
        k32.GetCurrentProcess.restype = wintypes.HANDLE     # a 64-bit pseudo-handle
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p,
                                               wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        if psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
            return int(c.PeakWorkingSetSize)
    except Exception:  # noqa: BLE001
        return None
    return None


def python_exe():
    """A real Python interpreter to start workers with, or None.

    None when this is a frozen build, whose executable is the app itself:
    starting it N times would open N app windows. `python.exe` is preferred to
    `pythonw.exe` beside it (the app is launched with pythonw).
    """
    if getattr(sys, "frozen", False):
        return None
    exe = sys.executable or ""
    folder, name = os.path.split(exe)
    if not name.lower().startswith("python"):
        return None
    for cand in ("python.exe", "python3", "python"):
        p = os.path.join(folder, cand)
        if os.path.isfile(p):
            return p
    return exe if os.path.isfile(exe) else None


def worker_count(requested, per_worker_bytes, n_items, threads_per_worker=1):
    """`requested` capped by the cores, the free RAM and the work there is.

    Prints why when it gives fewer than asked. 1 means run in this process.
    """
    requested = max(1, int(requested or 1))
    if requested == 1 or n_items < 2:
        return 1
    n = min(requested, n_items)
    cores = os.cpu_count() or 2
    n = min(n, max(1, cores // max(1, threads_per_worker)))
    ram = available_ram()
    if ram is not None:
        n = min(n, max(1, int((ram - RAM_HEADROOM) // per_worker_bytes)))
    if n > 1 and python_exe() is None:
        print("  --workers: no separate Python interpreter to start workers with "
              "(frozen build) - running in this process")
        n = 1
    if n < requested:
        free = f"{ram / 1e9:.1f} GB free RAM" if ram is not None else "RAM unknown"
        print(f"  --workers {requested}: using {n} ({cores} cores, {free}, "
              f"{n_items} item(s) to do)")
    return n


def strip_workers(argv):
    """`argv` without `--workers N` / `--workers=N`, for a worker's command line."""
    out, skip = [], False
    for a in argv:
        if skip:
            skip = False
            continue
        if a == "--workers":
            skip = True
            continue
        if a.startswith("--workers="):
            continue
        out.append(a)
    return out


# ---------------------------------------------------------------------------
# The journal
# ---------------------------------------------------------------------------

def _atomic_write_text(path, text):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def fingerprint(paths):
    """[size, mtime_ns] per path, or None for an absent one. JSON-ready."""
    out = []
    for p in paths:
        try:
            st = os.stat(p)
            out.append([st.st_size, st.st_mtime_ns])
        except OSError:
            out.append(None)
    return out


class Journal:
    """One JSON file per finished item under `folder`. See the module docstring."""

    COMMIT = "_commit.json"

    def __init__(self, folder):
        self.folder = folder

    def _path(self, uid):
        return os.path.join(self.folder, uid + ".json")

    def put(self, uid, entry):
        os.makedirs(self.folder, exist_ok=True)
        _atomic_write_text(self._path(uid), json.dumps(entry, sort_keys=True))

    def get(self, uid):
        try:
            with open(self._path(uid), encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    def exists(self):
        return os.path.isdir(self.folder)

    def entries(self):
        """{uid: entry} for every complete entry; temp files and junk skipped."""
        out = {}
        if not os.path.isdir(self.folder):
            return out
        for name in os.listdir(self.folder):
            if not name.endswith(".json") or name.startswith("_"):
                continue
            e = self.get(name[:-5])
            if e is not None:
                out[name[:-5]] = e
        return out

    def write_shard(self, k, uids):
        os.makedirs(self.folder, exist_ok=True)
        p = os.path.join(self.folder, f"_shard{k}.txt")
        _atomic_write_text(p, "\n".join(uids) + "\n")
        return p

    # A final write that is not idempotent (04o appends to its _render.csv)
    # records the file's size first. Seen again on the next run with the file
    # larger, the append landed and only the journal's removal was cut short.
    def commit_marker(self):
        try:
            with open(os.path.join(self.folder, self.COMMIT), encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    def set_commit_marker(self, data):
        os.makedirs(self.folder, exist_ok=True)
        _atomic_write_text(os.path.join(self.folder, self.COMMIT), json.dumps(data))

    def clear(self):
        """Remove the journal: entries first, the commit marker last."""
        if not os.path.isdir(self.folder):
            return
        names = sorted(os.listdir(self.folder), key=lambda n: n == self.COMMIT)
        for name in names:
            try:
                os.remove(os.path.join(self.folder, name))
            except OSError:
                pass
        try:
            os.rmdir(self.folder)
        except OSError:
            pass


def roundtrip(obj):
    """`obj` as it comes back from the journal, so a value computed in this
    run and one read back from a stopped run are written out identically."""
    return json.loads(json.dumps(obj, sort_keys=True))


# ---------------------------------------------------------------------------
# Stopping
# ---------------------------------------------------------------------------

def stop_file(out_dir):
    return os.path.join(out_dir, STOP_NAME)


def stop_requested(out_dir):
    """A STOP file in `out_dir`, or the app's own stop file (env LS_STOP_FILE,
    which the app's Stop button creates and removes itself - it is never
    consumed here)."""
    if os.path.exists(stop_file(out_dir)):
        return True
    app_stop = os.environ.get("LS_STOP_FILE")
    return bool(app_stop) and os.path.exists(app_stop)


def consume_stop(out_dir):
    try:
        os.remove(stop_file(out_dir))
    except OSError:
        pass


def stopped_message(stage, out_dir):
    return (f"!! {stage} STOPPED on request: what was finished is kept. Resume by "
            f"running it again: it carries on where it stopped.")


class StopWatch:
    """In-process stop requests: the STOP file, or Ctrl+C when this is the main
    thread. Ctrl+C sets a flag, so the item being worked on is finished."""

    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.flag = False
        self._old = None

    def __enter__(self):
        if threading.current_thread() is threading.main_thread():
            try:
                self._old = signal.signal(signal.SIGINT, self._on_sigint)
            except (ValueError, OSError):
                self._old = None
        return self

    def _on_sigint(self, *_):
        if self.flag:            # a second Ctrl+C: stop now
            raise KeyboardInterrupt
        print("\n  stopping after the current item (Ctrl+C again to stop at once)")
        self.flag = True

    def __exit__(self, *exc):
        if self._old is not None:
            signal.signal(signal.SIGINT, self._old)
        return False

    def requested(self):
        if not self.flag and stop_requested(self.out_dir):
            self.flag = True
        return self.flag


# ---------------------------------------------------------------------------
# The worker side
# ---------------------------------------------------------------------------

def crashed_items():
    """The items that already took a worker of this run down once (set).

    Set by run_shards on a restarted worker; empty in a first worker and in
    this process. A stage reads it to build such an item a safer way - 04o
    reads the CZI on one thread without the tile cache - so a crash that only
    the fast path provokes costs a retry, not the section.
    """
    return set(filter(None, os.environ.get(CRASHED_ENV, "").split(",")))


def shard_uids(path):
    with open(path, encoding="utf-8") as fh:
        return [ln.strip() for ln in fh if ln.strip()]


def worker_loop(uids, do_one):
    """Run `do_one(uid)` over `uids` until done or stdin closes. Returns the
    exit code: 0 all done, 3 stopped early."""
    stop = threading.Event()

    def watch():
        # The raw descriptor, not sys.stdin.buffer: a daemon thread blocked
        # in the buffered reader holds its lock, and CPython then dies with a
        # fatal error (0xC0000005) at interpreter shutdown.
        try:
            while os.read(0, 4096):
                pass
        except Exception:  # noqa: BLE001
            pass
        stop.set()

    threading.Thread(target=watch, daemon=True).start()
    code = 0
    for uid in uids:
        if stop.is_set():
            code = 3
            print(STOPPED_MARK, flush=True)
            break
        do_one(uid)
        print(DONE_MARK + uid, flush=True)
    peak = peak_rss()
    if peak:
        print(f"{PEAK_MARK}{peak}", flush=True)
    return code


# ---------------------------------------------------------------------------
# The parent side
# ---------------------------------------------------------------------------

def balance(groups, n):
    """Split `groups` (lists of uids that must stay together, e.g. one CZI's
    sections) into `n` shards of about equal size, largest group first."""
    shards = [[] for _ in range(n)]
    for g in sorted(groups, key=len, reverse=True):
        min(shards, key=len).extend(g)
    return [s for s in shards if s]


#: How often one item may take its worker down before it is given up on.
CRASHES_PER_ITEM = 2
#: How many times in a row one worker slot is restarted without finishing an
#: item in between - a stage that crashes on every item is broken, not
#: unlucky. Any finished item resets the count, so a few bad files (or a few
#: random crashes over a long run) never starve the rest of the shard.
RESTARTS_PER_WORKER = 5


def isolate_single():
    """True when a 1-worker run can still go to a child process.

    A native crash (an access violation inside a compiled reader, say) kills
    the process it happens in. In a child, the parent sees it, restarts the
    work after the item that crashed and carries on; in this process, the
    whole stage dies. False in a frozen build (no separate interpreter) or with
    env LS_IN_PROCESS=1, and then 1 worker runs in this process as before.
    """
    if os.environ.get("LS_IN_PROCESS") == "1":
        return False
    return python_exe() is not None


def exit_text(code):
    """A worker's exit code as people meet it: Windows crash codes in hex,
    with plain words when the code is a known crash (see ls_exitcode)."""
    from ls_exitcode import exit_meaning, exit_text as short
    meaning = exit_meaning(code)
    return f"{short(code)}, {meaning}" if meaning else short(code)


def run_shards(script, argv, shards, journal, out_dir, done_before=0, total=None,
               what="sections", on_crash=None):
    """Run `script argv --shard-file <k>` for each shard and wait for them all.

    Returns True if a stop was requested (STOP file or Ctrl+C), else False.
    Worker output is relayed line by line; their `@@done` lines drive the
    progress bar.

    A worker that dies (any exit but 0, or 3 after its stop mark: a native
    crash, a kill) is started again on the items of its shard it had not
    reported done. The first of those is the one it died on: it is moved to
    the end of the shard, so the items after it are built first, and the
    restarted worker finds it in env CRASHED_ENV (crashed_items) - an item
    that takes its worker down CRASHES_PER_ITEM times is given up on -
    `on_crash(uid, why)` records it as the stage's failure for that item. A
    slot restarted RESTARTS_PER_WORKER times in a row with no item finished in
    between is left, its remaining items unbuilt; the stage reports them as
    missing.
    """
    exe = python_exe()
    env = dict(os.environ)
    env["LS_PROGRESS"] = "0"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONFAULTHANDLER"] = "1"     # a native crash prints its Python stack
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    total = total if total is not None else done_before + sum(len(s) for s in shards)
    lines = queue.Queue()
    slots = {}

    def start(k, uids):
        s = slots.setdefault(k, {"done": set(), "crashes": {}, "restarts": -1, "gen": -1})
        s["restarts"] += 1
        s["gen"] += 1
        s["stopped"] = False
        s["todo"] = list(uids)
        name = k if s["gen"] == 0 else f"{k}r{s['gen']}"
        f = journal.write_shard(name, uids)
        wenv = dict(env)
        wenv[CRASHED_ENV] = ",".join(sorted(s["crashes"]))
        p = subprocess.Popen([exe, script, *argv, SHARD_FLAG, f],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, env=wenv, creationflags=flags,
                             cwd=os.path.dirname(os.path.abspath(script)))
        s["proc"] = p

        def pump(p=p, k=k, gen=s["gen"]):
            for raw in iter(p.stdout.readline, b""):
                lines.put((k, gen, raw.decode("utf-8", errors="replace").rstrip("\r\n")))
            lines.put((k, gen, None))

        threading.Thread(target=pump, daemon=True).start()

    for k, uids in enumerate(shards):
        start(k, uids)
    n = len(slots)
    print(f"  {n} worker process{'es' if n != 1 else ''} on "
          f"{sum(len(s) for s in shards)} {what}")

    done, live, stopping, peaks, gave_up = done_before, len(slots), False, [], []

    def ask_stop():
        for s in slots.values():
            try:
                s["proc"].stdin.close()
            except OSError:
                pass

    def wait(p):
        while True:
            try:
                return p.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                continue
            except KeyboardInterrupt:
                continue

    def ended(k):
        """Slot k's process has closed its output: done, or restarted."""
        nonlocal done
        s = slots[k]
        code = wait(s["proc"])
        if code == 0 or (code == 3 and s["stopped"]) or stopping:
            return False
        left = [u for u in s["todo"] if u not in s["done"]]
        if not left:
            # Everything reported done; it died on the way out. Nothing lost.
            print(f"  [w{k}] exited with {exit_text(code)} after finishing its items")
            return False
        culprit = left[0]
        n_hit = s["crashes"][culprit] = s["crashes"].get(culprit, 0) + 1
        print(f"  !! worker {k} crashed (exit {exit_text(code)}) on {culprit}"
              f" - crash {n_hit} of {CRASHES_PER_ITEM} allowed for it")
        if n_hit >= CRASHES_PER_ITEM:
            why = (f"its worker crashed {n_hit} times on it (exit {exit_text(code)}); "
                   f"given up so the rest could be built")
            print(f"  !! giving up on {culprit}: {why}")
            if on_crash is not None:
                on_crash(culprit, why)
            left = left[1:]
            done += 1
            PG.report(done, total, what)
        else:
            # Tried again last: the items after it are built first, whatever
            # this one turns out to be.
            left = left[1:] + [culprit]
        if not left:
            return False
        if s["restarts"] >= RESTARTS_PER_WORKER:
            print(f"  !! worker {k} crashed {s['restarts'] + 1} times in a row: not restarted; "
                  f"its {len(left)} remaining {what} are left unbuilt")
            gave_up.append((k, code))
            return False
        print(f"  restarting worker {k} on its {len(left)} remaining {what}")
        start(k, left)
        return True

    while live:
        try:
            try:
                k, gen, line = lines.get(timeout=0.5)
            except queue.Empty:
                k, gen, line = None, None, ""
            if k is not None and line is None:
                if gen == slots[k]["gen"] and not ended(k):
                    live -= 1
            elif line.startswith(DONE_MARK):
                slots[k]["done"].add(line[len(DONE_MARK):].strip())
                slots[k]["restarts"] = 0    # progress: the crash budget starts over
                done += 1
                PG.report(done, total, what)
            elif line.startswith(PEAK_MARK):
                peaks.append(int(line[len(PEAK_MARK):]))
            elif line.startswith(STOPPED_MARK):
                slots[k]["stopped"] = True
            elif line.startswith(PG.MARK):
                pass
            elif k is not None:
                print(f"  [w{k}] {line}" if line.strip() else "")
            if not stopping and stop_requested(out_dir):
                print("  stop requested: workers finish their current item and stop")
                stopping = True
                ask_stop()
        except KeyboardInterrupt:
            if not stopping:
                print("\n  stopping: workers finish their current item and stop")
                stopping = True
                ask_stop()
    if not stopping:
        ask_stop()
    if peaks:
        print(f"  worker peak memory {max(peaks) / 1e9:.2f} GB")
    if gave_up:
        print(f"  !! {len(gave_up)} worker(s) failed "
              f"(exit {[exit_text(c) for _, c in gave_up]})")
    return stopping
