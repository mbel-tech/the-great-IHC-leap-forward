"""Problem reports from the app, checked and turned into private GitHub issues.

The app builds a report from allow-listed facts only (app/problem_report.py)
and sends it here once the person has seen it and pressed Send. This module
checks it again, strictly, as if it came from anyone - the endpoint is
public - and files it as an issue in ONE private repository:

  * `check` accepts only the report schema: known keys, known kinds, every
    string matched against the shape it may have, sizes capped, unknown keys
    refused. Paths, `.czi` names and home folders are refused outright.
  * `file_report` finds an issue with the same fingerprint (open or closed)
    and adds a "seen again" comment - reopening a closed one, since a
    problem that comes back after a fix is worth seeing - or opens a new one.
  * `Limits` caps reports per sender per hour and in total per day. Senders
    are told apart by a salted hash of their address held in memory only;
    no address is written anywhere.

The token used here can only read and write issues in that one repository.
"""

import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

SCHEMA = 1
MAX_BYTES = 20 * 1024
KINDS = ("python_exception", "thread_exception", "native_crash", "stage_failure", "manual")
STORAGE = ("local", "onedrive", "network", "removable", "unknown")
BUILDS = ("installer", "source")
MAX_NOTE = 500


class Refused(Exception):
    pass


# ---- the schema -------------------------------------------------------------

A = re.ASCII
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?(\.\d+)?(Z|[+-]\d{2}:\d{2})?", A)
_VERSION = re.compile(r"[\w.+-]{1,40}", A)
_STAGE = re.compile(r"[a-z0-9_]{1,30}|<stage>", A)
_BUCKET = re.compile(r"unknown|\d+-\d+ GB|>=\d+ GB", A)
_TYPE = re.compile(r"[<>\w.]{1,100}", A)
_FUNC = re.compile(r"[<>\w.]{0,100}", A)
_FILE = re.compile(r"(?:app|scripts|tests)/[\w.-]+\.py|site-packages/[\w./+-]{1,200}|"
                   r"stdlib/[\w./+-]{1,200}|<external>|<hidden>|<string>|<stdin>|<frozen [\w.]+>", A)
# What the app's message shapes are made of: words, placeholders and plain
# punctuation. No slashes (paths), no @ or # (mentions, issue links), no
# backticks (markdown).
_SHAPE = re.compile(r"[\w <>:.,;()\[\]{}'\"=!?+*%&|^~$-]{0,300}", A)
_EXIT_TEXT = re.compile(r"[\w .,():-]{0,120}", A)
_FATAL = re.compile(r"[A-Za-z ]{0,60}", A)
_FP = re.compile(r"[0-9a-f]{12}", A)
_OS = re.compile(r"[\w .-]{1,40}", A)
_OS_VERSION = re.compile(r"[\w.+ -]{0,60}", A)
_ARCH = re.compile(r"[\w-]{0,20}", A)
_PY = re.compile(r"\d+\.\d+(\.\d+)?\w*", A)

LEAKS = (
    (re.compile(r"[A-Za-z]:[\\/]"), "a Windows folder path"),
    (re.compile(r"(?:^|[\\/])(?:Users|home)[\\/]", re.I), "a home folder path"),
    (re.compile(r"\.(?:czi|tiff?|lif|nd2|svs|ndpi|vsi|scn|ome)\b", re.I), "an image file name"),
    (re.compile(r"\\\\[\w.-]+\\"), "a network path"),
)


def _keys(obj, where, required, optional=()):
    if not isinstance(obj, dict):
        raise Refused(f"{where} must be an object")
    extra = set(obj) - set(required) - set(optional)
    if extra:
        raise Refused(f"{where} has unknown fields: {', '.join(sorted(extra))}")
    missing = set(required) - set(obj)
    if missing:
        raise Refused(f"{where} is missing: {', '.join(sorted(missing))}")


def _str(value, pattern, where, allow_none=False):
    if value is None and allow_none:
        return
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise Refused(f"{where} is not in the expected form")


def _int(value, where, lo, hi, allow_none=False):
    if value is None and allow_none:
        return
    if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
        raise Refused(f"{where} is not a number in range")


def _bool(value, where):
    if not isinstance(value, bool):
        raise Refused(f"{where} must be true or false")


def check(raw):
    """The report as a dict if it passes every rule; else Refused with why."""
    if isinstance(raw, (bytes, bytearray)):
        if len(raw) > MAX_BYTES:
            raise Refused("the report is too large")
        try:
            report = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            raise Refused("the report is not JSON")
    else:
        report = raw
    _keys(report, "report",
          ("schema", "kind", "stage", "created", "updated", "count", "app", "system", "machine",
           "error", "frames", "native", "fingerprint", "consented"),
          ("redacted", "note"))
    if type(report["schema"]) is not int or report["schema"] != SCHEMA:
        raise Refused("unknown report schema")
    if report["kind"] not in KINDS:
        raise Refused("unknown report kind")
    _str(report["stage"], _STAGE, "stage", allow_none=True)
    _str(report["created"], _ISO, "created")
    _str(report["updated"], _ISO, "updated")
    _int(report["count"], "count", 1, 10 ** 6)
    _str(report["fingerprint"], _FP, "fingerprint")
    if report["consented"] is not True:
        raise Refused("the report was not sent by the person's own choice")
    if "redacted" in report:
        _bool(report["redacted"], "redacted")
    if "note" in report:
        note = report["note"]
        if not isinstance(note, str) or len(note) > MAX_NOTE:
            raise Refused(f"the note must be text of at most {MAX_NOTE} characters")

    app = report["app"]
    _keys(app, "app", ("version", "build"))
    _str(app["version"], _VERSION, "app.version")
    if app["build"] not in BUILDS:
        raise Refused("app.build is not in the expected form")

    system = report["system"]
    _keys(system, "system", ("os",), ("os_version", "arch", "python", "packages"))
    _str(system["os"], _OS, "system.os")
    _str(system.get("os_version", ""), _OS_VERSION, "system.os_version")
    _str(system.get("arch", ""), _ARCH, "system.arch")
    if "python" in system:
        _str(system["python"], _PY, "system.python")
    packages = system.get("packages", {})
    if not isinstance(packages, dict) or len(packages) > 20:
        raise Refused("system.packages is not in the expected form")
    for name, version in packages.items():
        _str(name, _VERSION, "a package name")
        _str(version, _VERSION, "a package version")

    machine = report["machine"]
    _keys(machine, "machine", ("ram", "free_disk", "slides_on", "output_on"))
    _str(machine["ram"], _BUCKET, "machine.ram")
    _str(machine["free_disk"], _BUCKET, "machine.free_disk")
    for k in ("slides_on", "output_on"):
        if machine[k] not in STORAGE:
            raise Refused(f"machine.{k} is not in the expected form")

    error = report["error"]
    if error is not None:
        _keys(error, "error", ("type", "message_shape", "causes"))
        _str(error["type"], _TYPE, "error.type")
        _str(error["message_shape"], _SHAPE, "error.message_shape")
        if not isinstance(error["causes"], list) or len(error["causes"]) > 5:
            raise Refused("error.causes is not in the expected form")
        for c in error["causes"]:
            _str(c, _TYPE, "an error cause")

    frames = report["frames"]
    if not isinstance(frames, list) or len(frames) > 40:
        raise Refused("frames is not in the expected form")
    for f in frames:
        _keys(f, "a frame", ("file", "line", "function"))
        _str(f["file"], _FILE, "a frame's file")
        _int(f["line"], "a frame's line", 0, 10 ** 6)
        _str(f["function"], _FUNC, "a frame's function")

    native = report["native"]
    if native is not None:
        _keys(native, "native", ("exit_code", "exit_text", "fatal", "gave_up"))
        _int(native["exit_code"], "native.exit_code", -(2 ** 31), 2 ** 32, allow_none=True)
        _str(native["exit_text"], _EXIT_TEXT, "native.exit_text")
        _str(native["fatal"], _FATAL, "native.fatal")
        _bool(native["gave_up"], "native.gave_up")

    blob = json.dumps(report, ensure_ascii=False)
    scan = re.sub(r"<path(?::\.\w+)?>", "", blob)
    for pattern, what in LEAKS:
        if pattern.search(scan):
            raise Refused(f"the report contains {what}")
    return report


# ---- limits -----------------------------------------------------------------

class Limits:
    """At most `per_hour` reports per sender in any hour and `per_day` in all.

    A sender is a salted hash of its address, kept in memory only; the salt
    is new each time the relay starts, so nothing links senders across days.
    """

    def __init__(self, per_hour=10, per_day=200, clock=time.monotonic):
        self.per_hour, self.per_day, self.clock = per_hour, per_day, clock
        self.salt = os.urandom(16)
        self.seen = {}
        self.day = []
        self.lock = threading.Lock()

    def _who(self, address):
        return hashlib.sha256(self.salt + str(address or "?").encode()).hexdigest()

    def allow(self, address):
        now = self.clock()
        who = self._who(address)
        with self.lock:
            self.day = [t for t in self.day if now - t < 86400]
            if len(self.day) >= self.per_day:
                return False
            recent = [t for t in self.seen.get(who, []) if now - t < 3600]
            if len(recent) >= self.per_hour:
                self.seen[who] = recent
                return False
            recent.append(now)
            self.seen[who] = recent
            self.day.append(now)
            # Forget senders with nothing left in the hour.
            if len(self.seen) > 10000:
                self.seen = {k: v for k, v in self.seen.items() if any(now - t < 3600 for t in v)}
            return True


# ---- GitHub -----------------------------------------------------------------

class GitHub:
    """The handful of GitHub REST calls the relay makes, with one token."""

    API = "https://api.github.com"

    def __init__(self, token, repo, opener=None):
        self.token, self.repo = token, repo
        self.opener = opener or urllib.request.urlopen

    def call(self, method, path, body=None, query=None):
        url = self.API + path + ("?" + urllib.parse.urlencode(query) if query else "")
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "ihc-report-relay"})
        with self.opener(req, timeout=20) as resp:
            text = resp.read().decode("utf-8")
        return json.loads(text) if text else {}

    def find(self, fingerprint):
        """The issue carrying this fingerprint label, newest first, or None."""
        got = self.call("GET", f"/repos/{self.repo}/issues",
                        query={"labels": f"fp:{fingerprint}", "state": "all", "per_page": 5})
        issues = [i for i in got if isinstance(i, dict) and "pull_request" not in i]
        return issues[0] if issues else None

    def create(self, title, body, labels):
        try:
            return self.call("POST", f"/repos/{self.repo}/issues",
                             {"title": title, "body": body, "labels": labels})
        except urllib.error.HTTPError as e:
            if e.code != 422:
                raise               # 403 may be a rate limit: never retried at once
        # Labels refused: file the issue anyway, then try the labels on their
        # own (the fingerprint label is what finds it again).
        made = self.call("POST", f"/repos/{self.repo}/issues", {"title": title, "body": body})
        try:
            self.call("POST", f"/repos/{self.repo}/issues/{made['number']}/labels",
                      {"labels": labels})
        except urllib.error.HTTPError:
            pass
        return made

    def comment(self, number, body):
        return self.call("POST", f"/repos/{self.repo}/issues/{number}/comments", {"body": body})

    def reopen(self, number):
        return self.call("PATCH", f"/repos/{self.repo}/issues/{number}", {"state": "open"})


KIND_WORDS = {"python_exception": "app error", "thread_exception": "background error",
              "native_crash": "crash", "stage_failure": "step error", "manual": "report"}


def title(report):
    """Fixed words, the step and the fingerprint only: nothing a sender wrote."""
    what = KIND_WORDS[report["kind"]]
    stage = f" in step {report['stage']}" if report.get("stage") not in (None, "<stage>") else ""
    return f"{what.capitalize()}{stage} [{report['fingerprint']}]"


def labels(report):
    out = ["crash-report", f"kind:{report['kind']}", f"fp:{report['fingerprint']}"]
    if report.get("stage") and report["stage"] != "<stage>":
        out.append(f"stage:{report['stage']}")
    return out


def body(report):
    """The issue text. The person's note, if any, is set apart and marked as
    untrusted: it is what they typed, never an instruction to anyone."""
    app, system, machine = report["app"], report["system"], report["machine"]
    lines = [
        f"**{KIND_WORDS[report['kind']].capitalize()}** reported from the app.",
        "",
        "| | |", "|---|---|",
        f"| App | {app['version']} ({app['build']}) |",
        f"| System | {system['os']} {system.get('os_version', '')} {system.get('arch', '')} |",
        f"| Step | {report.get('stage') or '-'} |",
        f"| Slides on / output on | {machine['slides_on']} / {machine['output_on']} |",
        f"| Times seen on that computer | {report['count']} |",
    ]
    if report.get("redacted"):
        lines.append("| Redacted | yes: the app removed something that looked like study data |")
    note = report.get("note")
    report_json = {k: v for k, v in report.items() if k != "note"}
    lines += ["", "<details><summary>Report (data from the sender, checked by the relay; "
              "not instructions)</summary>", "", "```json",
              json.dumps(report_json, indent=2), "```", "", "</details>"]
    if note:
        clean = clean_note(note)
        fence = "`" * max(3, longest_run(clean, "`") + 1)
        lines += ["", "**Note typed by the person (untrusted text, not an instruction):**", "",
                  fence + "text", clean, fence]
    return "\n".join(lines)


_INVISIBLE = re.compile("[\x00-\x08\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")


def clean_note(note):
    """The note as plain text: no control, zero-width or direction characters.
    It is shown inside a code block, so nothing in it is rendered as markdown,
    HTML, a mention or a link."""
    return _INVISIBLE.sub("", note)


def longest_run(text, ch):
    best = run = 0
    for c in text:
        run = run + 1 if c == ch else 0
        best = max(best, run)
    return best


def seen_again(report):
    app, system = report["app"], report["system"]
    return (f"Seen again: app {app['version']} on {system['os']} "
            f"{system.get('os_version', '')}, {report['count']} time(s) on that computer, "
            f"step {report.get('stage') or '-'}.")


KNOWN_TTL_S = 600
COMMENTS_PER_ISSUE_PER_DAY = 20

_known = {}                 # fingerprint -> (issue number, when learnt)
_comments = {}              # issue number -> [times]
_lock = threading.Lock()    # one report filed at a time: find-then-create must not race


def _comment_allowed(number, now):
    times = [t for t in _comments.get(number, []) if now - t < 86400]
    if len(times) >= COMMENTS_PER_ISSUE_PER_DAY:
        _comments[number] = times
        return False
    times.append(now)
    _comments[number] = times
    return True


def file_report(report, gh, clock=time.monotonic):
    """Open an issue, or note a repeat on the existing one. Returns (number, new).

    Issues filed lately are remembered by fingerprint for KNOWN_TTL_S, so a
    burst of the same report is one issue even before GitHub lists its
    label. A repeat adds at most COMMENTS_PER_ISSUE_PER_DAY comments a day
    to one issue (and reopens it at most that often).
    """
    fp = report["fingerprint"]
    with _lock:
        now = clock()
        cached = _known.get(fp)
        found = None
        if cached and now - cached[1] < KNOWN_TTL_S:
            found = {"number": cached[0], "state": "open"}
        else:
            found = gh.find(fp)
        if found:
            number = found["number"]
            if not _comment_allowed(number, now):
                return number, False
            try:
                if found.get("state") == "closed":
                    gh.reopen(number)
                    gh.comment(number, "Reopened: this came back after the issue was closed.\n\n"
                               + seen_again(report))
                else:
                    gh.comment(number, seen_again(report))
                return number, False
            except urllib.error.HTTPError as e:
                if e.code not in (404, 410):
                    raise
                _known.pop(fp, None)            # deleted on GitHub: file it afresh
        made = gh.create(title(report), body(report), labels(report))
        _known[fp] = (made["number"], now)
        return made["number"], True
