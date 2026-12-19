# Remove unused bundle parts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stop bundling R (Windows) and itk-elastix (both platforms) in the installers.

**Architecture:** Requirements and packaging files only; one repo test pins the result. No app or stage code changes except 04e's install hint.

**Tech Stack:** pip requirements, PowerShell build, Inno Setup, bash build, Python chk-style tests run by `tests/run.sh`.

**Spec:** `docs/superpowers/specs/2026-12-16-remove-unused-bundle-parts-design.md`

## Global Constraints

- Every app stage, started study, curation, config and export unchanged.
- First release after this is an installer release (runtime fingerprint changes).

## Review Focus

- Upgrade install over v2.16 on Windows: the old `{app}\R` folder must be removed (InstallDelete), else no disk is freed.
- Someone running 04e from source without itk: clean message naming `requirements-registration.txt`, no traceback.
- A stage or app module importing itk or calling Rscript at import time would break the bundle: test scans `app/` and stage scripts.
- Lock file drift: a lock still listing itk would not install it (constraints only) but would mislead; test asserts no itk/R lines.
- Mac build: removing the itk pin must not change other pins.

---

### Task 1: Pin the slim bundle in a test

**Files:** Create `tests/test_bundle_slim.py`

- [ ] Write chk-style checks: `requirements.txt` has no `itk`; `requirements-registration.txt` has `itk-elastix>=0.25`; `bundle-lock.txt` has no line starting `itk` or `R==`; `installer.iss` `[InstallDelete]` and `[UninstallDelete]` name `{app}\R`; `build.ps1` has `[switch]$WithR` and no `$NoR`; `smoke_test.py` has no `import itk`; `macos/constraints.txt` has no `itk`; 04e's ImportError message contains `requirements-registration.txt`; no file in `app/` and no script named in `app/stages.py` STAGES contains `import itk`.
- [ ] Run `python tests/test_bundle_slim.py`; expect FAILs.

### Task 2: Move elastix out of the bundle

**Files:** Modify `requirements.txt`, create `requirements-registration.txt`, modify `packaging/windows/bundle-lock.txt`, `packaging/macos/constraints.txt`, `packaging/windows/smoke_test.py`, `scripts/04e_register_elastix.py`.

- [ ] Make the edits the spec lists; run the Task 1 test for the elastix checks.

### Task 3: Build without R by default

**Files:** Modify `packaging/windows/build.ps1`, `installer.iss`, `bundle-lock.txt`.

- [ ] `-NoR` -> `-WithR` (opt-in), drop `R==` from the lock, add `{app}\R` to InstallDelete and UninstallDelete.
- [ ] Run `python tests/test_bundle_slim.py`; expect all ok.

### Task 4: Docs, full suite, PR

- [ ] Update `packaging/windows/README.md`, `packaging/macos/README.md`, `docs/guides/technical-guide.md` (R and elastix sections).
- [ ] Run `PY=python bash tests/run.sh`; expect no new failures.
- [ ] Commit, push, draft PR; check the Windows and Mac package workflows' size tables.
