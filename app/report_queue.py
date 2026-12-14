"""Problem reports waiting on this computer.

One JSON file per distinct problem (`report-<fingerprint>.json`) in a
`reports` folder beside the crash log - the per-user folder, never a study
folder. The same problem again bumps the file's `count` and `updated`
instead of adding a file. At most MAX_REPORTS are kept and none older than
MAX_AGE_DAYS. `LS_REPORTS_DIR` names another folder (the test suites use
it so they never write into a real user's folder); `off` keeps nothing.

Nothing here raises: it is called from exception hooks.
"""

import json
import os
import re
import tempfile
import time

import problem_report as PRP
from crash_log import crash_log_path

MAX_REPORTS = 20
MAX_AGE_DAYS = 30


def reports_dir():
    """The folder reports live in, made if needed; None when switched off or unwritable."""
    override = os.environ.get("LS_REPORTS_DIR")
    if override is not None and override.strip().lower() in ("off", "0", "none", ""):
        return None
    try:
        if override:
            folder = override
        else:
            log = crash_log_path()
            if not log:
                return None
            folder = os.path.join(os.path.dirname(log), "reports")
        os.makedirs(folder, exist_ok=True)
        return folder
    except Exception:                                       # noqa: BLE001
        return None


def _write(path, data):
    fd, tmp = tempfile.mkstemp(prefix=".report-", suffix=".tmp", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _read(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except Exception:                                       # noqa: BLE001
        return None


def _files(folder):
    try:
        names = [n for n in os.listdir(folder) if n.startswith("report-") and n.endswith(".json")]
    except OSError:
        return []
    out = []
    for n in names:
        p = os.path.join(folder, n)
        try:
            out.append((os.path.getmtime(p), p))
        except OSError:
            continue
    out.sort(reverse=True)
    return out


def _prune(folder):
    cutoff = time.time() - MAX_AGE_DAYS * 86400
    files = _files(folder)
    for i, (mtime, p) in enumerate(files):
        if mtime < cutoff or i >= MAX_REPORTS:
            try:
                os.remove(p)
            except OSError:
                pass


def save(report):
    """Keep `report`; returns its file, or None. Never raises."""
    try:
        folder = reports_dir()
        if folder is None:
            return None
        fp = str(report.get("fingerprint") or "")
        if not re.match(r"^[0-9a-f]{6,64}$", fp):
            fp = PRP.fingerprint(report)
            report["fingerprint"] = fp
        path = os.path.join(folder, f"report-{fp}.json")
        old = _read(path) if os.path.exists(path) else None
        if old:
            try:
                old["count"] = int(old.get("count", 1)) + 1
            except (TypeError, ValueError):
                old["count"] = 2
            old["updated"] = report.get("updated") or old.get("updated")
            old["app"] = report.get("app", old.get("app"))
            old["consented"] = bool(old.get("consented")) and bool(report.get("consented"))
            data = old
        else:
            data = report
        _write(path, data)
        _prune(folder)
        return path if os.path.exists(path) else None
    except Exception:                                       # noqa: BLE001
        return None


def pending():
    """[(path, report)] newest first; expired and extra files removed, broken ones skipped."""
    folder = reports_dir()
    if folder is None:
        return []
    _prune(folder)
    out = []
    for _mtime, p in _files(folder):
        data = _read(p)
        if data is not None:
            out.append((p, data))
    return out


def find(stage, since):
    """The report for `stage` saved or updated at or after `since` (epoch), else None."""
    for p, data in pending():
        try:
            if data.get("stage") == stage and os.path.getmtime(p) >= since:
                return p
        except OSError:
            continue
    return None


def remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def save_copy(path, dest, context=None):
    """Write the report at `path` to `dest` for the user to pass on.

    Returns the reasons it was refused ([] when written): the leak check runs
    first, and a report that fails it is not written anywhere."""
    data = _read(path)
    if data is None:
        return ["the report could not be read"]
    reasons = PRP.find_leaks(data, context)
    if reasons:
        return reasons
    try:
        with open(dest, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
    except OSError as e:
        return [f"the file could not be written ({e.strerror or 'error'})"]
    return []
