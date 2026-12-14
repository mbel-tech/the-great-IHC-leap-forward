"""Problem reports: built from allow-listed facts only (app/problem_report.py).

A report must say enough to find a bug - which code, which step, which kind
of computer - and nothing about the study: no file or slide names, no
subject IDs, no user name, no folder paths. The exception's message is the
usual place those live, so only its shape is kept.

    python tests/test_problem_report.py
"""

import getpass
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(REPO, "app"), os.path.join(REPO, "scripts")]

import problem_report as PRP                                    # noqa: E402

FAILS = []


def chk(name, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
    if not ok:
        FAILS.append(name)


def boom(msg):
    raise ValueError(msg)


def caught(fn, *a):
    try:
        fn(*a)
    except BaseException as e:                                  # noqa: BLE001
        return e
    raise AssertionError("did not raise")


print("--- message shape ---")
chk("ids, strings, numbers",
    PRP.shape_message("no section AB12_3c in 'x.czi' at 12"),
    "no section <id> in <str> at <n>")
chk("windows path runs to the line end", PRP.shape_message(r"cannot open C:\Users\someone\slides\AB12_1a.czi now"),
    "cannot open <path:.czi>")
chk("path with spaces leaves nothing",
    PRP.shape_message(r"cannot open C:\Users\Ann Lee Rossi\My Study\Bella left.czi: denied"),
    "cannot open <path:.czi>: denied")
chk("apostrophes are not quotes", PRP.shape_message("Can't open 'Bella left' for reading"),
    "Can't open <str> for reading")
chk("letters-only names go", PRP.shape_message("no section Bella here"), "no section <word> here")
chk("unicode names go", PRP.shape_message("missing S\u00f8ren3 and S\u00f8ren"), "missing <id> and <word>")
chk("posix path", PRP.shape_message("No such file: /home/someone/out/table.csv"),
    "No such file: <path:.csv>")
chk("double quotes", PRP.shape_message('KeyError "AB12"'), "KeyError <str>")
chk("words of the app's code kept", PRP.shape_message("could not read the section"),
    "could not read the section")
chk("capped at 300", len(PRP.shape_message("word " * 200)) <= 300, True)
chk("empty", PRP.shape_message(""), "")

print("--- frames ---")
chk("app file", PRP.relative_frame(os.path.join(REPO, "app", "runner.py")), "app/runner.py")
chk("script file", PRP.relative_frame(os.path.join(REPO, "scripts", "04o_section_rgb.py")),
    "scripts/04o_section_rgb.py")
chk("site-packages", PRP.relative_frame("/opt/x/lib/python3.13/site-packages/numpy/core/a.py"),
    "site-packages/numpy/core/a.py")
chk("windows site-packages",
    PRP.relative_frame(r"C:\Program Files\App\runtime\Lib\site-packages\pylibCZIrw\czi.py"),
    "site-packages/pylibCZIrw/czi.py")
chk("elsewhere", PRP.relative_frame("/home/someone/private/thing.py"), "<external>")
chk("a Lib folder elsewhere is not stdlib", PRP.relative_frame(r"D:\Study\Lib\AB12_1a\helper.py"), "<external>")
chk("lib/python elsewhere is not stdlib", PRP.relative_frame("/home/x/lib/python3.11/AB12/x.py"), "<external>")
chk("other folders in the app root", PRP.relative_frame(os.path.join(REPO, "work", "AB12_out", "t.py")), "<external>")
chk("frozen marker", PRP.relative_frame("<frozen importlib._bootstrap>"), "<frozen importlib._bootstrap>")
chk("odd pseudo-file", PRP.relative_frame("<AB12_1a>"), "<external>")
chk("stdlib", PRP.relative_frame(os.__file__), "stdlib/os.py")

print("--- from an exception ---")
src = tempfile.mkdtemp()
out = tempfile.mkdtemp()
open(os.path.join(src, "AB12_1a.czi"), "w").close()
ctx = {"source_dir": src, "out_root": out}
e = caught(boom, f"cannot read {os.path.join(src, 'AB12_1a.czi')} for AB12")
r = PRP.from_exception(e, kind="stage_failure", stage="04o", context=ctx)
chk("schema", r["schema"], PRP.SCHEMA)
chk("kind and stage", (r["kind"], r["stage"]), ("stage_failure", "04o"))
chk("type", r["error"]["type"], "ValueError")
chk("shape", r["error"]["message_shape"], "cannot read <path:.czi>")
chk("not redacted", r.get("redacted"), None)
chk("frames are this test", [f["file"] for f in r["frames"]][-1], "tests/test_problem_report.py")
chk("innermost function", r["frames"][-1]["function"], "boom")
chk("fingerprint 12 hex", len(r["fingerprint"]) == 12 and int(r["fingerprint"], 16) >= 0, True)
chk("count 1, not consented", (r["count"], r["consented"]), (1, False))
chk("storage classes", r["machine"]["slides_on"] in PRP.STORAGE, True)
chk("no leaks", PRP.find_leaks(r, ctx), [])
blob = json.dumps(r)
chk("no slide name anywhere", "AB12" in blob, False)
chk("no temp path anywhere", src in blob or out in blob, False)
chk("bad kind refused", type(caught(lambda: PRP.from_exception(e, kind="nonsense"))), ValueError)

e2 = caught(boom, "another message entirely 99")
r2 = PRP.from_exception(e2, kind="stage_failure", stage="04o")
chk("fingerprint ignores message", r2["fingerprint"], r["fingerprint"])


def chained():
    try:
        boom("inner")
    except ValueError as inner:
        raise RuntimeError("outer") from inner


r3 = PRP.from_exception(caught(chained), kind="python_exception")
chk("causes by type", r3["error"]["causes"], ["ValueError"])
chk("chained fingerprint differs", r3["fingerprint"] != r["fingerprint"], True)

Dyn = type("Err_AB12_1a", (Exception,), {})
Dyn.__module__ = "somewhere_private"
chk("unknown exception class named <type>",
    PRP.from_exception(caught(lambda: (_ for _ in ()).throw(Dyn("x"))), kind="python_exception")["error"]["type"],
    "<type>")
ext = PRP.from_exception(e, kind="python_exception")
chk("external frames lose their function", all(f["function"] == "" for f in ext["frames"]
                                               if f["file"] == "<external>"), True)
leaky = caught(boom, "plain")
leaky_ctx = {"source_dir": src}
open(os.path.join(src, "zebrafin_7.czi"), "w").close()
sc = PRP.from_exception(caught(boom, "the zebrafin went wrong"), kind="stage_failure", context=leaky_ctx)
chk("a plain-word slide part never reaches the shape", sc["error"]["message_shape"], "the <word> went wrong")
sc["frames"][-1]["function"] = "zebrafin"
sc = PRP.scrub(sc, leaky_ctx)
chk("scrub hides a frame holding a slide-name part",
    (sc["frames"][-1]["file"], sc["frames"][-1]["function"], sc.get("redacted")), ("<hidden>", "", True))
chk("scrubbed report is clean", PRP.find_leaks(sc, leaky_ctx), [])

print("--- from a faulthandler dump ---")
WIN = [
    "reading section 3 of 12",
    "Windows fatal exception: access violation",
    "",
    "Current thread 0x00001a2c (most recent call first):",
    r'  File "C:\Program Files\App\runtime\Lib\site-packages\pylibCZIrw\czi.py", line 410 in read',
    f'  File "{os.path.join(REPO, "scripts", "04o_section_rgb.py")}", line 222 in read_band',
    f'  File "{os.path.join(REPO, "scripts", "04o_section_rgb.py")}", line 300 in main',
    "",
    "Thread 0x00002b3c (most recent call first):",
    r'  File "C:\Program Files\App\runtime\Lib\threading.py", line 359 in wait',
]
n = PRP.from_fault_dump(WIN, rc=3221225477, stage="04o", context=ctx)
chk("native kind", n["kind"], "native_crash")
chk("fatal words", n["native"]["fatal"], "access violation")
chk("exit text", n["native"]["exit_text"], "Windows error 0xC0000005 (crashed: memory access violation)")
chk("only current thread, call order",
    [(f["file"], f["function"]) for f in n["frames"]],
    [("scripts/04o_section_rgb.py", "main"), ("scripts/04o_section_rgb.py", "read_band"),
     ("site-packages/pylibCZIrw/czi.py", "read")])
chk("native no leaks", PRP.find_leaks(n, ctx), [])
n2 = PRP.from_fault_dump(WIN[:3] + [WIN[3], WIN[4].replace("410", "999"), WIN[5], WIN[6]],
                         rc=3221225477, stage="04o")
chk("native fingerprint ignores lines", n2["fingerprint"], n["fingerprint"])
LIN = ["Fatal Python error: Segmentation fault", "",
       "Current thread 0x00007f00 (most recent call first):",
       '  File "/usr/lib/python3.13/ctypes/__init__.py", line 1 in string_at']
chk("linux fatal", PRP.from_fault_dump(LIN, rc=-11)["native"]["fatal"], "Segmentation fault")
chk("no dump at all", PRP.from_fault_dump([], rc=-11, gave_up=True)["native"]["gave_up"], True)
two = (["Fatal Python error: Aborted", "", "Current thread 0x1 (most recent call first):",
        f'  File "{os.path.join(REPO, "app", "x.py")}", line 1 in first', ""] + LIN)
chk("the last dump wins", PRP.from_fault_dump(two, rc=-11)["native"]["fatal"], "Segmentation fault")
chk("no-frame crashes differ by fatal words",
    PRP.from_fault_dump(["Fatal Python error: Aborted"], rc=-6, stage="x")["fingerprint"] !=
    PRP.from_fault_dump(["Fatal Python error: Segmentation fault"], rc=-6, stage="x")["fingerprint"], True)
chk("odd fatal words dropped",
    PRP.from_fault_dump(["Fatal Python error: AB12 C:\\x"], rc=1)["native"]["fatal"], "")

print("--- leak guard ---")
bad = json.loads(json.dumps(r))
bad["frames"][0]["function"] = "AB12_1a"
chk("slide stem caught", any("slide" in x for x in PRP.find_leaks(bad, ctx)), True)
bad = json.loads(json.dumps(r))
bad["error"]["message_shape"] = "at C:\\Users\\x"
chk("windows path caught", PRP.find_leaks(bad, ctx) != [], True)
bad["error"]["message_shape"] = "at /home/x/y"
chk("posix home caught", PRP.find_leaks(bad, ctx) != [], True)
bad["error"]["message_shape"] = "file x.CZI"
chk("czi name caught", PRP.find_leaks(bad, ctx) != [], True)
_real_user = PRP.getpass.getuser
PRP.getpass.getuser = lambda: "zqmartiq"
try:
    bad["error"]["message_shape"] = "by zqmartiq"
    chk("user name caught", PRP.find_leaks(bad, ctx) != [], True)
finally:
    PRP.getpass.getuser = _real_user
clean = json.loads(json.dumps(r))
clean["error"]["message_shape"] = "analysis of the app"
chk("whole words only, keys ignored", PRP.find_leaks(clean, {"source_dir": os.path.join(src, "zz", "app")}), [])
chk("tokens skip generic folders", "Documents" in PRP.forbidden_tokens(
    {"source_dir": os.path.join(os.path.expanduser("~"), "Documents", "MyStudyX")}), False)
chk("tokens keep specific folders", "MyStudyX" in PRP.forbidden_tokens(
    {"source_dir": os.path.join(os.path.expanduser("~"), "Documents", "MyStudyX")}), True)

_real_user = PRP.getpass.getuser
PRP.getpass.getuser = lambda: "runner"
try:
    rr = PRP.from_exception(caught(boom, "case"), kind="stage_failure", context=ctx)
    chk("a user named like an app file is no leak", (rr.get("redacted"), rr["error"]["message_shape"]),
        (None, "case"))
finally:
    PRP.getpass.getuser = _real_user

print("--- context and storage ---")
cfg = os.path.join(out, "study.json")
with open(cfg, "w") as fh:
    json.dump({"source_dir": src, "out_root": out, "other": 1}, fh)
chk("context from config", PRP.context_from_config(cfg), {"source_dir": src, "out_root": out})
chk("context from nothing", PRP.context_from_config(os.path.join(out, "missing.json")), {})
chk("onedrive by name", PRP.storage_class(os.path.join("C:", "Users", "x", "OneDrive - Uni", "s")),
    "onedrive")
chk("mac cloud storage", PRP.storage_class("/Users/x/Library/CloudStorage/OneDrive-Uni/s"),
    "onedrive")
chk("unc is network", PRP.storage_class(r"\\server\share\x"), "network")
chk("none is unknown", PRP.storage_class(None), "unknown")
chk("temp is local", PRP.storage_class(src), "local")

print()
if FAILS:
    print(f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1)
print("all passed")
