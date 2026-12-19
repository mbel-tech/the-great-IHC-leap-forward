# Windows installer: The Great IHC Leap Forward

`The-Great-IHC-Leap-Forward-Setup-<version>.exe` installs the app for the current user, with no
administrator rights and nothing else to install first: Python, every library
the stages use (including StarDist and TensorFlow for Measure) and StarDist's
model all come inside it. R and itk-elastix are not bundled: the app runs
neither (06e's R figures are switched off; elastix is only for the 04e check
script, see `requirements-registration.txt`).

## Getting it

Download the newest `The-Great-IHC-Leap-Forward-Setup-*.exe` from the repository's Releases page,
run it, and start **The Great IHC Leap Forward** from the Start menu. Installing a newer
one over it upgrades in place. Studies and settings live in
`%USERPROFILE%\.ls-pipeline` and survive upgrades and uninstalling.

## The ihc command

The install folder holds `ihc.cmd`, which runs the app without its window and
keeps the console, so output and exit status reach the prompt:

    ihc --list D:\my-study\output\study.json
    ihc --stage overviews D:\my-study\output\study.json --opt limit=3

Exit status: 0 ran, 1 failed or stopped, 2 refused, 130 Ctrl+C. It is
`runtime\python.exe -m app %*`. The installer has an unticked task, **Add the
ihc command to PATH**, which appends the install folder to the user's own `Path`
(no administrator rights, no duplicates) and takes it out again on uninstall;
open a new terminal after installing. Without it, run `ihc.cmd` by its full
path, or add the install folder to your Path by hand. A copy updated from
inside the app has no installer run behind it: the app writes `ihc.cmd` on its
next start, but putting it on PATH needs the installer task or the manual step. If a slides or output drive drops, a step waits and carries on by itself
when it is back (Ctrl+C stops it).

## Updates from inside the app

An installed copy checks GitHub for a newer release each time it starts (quietly;
offline it just carries on) and from **Help > Check for updates**. When one is
out, a bar under the menu says so.

- **Code-only releases** (app, stage scripts, analysis, atlas) install from
  inside the app: it downloads a small package, closes, swaps the new code in,
  checks that it imports, and starts again. If anything fails the old version
  is put back on its own. **Help > Undo last update** goes back one version.
  The atlas plates (~250 MB) are downloaded only in releases that change them.
- **Releases that change libraries, Python or R** need the installer; the app
  says so and links it.
- Nothing outside the install folder is touched: studies, settings and results
  stay where they are. The updater's own files live in `<install>\updates\`.

How it decides: every release carries `update-<version>.json` beside the
installer. Its `runtime_fingerprint` is a hash of the bundle's
`BUNDLE_VERSIONS.txt` (the pip freeze of the runtime as built, plus the Python
and R versions); the installed copy has its own in `VERSION.json`. Same hash:
code update. Different: installer.

Requirements say `>=`, so two builds normally pick up different library
versions. To let releases share a runtime, `build.ps1` builds against
`packaging/windows/bundle-lock.txt` when it exists (the build log prints the
`BUNDLE_VERSIONS.txt` to copy into it). With no lock, every release is an
installer release. Change the lock only when you mean to move to newer
libraries; that release then goes out as an installer.

Updates come only from published releases (a `v*` tag), never from main
between releases. Copies installed from `v1` predate the updater and need the
next release's installer once.

`packaging/make_update.py` builds the packages; `app/updates.py`,
`app/update_apply.py` and `app/update_ui.py` are the app side.

## Making a release

Push a tag:

    git tag v1.0.0
    git push origin v1.0.0

The `Windows package` workflow builds the bundle, runs `smoke_test.py` and the
app's `--self-test`, builds the installer, installs it silently and tests the
installed copy, then publishes a GitHub Release with the installer and the
in-app update files attached. Tags are numbered (`v1.1`, `v1.2.3`); the app
ignores tags it cannot read as a version.
Run it from the Actions tab (Run workflow) to get an installer as a build
artifact without releasing.

## Building locally

    pwsh packaging\windows\build.ps1            # -> dist\LS-IHC (runnable: "The Great IHC Leap Forward.cmd")
    iscc packaging\windows\installer.iss        # -> dist\The-Great-IHC-Leap-Forward-Setup-0.0.0-dev.exe

`-WithR` bundles R and the figure packages (~340 MB; left out by default
because the app draws no R figures). Downloads are cached in `work\packaging-cache`.

## How it is put together

| Folder in the install | What |
|---|---|
| `runtime\` | python.org embeddable Python 3.13 and its `site-packages` |
| `app\`, `scripts\`, `analysis\` | the repository, unchanged |
| `ihc.cmd`, `The Great IHC Leap Forward.cmd` | the console and window launchers |
| `R\` | only with `-WithR`: R and ggplot2, ggtext, lmerTest, emmeans, multcomp, officer, readxl |
| `keras\` | StarDist `2D_versatile_fluo`, so the first Measure run needs no network |

`runtime\sitecustomize.py` points `RSCRIPT` and `KERAS_HOME` at the bundled
copies; nothing in `app\` or `scripts\` knows it is installed. The interpreter
is embedded rather than frozen with PyInstaller because the stages are loaded
by file path, so a freezer cannot see their imports. Python 3.13 because
pylibCZIrw has no 3.14 wheel. TensorFlow on native Windows is CPU-only.
