# Crash capture (PR 1 of 4) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn crashes and bugs into private, allow-listed problem reports saved on the user's computer, with a Help-menu page to look at them and save them to a file. Nothing is sent.

**Architecture:** A pure builder module (`app/problem_report.py`) makes report dicts from a live exception or a faulthandler dump, using only allow-listed fields, and checks them for leaks. A small queue module (`app/report_queue.py`) stores them as JSON in the per-user log folder, deduplicated by fingerprint. Hooks in `__main__`, `runner` and `supervise` feed it; a dialog in the Help menu shows it.

**Tech Stack:** Python 3.13, PySide6, stdlib `faulthandler`, `traceback`, `importlib.metadata`.

**Spec:** `docs/superpowers/specs/2026-12-14-crash-reporting-design.md`

## Global Constraints

- Never in a report: file or slide names, subject IDs, user name, absolute paths, exception message text (only its shape).
- Nothing writes into a study folder or study config; studies already started behave exactly as before.
- No modal dialog under `--self-test`, `--child`, headless `--run/--stage`.
- Reports live in `<crash log folder>/reports/`; `LS_REPORTS_DIR` overrides (tests), `LS_REPORTS_DIR=off` disables.
- Queue: at most 20 reports, expire after 30 days, same fingerprint updates `count`/`updated` instead of adding a file.
- Frames are repo-relative (`app/x.py`, `scripts/x.py`), `site-packages/<rest>`, `stdlib/<rest>` or `<external>`.
- Fingerprint: first 12 hex of sha256 over kind-independent parts: exception type + innermost 5 in-app frames as `file:function` (no line numbers, no version); native: stage id + exit code + innermost in-app frame.
- Message shape: quoted strings `<str>`, paths `<path:.ext>`, numbers `<n>`, tokens mixing letters and digits `<id>`; at most 300 characters.

## Review Focus

- A stage that *refuses* work (return 1 / SystemExit with a message) is not a bug: no report. Test in Task 3.
- A child that dies while the drive is unplugged is relaunched and not reported; only an abnormal death with the drive present, or the final give-up, is. Test in Task 3.
- An exception message carrying an unquoted ID (`no section AB12_3c here`) keeps no ID. Test in Task 1.
- The test suites must never write reports into the developer's real per-user folder. `tests/_fixture.py` sets `LS_REPORTS_DIR` to a temp folder; Task 2 test checks the override.
- A faulthandler file left by a clean exit (empty) never produces a report. Test in Task 4.

---

### Task 1: Report builder and leak guard

**Files:** Create `app/problem_report.py`; Test `tests/test_problem_report.py`

**Produces:**
- `KINDS = ("python_exception", "thread_exception", "native_crash", "stage_failure")`, `SCHEMA = 1`
- `from_exception(exc: BaseException, *, kind: str, stage: str|None=None, context: dict|None=None) -> dict`
- `from_fault_dump(lines: list[str], *, rc: int|None=None, stage: str|None=None, gave_up: bool=False, context: dict|None=None) -> dict`
- `shape_message(text: str) -> str`, `relative_frame(filename: str) -> str`, `fingerprint(report: dict) -> str`
- `context_from_config(path: str) -> dict` (`{"source_dir", "out_root"}` read from the study JSON, never raises)
- `storage_class(path: str|None) -> str` in `local|onedrive|network|removable|unknown`
- `forbidden_tokens(context: dict) -> list[str]`, `find_leaks(report: dict, context: dict|None=None) -> list[str]` (plain reasons, empty = clean)

Report dict keys: `schema, kind, stage, created, updated, count, app{version, build}, system{os, os_version, arch, python, packages{}}, machine{ram, free_disk, slides_on, output_on}, error{type, message_shape, causes[]}, frames[{file, line, function}], native{exit_code, exit_text, fatal, gave_up}, fingerprint, consented`.

- [ ] Tests: frames from a raised exception are repo-relative and in-app frames come first in the fingerprint; `shape_message("no section AB12_3c in 'x.czi' at 12")` == `"no section <id> in <str> at <n>"`; a path `C:\Users\x\a.czi` -> `<path:.czi>`; `from_fault_dump` on a sample Windows and Linux dump gives `fatal="access violation"`/`"Segmentation fault"`, frames, `exit_text` from `describe_exit`; `find_leaks` flags a slide stem from a temp `source_dir`, the user name, a home path and `.czi`, and is empty for a normal report; fingerprint stable across line-number changes.
- [ ] Implement; run `python tests/test_problem_report.py`; commit.

### Task 2: Report queue

**Files:** Create `app/report_queue.py`; Modify `tests/_fixture.py`; Test `tests/test_report_queue.py`

**Produces:** `reports_dir() -> str|None`, `save(report: dict) -> str|None` (never raises), `pending() -> list[tuple[str, dict]]` (newest first, expired pruned), `find(stage: str, since: float) -> str|None`, `remove(path) -> None`, `save_copy(path: str, dest: str, context: dict|None=None) -> list[str]` (refuses with leak reasons).

- [ ] Tests: dedup bumps `count`; 21st report drops the oldest; 31-day-old file pruned; `LS_REPORTS_DIR=off` saves nothing; `save_copy` refuses a leaking report; `find` matches stage + `updated >= since`.
- [ ] Implement; `_fixture.py` sets `LS_REPORTS_DIR` to a temp folder at import; run; commit.

### Task 3: Stage hooks (in-process, child Python, child native)

**Files:** Modify `app/runner.py`, `app/supervise.py`; Test `tests/test_crash_capture_stages.py`

- `StageResult.report: str|None = None` (new attribute, default None; constructor signature unchanged except an added `report=None` kwarg).
- `Runner.__init__` keeps `self.report_context = problem_report.context_from_config(config_path)`.
- `Runner._run` `except BaseException` branch (not stop / KeyboardInterrupt): `from_exception(e, kind="stage_failure", stage=stage.sid)` -> `report_queue.save`, path on the result. SystemExit and non-zero returns: untouched.
- `supervise.run_child(..., on_crash=None)`: child env gets `PYTHONFAULTHANDLER=1`; `_Run` keeps the last 300 raw lines (`recent`); `on_crash(rc, recent, gave_up)` is called on an abnormal exit with the drive present and on the give-up; never on stops, Ctrl+C or relaunches. Return value unchanged.
- `Runner._run_child`: passes an `on_crash` that saves `from_fault_dump(...)`; after a failure with no native report, `report_queue.find(stage.sid, t0)` picks up the child's own Python report.
- [ ] Tests: in-process stage raising -> report saved, kind stage_failure, stage id set; stage returning 1 -> no report; `run_child` with a child that segfaults (`faulthandler._sigsegv()`) and drive present -> `on_crash` called once with fault lines; child exiting 1 -> not called; a crash with `DR.reachable` False then True -> relaunch, `on_crash` not called for that death.
- [ ] Implement; run this test plus `tests/test_supervise*.py` and `tests/test_runner*.py`; commit.

### Task 4: App process hooks

**Files:** Modify `app/__main__.py`, `app/crash_log.py`; Test `tests/test_crash_capture_app.py`

- `crash_log.fault_log_path(pid=None) -> str|None` (`lsapp-fault-<pid>.log` beside the crash log).
- `__main__`: `_report` also saves a `python_exception` report. `install_hooks()` sets `threading.excepthook` and `sys.unraisablehook` to write the crash log and save a `thread_exception` report (no message box). GUI path: `collect_fault_logs()` turns any other non-empty `lsapp-fault-*.log` into a `native_crash` report and deletes it (empty ones older than 7 days deleted), then `faulthandler.enable(file=...)` on this pid's file, removed by `atexit` on a clean exit. Child mode (`--child`) gets its faulthandler from `PYTHONFAULTHANDLER`, unchanged.
- [ ] Tests: a thread exception produces one report and no dialog; a non-empty leftover fault file becomes a native report and is deleted; an empty one does not; `install_hooks` is idempotent.
- [ ] Implement; run; commit.

### Task 5: Help > Problem reports

**Files:** Create `app/report_dialog.py`; Modify `app/main_window.py`; Test `tests/test_report_dialog.py`

- Help menu item "Problem reports..." (with count when any). Dialog: list (date, kind, stage, count), read-only JSON preview of the selected report, buttons "Save to file...", "Delete", "Close", and the line: "These reports stay on this computer. They hold no file names, slide names or folder paths."
- On start, if pending reports exist that were created since the last start, a status-bar message for 15 s: "The app saved a problem report. Help > Problem reports".
- [ ] Tests (offscreen): dialog lists two saved reports, preview equals the JSON, Save writes the file, a leaking report shows the reasons and writes nothing.
- [ ] Implement; run; run the whole suite once (`bash tests/run.sh`); commit; push; open draft PR.
