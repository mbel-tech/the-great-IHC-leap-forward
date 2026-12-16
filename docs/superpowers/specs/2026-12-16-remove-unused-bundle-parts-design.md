# Remove unused parts from the installers: design

Date: 2026-12-16. Approved by the project owner on 2026-12-16 (decision cards).

## Intent

The installed app is 4.0 GB on Windows (Setup 988 MB) and 4.4 GB on macOS
(dmg 1.4 GB). The owner wants it less bulky. Two bundled parts are never run by
the app, so they can go without changing anything a study does.

## Measured (v2.16 CI build, Windows size table)

| Part | Size | Used by |
|---|---|---|
| itk / itk-elastix | 786 MB | only `scripts/04e_register_elastix.py`, which is not an app stage (`app/stages.py` NOT_LISTED: "QC only - nothing downstream reads it") |
| R + figure packages (Windows only) | 341 MB | only 06e figures, switched off since 2026-10-15 (`app/stages.py` `R_FIGURES = False`) |

## Approaches considered

1. **Remove unused parts only (chosen).** Drop R and elastix from the bundles.
2. Also make each atlas a one-time in-app download (~250 MB more).
3. Also make cell detection (StarDist + TensorFlow, ~1.3 GB) an in-app download.

The owner chose 1: the biggest saving with no new download machinery and no
change for started studies. 2 and 3 stay possible later (see the review notes in
the thread; the atlas editing code is ~120 KB and not worth splitting).

## Design

- **R:** `packaging/windows/build.ps1` builds without R by default; `-WithR`
  (replacing `-NoR`) puts it back. `R==` leaves `bundle-lock.txt`.
  `installer.iss` deletes `{app}\R` on install (an upgrade over an older
  version gives the space back) and on uninstall. `sitecustomize.py` keeps its
  "use the bundled R when present" lines; 06e already finds an R the user
  installs (RSCRIPT, PATH, Program Files).
- **elastix:** `itk-elastix` moves from `requirements.txt` to a new
  `requirements-registration.txt`. Both build scripts install from
  `requirements.txt`, so neither bundle carries it. `bundle-lock.txt` loses the
  itk lines; `packaging/macos/constraints.txt` loses its itk pin. 04e already
  refuses cleanly without itk; its message names the new file.
- **Build checks:** `smoke_test.py` no longer imports itk or checks elastix.
- **Docs:** packaging READMEs and the technical guide say R and elastix are not
  bundled and how to get them.

## Constraints

- Every app stage, started study, curation, config and export is unchanged.
- The runtime fingerprint changes, so the first release after this is an
  installer release (new Setup / dmg); code-only updates resume after it.

## Verification

- Repo tests: requirements files, lock, installer script and smoke test say
  what the design says (`tests/test_bundle_slim.py`).
- No app stage or app module imports itk or calls Rscript.
- Full test suite green; Windows and Mac package workflows green on the PR,
  with the size table showing no `itk` and no `R`.

## Left to the builder

Wording of messages and docs.
