"""A native crash of the window process, caught on the next start.

When the app's own process dies in native code (a Qt or libCZI fault, an
access violation) Python's excepthook never runs. `faulthandler` still can:
it writes the frames it died in to a file. The window process keeps one such
file open for its whole life (`lsapp-fault-<pid>.log` beside the crash log)
and deletes it on a clean exit. So a file still there, and not empty, on a
later start is a crash nobody saw: `collect()` turns it into a problem report
and removes it.

Stage child processes get their faulthandler from PYTHONFAULTHANDLER
(app/supervise.py) and print to the pipe the app reads; this module is only
for the window process. Nothing here raises.
"""

import atexit
import faulthandler
import os
import re
import time

from crash_log import crash_log_path

PREFIX = "lsapp-fault-"
STALE_EMPTY_DAYS = 7

_state = {"fh": None, "path": None}


def fault_folder():
    """Beside the crash log; in LS_REPORTS_DIR's folder when that is set (the
    test suites), so a suite never reads or writes the real one. None if off."""
    override = os.environ.get("LS_REPORTS_DIR")
    if override is not None:
        if override.strip().lower() in ("off", "0", "none", ""):
            return None
        try:
            os.makedirs(override, exist_ok=True)
        except OSError:
            return None
        return override
    log = crash_log_path()
    return os.path.dirname(log) if log else None


def fault_log_path(pid=None):
    """This process's fault file, or None."""
    folder = fault_folder()
    return os.path.join(folder, f"{PREFIX}{pid or os.getpid()}.log") if folder else None


def enable():
    """Point faulthandler at this process's fault file; removed again on a clean exit."""
    if _state["fh"] is not None:
        return _state["path"]
    path = fault_log_path()
    if not path:
        return None
    try:
        fh = open(path, "w", encoding="utf-8")
        faulthandler.enable(file=fh, all_threads=True)
    except Exception:                                       # noqa: BLE001
        return None
    _state.update(fh=fh, path=path)
    atexit.register(disable)
    return path


def disable():
    """A clean exit: stop faulthandler and remove the (empty) fault file."""
    fh, path = _state["fh"], _state["path"]
    if fh is None:
        return
    try:
        faulthandler.disable()
    except Exception:                                       # noqa: BLE001
        pass
    try:
        fh.close()
    except Exception:                                       # noqa: BLE001
        pass
    try:
        os.remove(path)
    except OSError:
        pass
    _state.update(fh=None, path=None)


def collect(context=None):
    """Turn fault files other processes left behind into problem reports.

    Returns the report files kept. An empty file left by a process that was
    ended without crashing (Task Manager, a power cut) is no report; it is
    removed once it is STALE_EMPTY_DAYS old, in case its process still runs.
    """
    folder = fault_folder()
    if not folder:
        return []
    kept = []
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    mine = os.path.basename(_state["path"] or "")
    for name in names:
        if not re.match(rf"^{re.escape(PREFIX)}\d+\.log$", name) or name == mine:
            continue
        path = os.path.join(folder, name)
        try:
            size, mtime = os.path.getsize(path), os.path.getmtime(path)
        except OSError:
            continue
        if size == 0:
            if time.time() - mtime > STALE_EMPTY_DAYS * 86400:
                try:
                    os.remove(path)
                except OSError:
                    pass
            continue
        # Moved aside first: on Windows a file another running copy still
        # holds open cannot be moved, and is left to that copy.
        taken = path + ".reading"
        try:
            os.replace(path, taken)
        except OSError:
            continue
        try:
            with open(taken, encoding="utf-8", errors="replace") as fh:
                lines = fh.read().splitlines()
            import problem_report as PRP
            import report_queue as RQ
            # Only a dump that says the process died: on Windows faulthandler
            # also prints exceptions a library caught and lived through.
            if any(ln.startswith(("Fatal Python error", "Windows fatal exception"))
                   for ln in lines):
                saved = RQ.save(PRP.from_fault_dump(lines, context=context))
                if saved:
                    kept.append(saved)
        except Exception:                                   # noqa: BLE001
            pass
        try:
            os.remove(taken)
        except OSError:
            pass
    return kept
