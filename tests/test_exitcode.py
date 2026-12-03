"""Exit codes as people read them (scripts/ls_exitcode.py).

A Windows crash reaches Python as a 10-digit number (0xC0000005 is
3221225477). Every message that names an exit code must show the short hex
and plain words instead.

    python tests/test_exitcode.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(REPO, "app"), os.path.join(REPO, "scripts")]

import ls_exitcode as X                                         # noqa: E402

FAILS = []


def chk(name, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
    if not ok:
        FAILS.append(name)


print("--- short form ---")
chk("ordinary", X.exit_text(3), "3")
chk("unsigned crash", X.exit_text(3221225477), "0xC0000005")
chk("signed crash", X.exit_text(-1073741819), "0xC0000005")
chk("signal", X.exit_text(-9), "signal 9")
chk("none", X.exit_text(None), "?")

print("--- phrases ---")
chk("ordinary", X.describe_exit(2), "status 2")
chk("access violation", X.describe_exit(3221225477),
    "Windows error 0xC0000005 (crashed: memory access violation)")
chk("signed reads the same", X.describe_exit(-1073741819), X.describe_exit(3221225477))
chk("stack overflow", X.describe_exit(0xC00000FD),
    "Windows error 0xC00000FD (crashed: stack overflow)")
chk("unknown crash family", X.describe_exit(0xC0001234),
    "Windows error 0xC0001234 (crashed)")
chk("unknown non-crash big code", X.describe_exit(0x00012345), "Windows error 0x00012345")
chk("sigkill", X.describe_exit(-9), "signal 9 (killed, often because memory ran out)")
chk("no long decimal anywhere", "3221225477" in X.describe_exit(3221225477), False)

print("--- crashed() ---")
chk("0..255 are not crashes", [X.crashed(c) for c in (0, 1, 255)], [False] * 3)
chk("big and signal are", [X.crashed(c) for c in (3221225477, -11)], [True, True])

print("--- callers use it ---")
import ls_parallel as P                                         # noqa: E402
chk("ls_parallel.exit_text", P.exit_text(3221225477), "0xC0000005, crashed: memory access violation")
import supervise as SV                                          # noqa: E402


class _Run:
    words = ["reading LS53_1a"]


tail = SV._tail(_Run(), 3221225477)
chk("supervise tail: hex and words",
    ("0xC0000005" in tail, "access violation" in tail, "3221225477" in tail), (True, True, False))
chk("supervise tail keeps the last line", "reading LS53_1a" in tail, True)
chk("supervise tail: small codes unchanged", "status 3" in SV._tail(_Run(), 3), True)

print()
if FAILS:
    print(f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1)
print("all passed")
