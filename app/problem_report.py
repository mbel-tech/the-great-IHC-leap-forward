"""Problem reports built from allow-listed facts only.

A report says which code failed, in which step, on what kind of computer -
and nothing about the study. It is assembled field by field from things that
cannot carry study data (versions, the operating system, stage ids, the
code's own file and function names); raw text is never copied in and
"cleaned". The one piece of text that is used, the exception's message, is
reduced to its shape: quoted strings, paths, numbers and anything that mixes
letters with digits (which is what subject IDs and slide names look like) are
replaced by placeholders.

`find_leaks` is the last check before a report is shown, saved to a file or
sent: it refuses a report that holds the user name, a home folder, any
absolute path, a `.czi` name, or the stem of any file in the study's slide
folder. It exists for the case where everything above was not enough.

Nothing here raises for a caller in trouble: the builders run inside
exception hooks.

See docs/superpowers/specs/2026-12-14-crash-reporting-design.md.
"""

import getpass
import hashlib
import json
import os
import platform
import re
import shutil
import sys
import traceback
from datetime import datetime, timezone

SCHEMA = 1
KINDS = ("python_exception", "thread_exception", "native_crash", "stage_failure", "manual")
STORAGE = ("local", "onedrive", "network", "removable", "unknown")

#: Native packages whose version helps explain a crash.
PACKAGES = ("PySide6", "numpy", "pylibCZIrw", "czifile", "tensorflow", "stardist",
            "scikit-image", "tifffile", "opencv-python-headless")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                # holds app/ and scripts/, source or installed
IN_APP = ("app/", "scripts/")

MAX_SHAPE = 300
MAX_FRAMES = 40


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---- message shape ---------------------------------------------------------

_QUOTED = re.compile(r"(?<!\w)'[^'\n]*'(?!\w)|\"[^\"\n]*\"|\u201c[^\u201d\n]*\u201d|"
                     r"\u2018[^\u2019\n]*\u2019|`[^`\n]*`")
# A rooted path (drive, UNC, home or /) may hold spaces, so it runs to the end of
# the line or the next ", " / ": " / ";": none of it survives.
_ROOTED = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|~[\\/]|(?<![\w.])/(?=[\w.~-]))"
                     r"[^\n;]*?(?=(?:[,:]\s)|;|$)", re.M)
_SLASHED = re.compile(r"[^\s'\"<>]*[\\/][^\s'\"<>]*")
_TOKEN = re.compile(r"\w+(?:[.\-]\w+)*", re.U)
_NUMBER = re.compile(r"^[-+]?(?:\d+(?:\.\d+)?(?:e[-+]?\d+)?)$", re.I)
_EXT = re.compile(r"\.([A-Za-z][A-Za-z0-9]{0,5})\b")

_VOCAB = []


def vocabulary():
    """Lower-case words a message may keep: those in the app's own code.

    Everything else in a message becomes `<word>`: a name that is a plain word
    (a subject called after a person, a folder called after a place) can never
    be told from an English word by its shape, but it will not be in the code.
    """
    if not _VOCAB:
        words = set()
        for sub in ("app", "scripts"):
            folder = os.path.join(ROOT, sub)
            try:
                names = os.listdir(folder)
            except OSError:
                continue
            for name in names:
                if not name.endswith(".py"):
                    continue
                try:
                    with open(os.path.join(folder, name), encoding="utf-8", errors="ignore") as fh:
                        text = fh.read()
                except OSError:
                    continue
                words.update(w.lower() for w in re.findall(r"[A-Za-z]{2,}", text))
        _VOCAB.append(frozenset(words))
    return _VOCAB[0]


def _path_mark(m):
    text = m.group(0).rstrip(".,;:)]}")
    exts = _EXT.findall(text)
    ext = exts[-1] if exts else None
    return "\x00" + (f"<path:.{ext.lower()}>" if ext else "<path>") + "\x00"


def shape_message(text):
    """The message with everything that could name the study replaced.

    Quoted text, paths, numbers, words with digits and any word not in the
    app's own code are placeholders; what is left is the sentence's frame.
    """
    text = str(text or "").replace("\x00", "")
    text = _QUOTED.sub("\x00<str>\x00", text)
    text = _ROOTED.sub(_path_mark, text)
    parts = text.split("\x00")
    for i in range(0, len(parts), 2):
        parts[i] = _SLASHED.sub(_path_mark, parts[i])
    text = "\x00".join(parts)
    parts = text.split("\x00")
    vocab = vocabulary()
    out = []
    for i, part in enumerate(parts):
        if i % 2:                           # a placeholder already
            out.append(part)
            continue

        def word(m):
            w = m.group(0)
            if _NUMBER.match(w):
                return "<n>"
            if any(c.isdigit() for c in w):
                return "<id>"
            pieces = re.split(r"[_.\-]", w)
            if w.isascii() and all(len(p) == 1 or p.lower() in vocab for p in pieces if p):
                return w
            return "<word>"
        out.append(_TOKEN.sub(word, part))
    shaped = re.sub(r"\s+", " ", "".join(out)).strip()
    return shaped[:MAX_SHAPE]


# ---- frames ----------------------------------------------------------------

def _norm(path):
    return str(path or "").replace("\\", "/")


_PSEUDO = re.compile(r"^<(?:string|stdin|frozen [\w.]+)>$")


def relative_frame(filename):
    """A frame's file as a report may name it: the app's own files by their
    place in the app, a package's by the part after site-packages, the standard
    library's after Lib/; anything else `<external>`."""
    name = str(filename or "")
    if name.startswith("<"):
        return name if _PSEUDO.match(name) else "<external>"
    norm = _norm(os.path.abspath(name) if not re.match(r"^[A-Za-z]:[\\/]", name) else name)
    low = norm.lower()
    root = _norm(ROOT).rstrip("/") + "/"
    if low.startswith(root.lower()):
        rel = norm[len(root):]
        if rel.startswith(IN_APP + ("tests/",)) and rel.count("/") == 1:
            return rel
    for marker in ("/site-packages/", "/dist-packages/"):
        at = low.rfind(marker)
        if at >= 0:
            return "site-packages/" + norm[at + len(marker):]
    for base in {sys.base_prefix, sys.prefix}:
        for sub in ("lib/python%d.%d" % sys.version_info[:2], "Lib"):
            lib = _norm(os.path.join(base, sub)).rstrip("/") + "/"
            if low.startswith(lib.lower()):
                return "stdlib/" + norm[len(lib):]
    return "<external>"


def _function(name):
    name = str(name or "")
    return name if re.match(r"^[<>\w.]{1,100}$", name) else "<function>"


def _frame(filename, line, function):
    file = relative_frame(filename)
    # An outside file's function names are as private as its path.
    return {"file": file, "line": int(line or 0) if file != "<external>" else 0,
            "function": _function(function) if file != "<external>" else ""}


def _frames_from_tb(tb):
    return [_frame(fs.filename, fs.lineno, fs.name) for fs in traceback.extract_tb(tb)[-MAX_FRAMES:]]


# ---- environment -----------------------------------------------------------

_ENV = {}


def _app_info():
    try:
        with open(os.path.join(ROOT, "VERSION.json"), encoding="utf-8") as fh:
            info = json.load(fh)
        version = str(info.get("version", ""))
        if re.match(r"^[\w.+-]{1,40}$", version):
            return {"version": version, "build": "installer"}
    except (OSError, ValueError, AttributeError):
        pass
    return {"version": "source", "build": "source"}


def _packages():
    try:
        from importlib import metadata
    except ImportError:                                     # pragma: no cover
        return {}
    got = {}
    for name in PACKAGES:
        try:
            v = metadata.version(name)
        except Exception:                                   # noqa: BLE001
            continue
        if re.match(r"^[\w.+-]{1,40}$", v):
            got[name] = v
    return got


def _system():
    if "system" not in _ENV:
        try:
            release = platform.release()
            version = platform.version() if sys.platform == "win32" else (
                platform.mac_ver()[0] if sys.platform == "darwin" else release)
            _ENV["system"] = {
                "os": platform.system() or sys.platform,
                "os_version": re.sub(r"[^\w.+ -]", "", str(version))[:60],
                "arch": platform.machine(),
                "python": platform.python_version(),
                "packages": _packages(),
            }
        except Exception:                                   # noqa: BLE001
            _ENV["system"] = {"os": sys.platform}
    return _ENV["system"]


def _ram_gb():
    if "ram" not in _ENV:
        _ENV["ram"] = _ram_gb_now()
    return _ENV["ram"]


def _ram_gb_now():
    try:
        if sys.platform == "win32":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            ms = MS()
            ms.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            return ms.ullTotalPhys / 2 ** 30
        if sys.platform == "darwin":
            import subprocess
            return int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], timeout=5)) / 2 ** 30
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30
    except Exception:                                       # noqa: BLE001
        return None


def _bucket(value, edges, unit):
    if value is None:
        return "unknown"
    lo = 0
    for edge in edges:
        if value < edge:
            return f"{lo}-{edge} {unit}"
        lo = edge
    return f">={lo} {unit}"


def storage_class(path):
    """What kind of storage a folder is on - never the folder itself."""
    if not path:
        return "unknown"
    p = str(path)
    norm = _norm(p)
    low = norm.lower()
    try:
        for var in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
            od = os.environ.get(var)
            if od and low.startswith(_norm(od).lower().rstrip("/") + "/"):
                return "onedrive"
        if "/library/cloudstorage/" in low or any(
                part.startswith("onedrive") for part in low.split("/")):
            return "onedrive"
        if norm.startswith("//"):
            return "network"
        if sys.platform == "win32" and re.match(r"^[A-Za-z]:", p):
            import ctypes
            kind = ctypes.windll.kernel32.GetDriveTypeW(p[:2] + "\\")
            return {2: "removable", 3: "local", 4: "network", 5: "removable",
                    6: "local"}.get(kind, "unknown")
        if sys.platform == "darwin" and norm.startswith("/Volumes/"):
            return "removable"
        if sys.platform.startswith("linux") and re.match(r"^/(media|mnt|run/media)/", norm):
            return "removable"
        return "local"
    except Exception:                                       # noqa: BLE001
        return "unknown"


def _free_disk_gb(path):
    try:
        return shutil.disk_usage(path).free / 2 ** 30 if path else None
    except Exception:                                       # noqa: BLE001
        return None


def _machine(context):
    context = context or {}
    out = context.get("out_root")
    output_on = storage_class(out)
    # Not asked of a network folder: a share that went away can hang the call.
    free = _free_disk_gb(out) if output_on in ("local", "removable", "onedrive") else None
    return {
        "ram": _bucket(_ram_gb(), (8, 16, 32, 64), "GB"),
        "free_disk": _bucket(free, (5, 20, 100, 500), "GB"),
        "slides_on": storage_class(context.get("source_dir")),
        "output_on": output_on,
    }


def context_from_config(path):
    """`{"source_dir", "out_root"}` of a study config, or {}: used locally only,
    for the storage class and the leak check, and never put in a report."""
    try:
        with open(path, encoding="utf-8") as fh:
            cfg = json.load(fh)
        return {k: cfg[k] for k in ("source_dir", "out_root")
                if isinstance(cfg.get(k), str) and cfg[k]}
    except Exception:                                       # noqa: BLE001
        return {}


# ---- fingerprints ----------------------------------------------------------

def _in_app(frames):
    return [f for f in frames if f["file"].startswith(IN_APP)]


def fingerprint(report):
    """Same bug, same fingerprint: no line numbers, versions or messages."""
    frames = report.get("frames") or []
    if report.get("kind") == "native_crash":
        native = report.get("native") or {}
        top = (_in_app(frames) or frames)[-1:]
        parts = ["native", str(report.get("stage") or ""), str(native.get("exit_code")),
                 str(native.get("fatal") or "")]
        parts += [f"{f['file']}:{f['function']}" for f in top]
    else:
        err = report.get("error") or {}
        parts = [str(err.get("type", ""))] + list(err.get("causes") or [])
        parts += [f"{f['file']}:{f['function']}" for f in (_in_app(frames) or frames)[-5:]]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:12]


# ---- builders --------------------------------------------------------------

def _base(kind, stage, context):
    if kind not in KINDS:
        raise ValueError(f"unknown report kind {kind!r}")
    now = _now()
    stage = str(stage) if stage is not None else None
    if stage is not None and not re.match(r"^[\w.-]{1,40}$", stage):
        stage = "<stage>"
    return {
        "schema": SCHEMA, "kind": kind, "stage": stage, "created": now, "updated": now,
        "count": 1, "app": _app_info(), "system": _system(), "machine": _machine(context),
        "error": None, "frames": [], "native": None, "fingerprint": "", "consented": False,
    }


def _type_name(exc_type):
    """The exception class's name, when it is Python's, a known package's or the app's."""
    name = getattr(exc_type, "__qualname__", None) or getattr(exc_type, "__name__", "Exception")
    module = str(getattr(exc_type, "__module__", "") or "")
    top = module.split(".", 1)[0]
    known = {p.split("-")[0].lower() for p in PACKAGES} | {"skimage", "cv2", "PIL", "pandas",
                                                           "scipy", "shiboken6", "ls_drive"}
    ok = module == "builtins" or top in sys.stdlib_module_names or top.lower() in known
    if not ok:
        mod = sys.modules.get(module)
        f = _norm(getattr(mod, "__file__", "") or "")
        ok = bool(f) and relative_frame(f).startswith(IN_APP)
    return _function(name) if ok else "<type>"


def from_exception(exc, *, kind, stage=None, context=None):
    """A report from a live exception (its traceback, never its printed text)."""
    report = _base(kind, stage, context)
    causes, seen, cur = [], {id(exc)}, exc
    while True:
        nxt = cur.__cause__ or (None if cur.__suppress_context__ else cur.__context__)
        if nxt is None or id(nxt) in seen or len(causes) >= 5:
            break
        seen.add(id(nxt))
        causes.append(_type_name(type(nxt)))
        cur = nxt
    try:
        message = str(exc)
    except Exception:                                       # noqa: BLE001
        message = ""
    report["error"] = {"type": _type_name(type(exc)), "message_shape": shape_message(message),
                       "causes": causes}
    report["frames"] = _frames_from_tb(exc.__traceback__)
    report["fingerprint"] = fingerprint(report)
    return scrub(report, context)


def manual_report(context=None):
    """A report the person starts themselves (Help > Send a problem report):
    the computer's facts only, for their note to explain. Each is its own."""
    report = _base("manual", None, context)
    report["fingerprint"] = hashlib.sha256(
        ("manual|" + report["created"] + "|" + os.urandom(8).hex()).encode()).hexdigest()[:12]
    return report


_FATAL = re.compile(r"^(?:Fatal Python error|Windows fatal exception):\s*(.*)$")
_FRAME = re.compile(r'^\s+File "(.+)", line (\d+) in (\S+)\s*$')


def from_fault_dump(lines, *, rc=None, stage=None, gave_up=False, context=None):
    """A report from a faulthandler dump (its frames and fatal-error words only)."""
    report = _base("native_crash", stage, context)
    fatal, frames, in_current, seen_current = "", [], False, False
    for line in lines or []:
        line = str(line)
        m = _FATAL.match(line.strip())
        if m:
            # The last dump is the crash that ended it all: start again.
            words = m.group(1).strip()
            fatal = words if re.match(r"^[A-Za-z][A-Za-z ]{0,59}$", words) else ""
            frames, in_current, seen_current = [], False, False
            continue
        if line.startswith("Current thread ") and not seen_current:
            in_current, seen_current = True, True
            continue
        if line.startswith(("Thread 0x", "Current thread ")) or (in_current and not line.strip()):
            in_current = False
            continue
        if in_current:
            fm = _FRAME.match(line)
            if fm:
                frames.append(_frame(fm.group(1), fm.group(2), fm.group(3)))
    frames.reverse()                    # faulthandler prints most recent first
    try:
        from ls_exitcode import describe_exit
        exit_text = describe_exit(rc) if rc is not None else ""
    except Exception:                                       # noqa: BLE001
        exit_text = ""
    report["native"] = {"exit_code": rc if isinstance(rc, int) else None,
                        "exit_text": exit_text, "fatal": fatal, "gave_up": bool(gave_up)}
    report["frames"] = frames[-MAX_FRAMES:]
    report["fingerprint"] = fingerprint(report)
    return scrub(report, context)


# ---- the last check --------------------------------------------------------

GENERIC_FOLDERS = {
    "users", "home", "documents", "documenti", "dokumenter", "desktop", "downloads",
    "onedrive", "volumes", "media", "mnt", "library", "cloudstorage", "data", "slides",
    "output", "outputs", "analysis", "study", "studies", "tmp", "temp", "private", "var",
    "program files", "appdata", "local",
}

_LEAK_PATTERNS = (
    (re.compile(r"[A-Za-z]:[\\/]"), "a Windows folder path"),
    (re.compile(r"(?:^|[\\/])(?:Users|home)[\\/]", re.I), "a home folder path"),
    (re.compile(r"\.czi\b", re.I), "a slide file name"),
    (re.compile(r"\\\\[\w.-]+\\"), "a network path"),
)


def _slide_names(context):
    folder = (context or {}).get("source_dir")
    if not folder:
        return []
    try:
        return [os.path.splitext(n)[0] for n in os.listdir(folder)]
    except OSError:
        return []


def forbidden_tokens(context):
    """Words that must never appear in a report from this computer and study:
    the user name, the home folder, the study's own folder names, and every
    slide-folder file name with its parts (`AB12_1a` gives `AB12_1a`, `AB12`)
    - a part that is a word of the app's own code excepted, or every report
    would trip on it."""
    vocab = vocabulary()
    tokens = set()
    try:
        user = getpass.getuser()
        # A user called after a word of the app's code (`runner` on a CI
        # machine) would trip on the app's own file names: not a leak.
        if len(user) >= 3 and user.lower() not in vocab:
            tokens.add(user)
    except Exception:                                       # noqa: BLE001
        pass
    home = os.path.expanduser("~")
    if len(home) > 3:
        tokens.add(_norm(home))
    for key in ("source_dir", "out_root"):
        folder = (context or {}).get(key)
        if not folder:
            continue
        for part in re.split(r"[\\/]", str(folder)):
            if (len(part) >= 4 and part.lower() not in GENERIC_FOLDERS
                    and part.lower() not in vocab and not part.endswith(":")):
                tokens.add(part)
    for stem in _slide_names(context):
        if len(stem) >= 3 and stem.lower() not in vocab:
            tokens.add(stem)
        for part in re.split(r"[_\-. ]+", stem):
            if len(part) >= 4 and part.lower() not in vocab:
                tokens.add(part)
    return sorted(tokens)


def _values(obj):
    if isinstance(obj, dict):
        for v in obj.values():
            yield from _values(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _values(v)
    elif isinstance(obj, str):
        yield obj


def find_leaks(report, context=None):
    """Plain reasons this report must not leave the computer; [] when clean.

    Only the report's text values are read (not its keys), and a token must
    stand as a whole word, so a user called `ana` does not trip on `analysis`."""
    try:
        values = [re.sub(r"<path(?::\.\w+)?>", "", v) for v in _values(report)]
    except Exception:                                       # noqa: BLE001
        return ["the report could not be read"]
    scan = "\n".join(values)
    reasons = []
    for pattern, what in _LEAK_PATTERNS:
        if pattern.search(scan):
            reasons.append(f"it contains {what}")
    low = scan.lower()
    stems = {n.lower() for n in _slide_names(context)}
    for token in forbidden_tokens(context):
        t = token.lower()
        if "/" in t:
            hit = t in low.replace("\\", "/")
        else:
            hit = re.search(rf"(?<![^\W_]){re.escape(t)}(?![^\W_])", low) is not None
        if not hit:
            continue
        if "/" in t:
            what = "this computer's home folder"
        elif t in stems or any(t in st for st in stems):
            what = "a slide or file name from the study's slide folder"
        else:
            what = "the user name or a folder name of this study"
        msg = f"it contains {what}"
        if msg not in reasons:
            reasons.append(msg)
    return reasons


def scrub(report, context=None):
    """The capture-time check, with the study the report came from: whatever
    the leak check finds is taken out (the message shape first, then any frame
    that holds it) and the report says it was. Returns the report."""
    try:
        if not find_leaks(report, context):
            return report
        if report.get("error"):
            report["error"]["message_shape"] = ""
        if find_leaks(report, context):
            for f in report.get("frames") or []:
                if find_leaks(f, context):
                    f.update(file="<hidden>", line=0, function="")
            native = report.get("native") or {}
            if native and find_leaks(native, context):
                native["fatal"] = ""
        if find_leaks(report, context) and report.get("error"):
            report["error"]["type"] = "<type>"
            report["error"]["causes"] = []
        report["redacted"] = True
    except Exception:                                       # noqa: BLE001
        pass
    return report
