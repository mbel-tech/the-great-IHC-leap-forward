"""Where the ROI curator's exports go when the output folder cannot be written.

The red NOT SAVED warning above the curator means writes to the output folder are
failing - most often because it is on an external or USB drive that dropped out
or went read-only. The decisions are then in the page only. "Save exports on this
computer" beside the warning exports them to a folder on the computer's own disk
instead, and the folder is recorded (`curator_backup_dir` in the study, and in
settings.json against the output folder) so Import curation (04q) and Measure
(05a) find the export there.

No Qt here: what is suggested, and whether a folder will take a file, are
tested without a window.
"""

import os
import re
import tempfile

#: The app's folder in Documents, as the tutorial pack uses it.
APP_FOLDER = "The Great IHC Leap Forward"
SUBFOLDER = "Curator exports"


def _slug(name):
    slug = re.sub(r"[^A-Za-z0-9]+", "-", str(name or "")).strip("-")
    return slug or "study"


def _existing(path):
    """`path`, or its nearest ancestor that exists."""
    path = os.path.abspath(path)
    while not os.path.exists(path):
        up = os.path.dirname(path)
        if up == path:
            break
        path = up
    return path


def same_drive(a, b):
    """True when folders `a` and `b` are on one drive (or cannot be told apart).

    The drive letter where there is one (Windows); otherwise the device of the
    nearest folder that exists, which tells an external disk under /Volumes or
    /media from the computer's own.
    """
    if not a or not b:
        return False
    da = os.path.splitdrive(os.path.abspath(a))[0]
    db = os.path.splitdrive(os.path.abspath(b))[0]
    if da or db:
        return os.path.normcase(da) == os.path.normcase(db)
    try:
        return os.stat(_existing(a)).st_dev == os.stat(_existing(b)).st_dev
    except OSError:
        return False


def on_outputs_drive(folder, out_root, home=None):
    """True when `folder` shares a drive with the output folder and that drive is
    not the computer's own (the one the home folder is on) - the case worth a warning."""
    home = home or os.path.expanduser("~")
    return same_drive(folder, out_root) and not same_drive(out_root, home)


def suggest(out_root, study_name=None, home=None, app_home=None, token=None):
    """The folder to offer: Documents/The Great IHC Leap Forward/Curator exports/<study>.

    On the computer, not on the drive the output folder is on - that drive is the
    likely reason the save failed. When Documents is on that same drive, the app's
    own folder (settings.json's, `app_home`) is offered instead, if it is not.
    `token` (the study's mark) is added to the name, so two studies that share a
    name are not offered one folder and do not read each other's exports.
    """
    leaf = _slug(study_name) + ("-" + token[:6] if token else "")
    home = home or os.path.expanduser("~")
    docs = os.path.join(home, "Documents")
    if not os.path.isdir(docs):
        docs = home
    first = os.path.join(docs, APP_FOLDER, SUBFOLDER, leaf)
    if not same_drive(first, out_root) or not app_home:
        return first
    second = os.path.join(app_home, "curator_exports", leaf)
    return second if not same_drive(second, out_root) else first


def writable(folder):
    """None when a file can be written into `folder` (made if missing), else why not."""
    try:
        os.makedirs(folder, exist_ok=True)
        fd, probe = tempfile.mkstemp(prefix=".write_test_", dir=folder)
        os.close(fd)
        os.remove(probe)
        return None
    except OSError as exc:
        return exc.strerror or str(exc)
