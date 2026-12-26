"""Entry point: `python -m app` from the repo root, or run_app.bat / the .exe.

Two things this file exists to get right.

**Where the repo is.** Running from source, it is the folder above this one.
Frozen, `__file__` points inside the bundle, so the repo would resolve to a
directory inside `_internal` and config.json would never be found. Frozen builds
therefore take the folder holding the .exe as the place config lives - which is
also where the user can see and edit it - while the stage scripts come from the
bundle.

**Saying so when it dies.** A windowed PyInstaller build has no console: an
unhandled exception kills it with no message, no dialog, and no exit code worth
reading. Anything that escapes is written to a crash log and shown in a message
box, because "it just closes" is not something anyone can act on. The log is
per-user (%LOCALAPPDATA%\\The Great IHC Leap Forward\\logs on Windows) rather than
beside the executable: an install under Program Files is read-only to the person
running it, and a log that cannot be written is no log at all.
"""

import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
FROZEN = getattr(sys, "frozen", False)

if FROZEN:
    REPO = os.path.dirname(os.path.abspath(sys.executable))
    SCRIPTS = os.path.join(getattr(sys, "_MEIPASS", HERE), "scripts")
else:
    REPO = os.path.dirname(HERE)
    SCRIPTS = os.path.join(REPO, "scripts")

if HERE not in sys.path:
    sys.path.insert(0, HERE)
# The app reads the same config module the stages do, rather than a second
# opinion about where settings live. Runner puts this on the path only while it
# loads a stage; the app itself needs it for the whole session.
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

# Where the crash log goes is its own module so the window's Help > Open the
# log folder opens the very folder this writes to.
from crash_log import APP_NAME, CRASH_LOG_NAME, crash_log_path   # noqa: E402,F401

SELFTEST_LOG = os.path.join(REPO, "lsapp-selftest.log")


def _keep_report(exc, kind):
    """Keep a problem report for `exc` (app/problem_report.py); never raises.

    The study's folders are read from LS_CONFIG only to judge what kind of
    storage they are on and to check nothing of them got into the report."""
    try:
        if exc is None:
            return None
        import problem_report as PRP
        import report_queue as RQ
        ctx = PRP.context_from_config(os.environ.get("LS_CONFIG", ""))
        return RQ.save(PRP.from_exception(exc, kind=kind, context=ctx))
    except Exception:                                       # noqa: BLE001
        return None


def _log_text(text):
    """Append `text` to the crash log and echo it to stderr; the log's path or None."""
    log = None
    try:
        log = crash_log_path()
        if log is not None:
            with open(log, "a", encoding="utf-8") as fh:
                fh.write(text + "\n")
    except Exception:                                       # noqa: BLE001
        log = None
    try:
        if sys.stderr is not None:
            sys.stderr.write(text)
    except Exception:                                       # noqa: BLE001
        pass
    return log


def _format(exc_type, exc, tb):
    try:
        return "".join(traceback.format_exception(exc_type, exc, tb))
    except Exception:                                       # noqa: BLE001
        return f"{getattr(exc_type, '__name__', exc_type)}: {exc}\n"


def _report(exc_type, exc, tb):
    # This is sys.excepthook: an exception raised in here replaces the one being
    # reported, so every step is allowed to fail on its own.
    text = _format(exc_type, exc, tb)
    log = _log_text(text)
    _keep_report(exc, "python_exception")
    # Not under --self-test: a modal dialog with nobody to dismiss it turns a
    # crash into a hang, which is strictly worse than the silent exit this
    # reporter exists to replace.
    if "--self-test" in sys.argv:
        return
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        if QApplication.instance():
            QMessageBox.critical(
                None, "The Great IHC Leap Forward stopped",
                f"{exc_type.__name__}: {exc}\n\n"
                + (f"Written to:\n{log}" if log else "No crash log could be written."))
    except Exception:                                       # noqa: BLE001
        pass


def _thread_report(args):
    """threading.excepthook: a worker thread's exception, which otherwise
    vanishes in a windowed build. Logged and kept as a report; no dialog,
    since the app is still running."""
    try:
        if issubclass(args.exc_type, SystemExit):
            return
        name = getattr(args.thread, "name", "a thread")
        _log_text(f"In {name}:\n" + _format(args.exc_type, args.exc_value, args.exc_traceback))
        _keep_report(args.exc_value, "thread_exception")
    except Exception:                                       # noqa: BLE001
        pass


def _unraisable_report(unraisable):
    """sys.unraisablehook: an exception Python could not raise (in __del__, a
    callback). Logged, with no dialog and no report."""
    try:
        where = unraisable.err_msg or "Exception ignored"
        # Logged only, no report: Qt objects deleted at shutdown raise these
        # by the dozen, and none of them is something a person did.
        _log_text(f"{where}:\n" + _format(unraisable.exc_type, unraisable.exc_value,
                                          unraisable.exc_traceback))
    except Exception:                                       # noqa: BLE001
        pass


def install_hooks():
    """Every way a Python exception can end up unseen leads to the crash log and a report."""
    import threading
    sys.excepthook = _report
    threading.excepthook = _thread_report
    sys.unraisablehook = _unraisable_report


def _start_fault_log():
    """The window process: report a native crash left by an earlier run, then
    have faulthandler write this run's frames should it die the same way."""
    if "--self-test" in sys.argv:
        return
    try:
        import fault_log
        import problem_report as PRP
        fault_log.collect(PRP.context_from_config(os.environ.get("LS_CONFIG", "")))
        fault_log.enable()
    except Exception:                                       # noqa: BLE001
        pass


def main():
    install_hooks()
    # No window, so no Qt: it runs where there is no display.
    if any(a in sys.argv for a in ("--run", "--stage", "--list", "--help", "-h")):
        import headless
        return headless.main(sys.argv)
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError as e:
        # A bare traceback here is the least useful thing this can print: the
        # cause is almost always the interpreter rather than a broken install,
        # and the traceback says nothing about which one is running. Name it,
        # and name the fix. run_app.bat now prefers work\\appenv for the same
        # reason; this is what someone running `python -m app` by hand sees.
        sys.stderr.write(
            f"\nPySide6 is not installed in this interpreter.\n"
            f"  running: {sys.executable}\n"
            f"  version: {sys.version.split()[0]}\n\n"
            f"work\\appenv is the interpreter that has it - the same 3.13 venv "
            f"build_app.bat sets up. (It is 3.13 rather than 3.14 "
            f"because pylibCZIrw, which the overview stage needs, publishes no "
            f"cp314 wheel.)\n\n"
            f"Use it:\n"
            f"  run_app.bat\n"
            f"or build it:\n"
            f"  build_app.bat\n"
            f"or install into this one:\n"
            f"  pip install -r requirements.txt\n\n")
        _report(type(e), e, e.__traceback__)
        return 1

    if "--check-install" in sys.argv:
        return _check_install()

    if _recover_interrupted_update():
        return 0

    if not FROZEN:
        try:                    # an in-app update never ran the installer that carries ihc.cmd
            import update_apply
            update_apply.ensure_console_launcher(REPO)
        except Exception:       # noqa: BLE001 - never blocks start
            pass

    _start_fault_log()
    _mac_menu_name("The Great IHC Leap Forward")
    _windows_app_id()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    # Before any window exists, so the study picker is drawn light too.
    import theme
    theme.apply(app)

    try:
        from study_picker import ensure_study
        study = ensure_study(REPO)
        if study is None:
            return 0                       # the user backed out of the picker

        # Everything below - the window, the runner, every stage - reads this
        # one answer, so it is settled here and nowhere else.
        os.environ["LS_CONFIG"] = study

        from main_window import MainWindow
        w = MainWindow(REPO, scripts_dir=SCRIPTS, config_path=study)
        w.show()

        if "--self-test" in sys.argv:
            return _self_test(app, w)

        # Once the window is up: say how the last update went, then ask GitHub
        # (in the background, silently if offline) whether there is a newer one.
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, w.updater.report_last_result)
        QTimer.singleShot(1500, w.updater.check_in_background)
        # The very first start offers the tutorial, once.
        QTimer.singleShot(800, w._offer_tutorial_once)
        # Problem reports: a button if any wait unseen; the ones the person
        # agreed to send that did not go last time are sent in the background.
        QTimer.singleShot(2500, w.notice_problem_reports)
        QTimer.singleShot(3000, w.send_reports_in_background)

        return app.exec()
    except BaseException as e:                              # noqa: BLE001
        _report(type(e), e, e.__traceback__)
        return 1


def _recover_interrupted_update():
    """Put back the version an interrupted update left half swapped. True: a fresh start was launched.

    The bundled runtime's sitecustomize.py does this before the app is imported, but only
    when `app` itself is missing (the one case this code cannot reach: it never runs, and
    on a runtime older than that sitecustomize only the installer helps). Every other
    half-swapped state is put right here, once per start, before the app runs on it.
    When the part put back is `app`, this process was started from the code just moved
    away and the rest of its imports would come from the old one: it starts the app
    again and steps aside rather than run on a mixture.
    """
    if FROZEN or not os.path.exists(os.path.join(REPO, "updates")):
        return False
    try:
        import update_apply
    except Exception:                                       # noqa: BLE001
        return False
    try:
        _text, moved = update_apply.recover(REPO)           # logs its own failures; never blocks start
    except Exception as e:                                  # noqa: BLE001
        update_apply._log(REPO, f"recovery at start-up could not run: {e!r}")
        return False
    if "app" not in moved:
        return False
    import subprocess
    subprocess.Popen([sys.executable, "-m", "app", *sys.argv[1:]], cwd=REPO)
    return True


def _mac_menu_name(name):
    """Show `name` rather than "python3" as the menu-bar title on macOS.

    The Mac app starts its bundled interpreter, which is not itself an app
    bundle, so macOS falls back to the process name. Setting CFBundleName on
    the interpreter's own bundle info before Qt starts is the usual fix. Uses
    the Objective-C runtime through ctypes rather than adding PyObjC for one
    line, and is skipped (never fatal) when anything is not as expected.
    """
    if sys.platform != "darwin":
        return
    try:
        import ctypes
        import ctypes.util
        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        ctypes.cdll.LoadLibrary(ctypes.util.find_library("Foundation"))
        objc.objc_getClass.restype = objc.sel_registerName.restype = ctypes.c_void_p
        objc.objc_getClass.argtypes = objc.sel_registerName.argtypes = [ctypes.c_char_p]
        cls, sel = objc.objc_getClass, objc.sel_registerName
        # objc_msgSend must be called through a prototype matching each
        # message on Apple Silicon, so one per shape.
        addr = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value
        vp = ctypes.c_void_p
        send = ctypes.CFUNCTYPE(vp, vp, vp)(addr)
        send_s = ctypes.CFUNCTYPE(vp, vp, vp, ctypes.c_char_p)(addr)
        send_b = ctypes.CFUNCTYPE(ctypes.c_bool, vp, vp, vp)(addr)
        send_pp = ctypes.CFUNCTYPE(None, vp, vp, vp, vp)(addr)
        info = send(send(cls(b"NSBundle"), sel(b"mainBundle")), sel(b"infoDictionary"))
        # An immutable dictionary would raise an Objective-C exception, which
        # Python cannot catch: check before writing.
        if not info or not send_b(info, sel(b"isKindOfClass:"), cls(b"NSMutableDictionary")):
            return

        def ns(text):
            return send_s(cls(b"NSString"), sel(b"stringWithUTF8String:"), text.encode())

        send_pp(info, sel(b"setObject:forKey:"), ns(name), ns("CFBundleName"))
    except Exception:                                       # noqa: BLE001
        pass


# Shared with the Start menu and desktop shortcuts (packaging/windows/installer.iss).
WINDOWS_APP_ID = "mbel-tech.TheGreatIHCLeapForward"


def _windows_app_id():
    """Show the app's own logo on the Windows taskbar, not pythonw's.

    Windows groups a window under the executable that made it, which here is
    the bundled pythonw.exe, so the taskbar would show the Python logo. An
    explicit app id makes the window its own taskbar entry, drawn with the
    window icon. Never fatal.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(WINDOWS_APP_ID)
    except Exception:                                       # noqa: BLE001
        pass


def _check_install():
    """Build the main window offscreen on a throwaway study, close it, print ok.

    update_apply.py runs this on freshly swapped-in code and undoes the update
    when it fails, so a release whose window cannot even be built never becomes
    the copy someone starts (from which Help > Undo would be out of reach). The
    study, settings folder and output all live in a temporary folder that is
    deleted afterwards: the person's own studies are never opened.
    """
    import json
    import shutil
    import tempfile
    tmp = tempfile.mkdtemp(prefix="lsapp-check-")
    # Caught here rather than by _report: its message box, on an offscreen
    # application nobody can see, would hang the check until it timed out.
    try:
        os.environ["LS_HOME"] = os.path.join(tmp, "home")
        with open(os.path.join(REPO, "config.example.json"), encoding="utf-8") as fh:
            cfg = json.load(fh)
        cfg["out_root"] = os.path.join(tmp, "out")
        cfg["source_dir"] = os.path.join(tmp, "slides")
        study = os.path.join(tmp, "study.json")
        with open(study, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh)
        os.environ["LS_CONFIG"] = study

        from PySide6.QtWidgets import QApplication
        app = QApplication([sys.argv[0], "-platform", "offscreen"])
        import update_ui                                    # noqa: F401
        from main_window import MainWindow
        w = MainWindow(REPO, scripts_dir=SCRIPTS, config_path=study)
        w.server.stop()
        w.deleteLater()
        app.processEvents()
    except BaseException:                                   # noqa: BLE001
        traceback.print_exc()
        return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("ok (window built)")
    return 0


def _self_test(app, w):
    """Load a curator, report whether it rendered, exit.

    A frozen build cannot be clicked through from a script, and the window
    appearing proves nothing about QtWebEngine - the helper process, its
    resources and the local server are all still untested at that point. This is
    how a build is checked on a machine nobody is sitting at, including a
    colleague's after they download it.
    """
    from PySide6.QtCore import QTimer
    import stages as S

    results = {}
    target = next((st for st in S.STAGES if st.curator), None)

    def finish():
        # A windowed build has sys.stdout = None, so print() raises here - and
        # because finish() is what calls app.exit(), that exception hung the
        # whole run, watchdog included. The results go to a file as well as the
        # console, and nothing in reporting is allowed to stop the exit.
        lines = [f"  {'PASS' if ok else 'FAIL'}  {name}"
                 for name, ok in results.items()]
        code = 0 if results and all(results.values()) else 1
        lines.append(f"  self-test {'PASSED' if code == 0 else 'FAILED'}")
        try:
            with open(SELFTEST_LOG, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
        except OSError:
            pass
        try:
            if sys.stdout is not None:
                sys.stdout.write("\n".join(lines) + "\n")
                sys.stdout.flush()
        except Exception:                                   # noqa: BLE001
            pass
        app.exit(code)

    results["window"] = w.isVisible()
    results["local server"] = bool(w.server.port)
    results["steps listed"] = w.nav.count() >= 6

    if target is None:
        results["curator"] = False
        QTimer.singleShot(0, finish)
        return app.exec()

    def loaded(ok):
        results["annotation page renders (" + target.curator + ")"] = bool(ok)
        QTimer.singleShot(300, finish)

    w.curator.view.loadFinished.connect(loaded)
    w.curator.show_page(target.curator, target.title)
    QTimer.singleShot(45000, finish)          # never hang a CI-style run
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
