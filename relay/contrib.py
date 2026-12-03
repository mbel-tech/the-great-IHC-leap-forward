"""What the upload relay accepts. No network and no Hugging Face here, so it is
tested on its own.

A contribution is one zip of `examples/<example>/v<N>/<file>` folders, as the
app's 04t packs it. Everything else is refused, with a reason the app shows the
contributor.
"""

import io
import json
import re
import threading
import time
import zipfile

SCHEMA = 1
NAME_RE = re.compile(r"^examples/([A-Za-z0-9][A-Za-z0-9._-]{0,200})/v([1-9][0-9]{0,5})/"
                     r"([A-Za-z0-9._-]+)$")
FIXED_FILES = {"example.json", "image.png", "counterstain.png", "mask.png", "outline.geojson"}
MARKER_IMAGE = re.compile(r"^image_[A-Za-z0-9._-]{1,64}\.png$")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
#: A zip may hold at most this many times its own size once unpacked: pictures
#: are PNGs that hardly compress, so anything far past this is a zip bomb.
MAX_INFLATE = 4
ABS_PATH = re.compile(r"^(/|[A-Za-z]:[\\/]|\\\\)")


class Refused(Exception):
    """The contribution is not accepted; str() is the reason, for the contributor."""


def allowed_name(name):
    return name in FIXED_FILES or bool(MARKER_IMAGE.match(name))


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)


def check(zip_bytes, codes, code, existing, max_bytes):
    """[(path in the dataset, bytes)] to add for an acceptable contribution, or
    Refused. Paths already in `existing` are left out: nothing is overwritten."""
    if not code or code not in codes:
        raise Refused("unknown contributor code")
    if len(zip_bytes) > max_bytes:
        raise Refused("too large: %.0f MB, the limit is %.0f MB"
                      % (len(zip_bytes) / 2 ** 20, max_bytes / 2 ** 20))
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
        infos = zf.infolist()
    except zipfile.BadZipFile:
        raise Refused("not a zip file")
    if not infos:
        raise Refused("the zip is empty")
    if sum(i.file_size for i in infos) > MAX_INFLATE * max(len(zip_bytes), 2 ** 20):
        raise Refused("the zip unpacks to far more than it holds")
    files, folders = [], {}
    for info in infos:
        if info.is_dir():
            continue
        m = NAME_RE.match(info.filename)
        if not m or ".." in info.filename:
            raise Refused("not an example file: %s" % info.filename)
        if not allowed_name(m.group(3)):
            raise Refused("file type not accepted: %s" % info.filename)
        if info.filename in existing:
            # Already there (an upload sent twice, a restored study): never
            # overwritten, and left out of the pull request rather than
            # refusing the files that are new.
            continue
        data = zf.read(info)
        if m.group(3).endswith(".png") and not data.startswith(PNG_MAGIC):
            raise Refused("not a PNG picture: %s" % info.filename)
        folders.setdefault(info.filename.rsplit("/", 1)[0], {})[m.group(3)] = data
        files.append((info.filename, data))
    for folder, got in folders.items():
        if "example.json" not in got and folder + "/example.json" in existing:
            continue                    # the rest of a version already in the dataset
        if "example.json" not in got:
            raise Refused("%s has no example.json" % folder)
        try:
            ex = json.loads(got["example.json"].decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise Refused("%s/example.json is not JSON" % folder)
        if not isinstance(ex, dict) or ex.get("schema") != SCHEMA:
            raise Refused("%s/example.json is not schema %d" % (folder, SCHEMA))
        if any(ABS_PATH.match(s) for s in _strings(ex)):
            raise Refused("%s/example.json holds a folder path; only file names may be shared"
                          % folder)
        if "outline.geojson" in got:
            try:
                json.loads(got["outline.geojson"].decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                raise Refused("%s/outline.geojson is not JSON" % folder)
    return files


class RateLimit:
    """At most `per_hour` contributions per code in any hour."""

    def __init__(self, per_hour=20, clock=time.monotonic):
        self.per_hour, self.clock = per_hour, clock
        self.seen = {}
        self.lock = threading.Lock()

    def allow(self, code):
        now = self.clock()
        with self.lock:
            recent = [t for t in self.seen.get(code, []) if now - t < 3600]
            if len(recent) >= self.per_hour:
                self.seen[code] = recent
                return False
            recent.append(now)
            self.seen[code] = recent
            return True
