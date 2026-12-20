# The Great IHC Leap Forward: notes for Claude

A PySide6 desktop app (`app/`) that runs numbered stage scripts (`scripts/NN*_*.py`)
over Zeiss CZI slide scans: prepare pictures, curate atlas ROIs by hand, detect and
count nuclei, export results. Users are lab scientists on Windows and macOS.

Read `REVIEW.md` before changing code. It holds the rules a change is reviewed
against (resolution, failures that look like failures, curation never overwritten,
joins and units, config-driven stages, Windows first, blinding). They are not
repeated here.

## Commands
- All suites: `bash tests/run.sh` (CI runs `PY=python bash tests/run.sh`). The last
  line is `ALL SUITES PASS (...)` or `SUITE FAILURES (...)`; `ALL SUITES PASS - BUT`
  means some curator page suites were skipped or not run. Say so when reporting.
- One suite: `python tests/test_<name>.py` (plain scripts, not pytest). Suites name
  their own study through `tests/_fixture.py`, never the operator's.
- Run the app from a clone: `python -m app`.

## Where things are
- `app/workflow.py` screens, words and options; `app/stages.py` run order and
  outputs; `app/runner.py` runs stages in-process.
- `scripts/ls_*.py` shared helpers: `ls_config` (study config, read via `LS_CONFIG`),
  `ls_io.atomic_write_csv`, `ls_jsonio.write_json_atomic`, `ls_paths`.
- `scripts/04l_roi_curator.py` generates the ROI curator page; most of it is
  JavaScript in a Python string, tested by the `*.test.js` page suites.
- `atlas/` bundled atlas plates. The salmon atlas credits Marco A. Vindas; keep it.
- `docs/guides/` user, technical, command-line and UI design guides.
- `packaging/` Windows installer and macOS app builds (`.github/workflows/`).

## Conventions
- Existing studies must keep working after any change: old configs, curation files
  and exports still open and give the same numbers. Keep stage ids, output file
  names and `ls_` module names even where they look dated.
- Examples, tests and docs use made-up names (`AN<number>`, "Demo study"), never a
  real study's animal IDs, slide names, folders or people.
  `tests/test_no_study_mentions.py` fails the build on the known patterns.
- Changed on-screen words or steps: update `docs/guides/user-guide.md` in the same
  pull request.
- Plans and specs go outside the repo, not in `docs/superpowers/`.
- Write outputs to a temp file and replace, so a crash never leaves a file that
  looks complete.

## Gotchas
- On PCNA slides use the green channel only: the PCNA stain masks DAPI.
- A study's built `roi_curator.html` keeps its old template until the user presses
  Build page; new curator features need that rebuild.
- The repo was renamed from `ls-ihc-pipeline`; the old name still redirects.
