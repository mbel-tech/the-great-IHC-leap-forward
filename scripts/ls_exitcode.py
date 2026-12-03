"""Process exit codes as people can read them.

A step that ends normally exits 0..255 and that number is short and fine. A
step that crashes on Windows exits with an NTSTATUS code instead, and Python
reports it as a 10-digit decimal: 0xC0000005 (access violation) reaches the
user as 3221225477, and a signed reader shows -1073741819. Neither means
anything to the person running the app, so every place that names an exit
code goes through `describe_exit` here:

    describe_exit(3)           -> "status 3"
    describe_exit(3221225477)  -> "Windows error 0xC0000005 (crashed: memory access violation)"
    describe_exit(-9)          -> "signal 9 (killed, often because memory ran out)"

`exit_text` is the bare short form ("3", "0xC0000005") for tight log lines.
Stdlib only, Qt-free: the app and the stage scripts both import it.
"""

import signal

# The Windows crash codes a step can realistically die with, in plain words.
NTSTATUS = {
    0xC0000005: "crashed: memory access violation",
    0xC000001D: "crashed: illegal CPU instruction",
    0xC0000017: "ran out of memory",
    0xC000009A: "ran out of memory (system resources)",
    0xC0000094: "crashed: integer division by zero",
    0xC00000FD: "crashed: stack overflow",
    0xC0000135: "could not start: a required DLL is missing",
    0xC0000139: "could not start: a DLL is the wrong version",
    0xC0000142: "could not start: a DLL failed to initialise",
    0xC000013A: "stopped with Ctrl+C or by closing its window",
    0xC0000374: "crashed: heap memory corrupted",
    0xC0000409: "crashed: a library aborted on a fatal error",
    0xC0000420: "crashed: an internal assertion failed",
    0xE06D7363: "crashed: unhandled C++ exception",
    0x40010004: "was ended by another program",
    0xFFFFFFFF: "was ended (exit -1)",
}

SIGNALS = {
    signal.SIGKILL if hasattr(signal, "SIGKILL") else 9: "killed, often because memory ran out",
    signal.SIGSEGV: "crashed: memory access violation",
    signal.SIGABRT: "crashed: a library aborted",
    signal.SIGTERM: "was asked to stop",
    signal.SIGINT: "stopped with Ctrl+C",
}
if hasattr(signal, "SIGBUS"):
    SIGNALS[signal.SIGBUS] = "crashed: bad memory access"


def _is_signal(code):
    """POSIX Popen reports death by signal N as -N."""
    return -64 <= code < 0


def exit_text(code):
    """Short form: '3', '0xC0000005', 'signal 9', or '?' for no code."""
    if code is None:
        return "?"
    if isinstance(code, bool) or not isinstance(code, int):
        return str(code)
    if _is_signal(code):
        return f"signal {-code}"
    if code < 0 or code > 255:
        return f"0x{code & 0xFFFFFFFF:08X}"
    return str(code)


def exit_meaning(code):
    """Plain words for a crash code, or '' when there is nothing to add."""
    if not isinstance(code, int) or isinstance(code, bool):
        return ""
    if _is_signal(code):
        return SIGNALS.get(-code, "")
    if code < 0 or code > 255:
        u = code & 0xFFFFFFFF
        if u in NTSTATUS:
            return NTSTATUS[u]
        if u & 0xC0000000 == 0xC0000000:
            return "crashed"
    return ""


def describe_exit(code):
    """One phrase for a message: 'status 3', 'Windows error 0x... (meaning)'."""
    if code is None:
        return "an unknown status"
    if isinstance(code, bool) or not isinstance(code, int):
        return f"status {code}"
    short = exit_text(code)
    meaning = exit_meaning(code)
    if _is_signal(code):
        head = short
    elif code < 0 or code > 255:
        head = f"Windows error {short}"
    else:
        head = f"status {short}"
    return f"{head} ({meaning})" if meaning else head


def crashed(code):
    """True for a native crash or signal, False for an ordinary exit 0..255."""
    return isinstance(code, int) and not isinstance(code, bool) and not 0 <= code <= 255
