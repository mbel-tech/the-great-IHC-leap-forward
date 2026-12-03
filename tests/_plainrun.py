"""Run a pytest-style suite as a plain script, without pytest.

Not a test. tests/run.sh (and CI) runs every tests/test_*.py with plain
`python`, and pytest is not installed there. A suite written as `test_*`
functions with bare asserts imports what it needs from here when pytest is
absent and ends with

    if __name__ == "__main__":
        _plainrun.main(globals())

which calls each test in file order and prints "ALL PASS" or "N FAILED", the
way the other suites report. The same file still runs under pytest.

Arguments a test may ask for, by name: `tmp_path` (a fresh pathlib folder),
`capsys` (`.readouterr().out` is what was printed since the last read), and
any `X` the suite provides as a plain generator or function `_make_X`.
"""

import contextlib
import inspect
import io
import math
import pathlib
import shutil
import sys
import tempfile
import traceback


class _Approx:
    def __init__(self, expected, rel=None, abs=None):
        self.expected, self.rel, self.abs = expected, rel, abs

    def _close(self, a, b):
        tol = max(self.abs if self.abs is not None else 1e-12,
                  (self.rel if self.rel is not None else 1e-6) * abs(b))
        return math.isclose(float(a), float(b), rel_tol=0, abs_tol=tol)

    def __eq__(self, other):
        exp = self.expected
        if isinstance(exp, (list, tuple)):
            other = list(other)
            return len(other) == len(exp) and all(self._close(a, b) for a, b in zip(other, exp))
        return self._close(other, exp)

    def __repr__(self):
        return "approx(%r)" % (self.expected,)


def approx(expected, rel=None, abs=None):
    return _Approx(expected, rel=rel, abs=abs)


@contextlib.contextmanager
def raises(exc):
    try:
        yield
    except exc:
        return
    raise AssertionError("did not raise %s" % exc.__name__)


class Skipped(Exception):
    pass


def importorskip(name):
    try:
        return __import__(name)
    except ImportError:
        raise Skipped("%s not installed" % name)


def fixture(fn=None, **_kw):
    return fn if fn is not None else (lambda f: f)


class _Capsys:
    def __init__(self):
        self.buf = io.StringIO()

    def readouterr(self):
        out = self.buf.getvalue()
        self.buf.seek(0)
        self.buf.truncate()
        return type("Captured", (), {"out": out, "err": ""})()


def main(ns):
    tests = [(n, f) for n, f in ns.items() if n.startswith("test_") and callable(f)]
    failed = skipped = 0
    for name, fn in tests:
        stack = contextlib.ExitStack()
        cap = None
        kwargs = {}
        try:
            for p in inspect.signature(fn).parameters:
                if p == "tmp_path":
                    d = tempfile.mkdtemp()
                    stack.callback(shutil.rmtree, d, True)
                    kwargs[p] = pathlib.Path(d)
                elif p == "capsys":
                    cap = kwargs[p] = _Capsys()
                elif "_make_" + p in ns:
                    made = ns["_make_" + p]()
                    if inspect.isgenerator(made):
                        kwargs[p] = next(made)
                        stack.callback(lambda g=made: next(g, None))
                    else:
                        kwargs[p] = made
                else:
                    raise RuntimeError("no fixture %r" % p)
            with stack:
                if cap is not None:
                    with contextlib.redirect_stdout(cap.buf):
                        fn(**kwargs)
                else:
                    fn(**kwargs)
            print("PASS", name)
        except Skipped as e:
            skipped += 1
            print("SKIP", name, e)
        except Exception:                               # noqa: BLE001
            failed += 1
            print("FAIL", name)
            traceback.print_exc()
    print()
    if failed:
        print("%d FAILED" % failed)
        sys.exit(1)
    print("ALL PASS" + (" (%d skipped)" % skipped if skipped else ""))
