"""A note in the output folder that a step is running there, so a second run is warned.

Nothing stopped two windows, or two computers that share a drive, from running steps
into one output folder at the same time; their files then interleave. While a step
runs, the app keeps `.running.json` in the output folder (which computer, which
window, which step, since when) and touches it every HEARTBEAT seconds. Before a run
starts, a note from somewhere else that was touched within STALE seconds is shown and
the person decides. A note left behind by a crash, a closed laptop or a dropped drive
stops being touched, so it goes stale on its own and is never in the way.

No Qt here. Every read and write gives up quietly: the output folder may be on a drive
that has just gone, and a missing note must never stop a run.
"""

import json
import os
import socket
import time
import uuid

NAME = ".running.json"
HEARTBEAT = 60          # seconds between touches while a step runs
STALE = 10 * 60         # a note not touched for this long belongs to nobody

#: This window, for the note: one per app process.
_OWNER = uuid.uuid4().hex


def path(out_root):
    return os.path.join(out_root, NAME)


def _host():
    try:
        return socket.gethostname() or "?"
    except OSError:
        return "?"


def claim(out_root, step, study_path=None, owner=None):
    """Write this window's note: `step` is running. True if it was written."""
    if not out_root:
        return False
    note = {"owner": owner or _OWNER, "computer": _host(), "pid": os.getpid(),
            "step": str(step), "study": study_path or "",
            "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    target = path(out_root)
    tmp = target + ".%s.tmp" % (owner or _OWNER)[:8]
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(note, fh, indent=1)
        os.replace(tmp, target)
        return True
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


def touch(out_root, owner=None):
    """Keep this window's note fresh. Leaves another window's note alone."""
    note = _read(out_root)
    if note is not None and note.get("owner") == (owner or _OWNER):
        try:
            os.utime(path(out_root), None)
        except OSError:
            pass


def release(out_root, owner=None):
    """Remove this window's note. Another window's note is left where it is."""
    note = _read(out_root)
    if note is not None and note.get("owner") == (owner or _OWNER):
        try:
            os.remove(path(out_root))
        except OSError:
            pass


def _read(out_root):
    if not out_root:
        return None
    try:
        with open(path(out_root), encoding="utf-8") as fh:
            note = json.load(fh)
    except (OSError, ValueError):
        return None
    return note if isinstance(note, dict) else None


def elsewhere(out_root, owner=None, now=None):
    """The note of a run going on somewhere else in this output folder, or None.

    None when there is no note, when it is this window's own, or when it has not been
    touched for STALE seconds (what a crash or a closed laptop leaves behind).
    """
    note = _read(out_root)
    if note is None or note.get("owner") == (owner or _OWNER):
        return None
    try:
        age = (now if now is not None else time.time()) - os.path.getmtime(path(out_root))
    except OSError:
        return None
    if age > STALE:
        return None
    note["age_s"] = max(0, int(age))
    return note


def warning_text(note):
    """What the person is told before running over another run, from `elsewhere`'s note."""
    where = note.get("computer") or "another computer"
    if where == _host():
        where = "another window on this computer"
    return ("This study's output folder is in use: %s is running \"%s\" there "
            "(started %s).\n\nTwo runs writing into one folder at once can mix their "
            "files. Wait for it to finish, or run anyway if you are sure it has stopped."
            % (where, note.get("step") or "a step", note.get("started") or "earlier"))
