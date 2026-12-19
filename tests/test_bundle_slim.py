"""The installers leave out the parts the app never runs: R and itk-elastix.

R drew 06e's figures, switched off since 2026-10-15 (app/stages.py R_FIGURES);
itk-elastix is used only by 04e_register_elastix.py, which is not an app stage.
Together they were ~1.1 GB of the Windows install. See
docs/superpowers/specs/2026-12-16-remove-unused-bundle-parts-design.md.

Run:  python tests/test_bundle_slim.py
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, REPO)

FAILS = []


def chk(name, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got {got!r}\n     want {want!r}"))
    if not ok:
        FAILS.append(name)


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as fh:
        return fh.read()


def lines(*parts):
    return [ln.strip() for ln in read(*parts).splitlines()
            if ln.strip() and not ln.strip().startswith("#")]


def section(text, name):
    m = re.search(r"^\[" + re.escape(name) + r"\]\s*$(.*?)(?=^\[|\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


# --- elastix ---------------------------------------------------------------
chk("requirements.txt does not bundle itk-elastix",
    [ln for ln in lines("requirements.txt") if ln.lower().startswith("itk")], [])
chk("requirements-registration.txt offers itk-elastix for 04e",
    [ln.split("#")[0].strip() for ln in lines("requirements-registration.txt")],
    ["itk-elastix>=0.25"])
chk("bundle lock pins no itk package",
    [ln for ln in lines("packaging", "windows", "bundle-lock.txt") if ln.lower().startswith("itk")], [])
chk("macOS constraints hold no itk pin",
    [ln for ln in lines("packaging", "macos", "constraints.txt") if "itk" in ln.lower()], [])
chk("smoke test does not import itk",
    "import itk" in read("packaging", "windows", "smoke_test.py"), False)
chk("04e names requirements-registration.txt when itk is missing",
    "requirements-registration.txt" in read("scripts", "04e_register_elastix.py"), True)

# Nothing the app runs may need itk, or the slim bundle would break it.
import app.stages as S  # noqa: E402

offenders = []
for root, _dirs, files in os.walk(os.path.join(REPO, "app")):
    offenders += [os.path.join(root, f) for f in files
                  if f.endswith(".py") and re.search(r"^\s*(import|from)\s+itk\b",
                                                     read(root, f), re.M)]
for st in S.STAGES:
    if st.script and st.script.endswith(".py"):
        path = os.path.join(REPO, "scripts", st.script)
        if os.path.exists(path) and re.search(r"^\s*(import|from)\s+itk\b", read(path), re.M):
            offenders.append(st.script)
chk("no app module or app stage imports itk", offenders, [])

# --- R ---------------------------------------------------------------------
chk("06e still draws no R figures", S.R_FIGURES, False)
chk("bundle lock pins no R version",
    [ln for ln in lines("packaging", "windows", "bundle-lock.txt") if ln.startswith("R==")], [])
build = read("packaging", "windows", "build.ps1")
chk("build.ps1 leaves R out unless -WithR", ("[switch]$WithR" in build, "$NoR" in build), (True, False))
iss = read("packaging", "windows", "installer.iss")
chk("upgrade removes an older bundled R", '"{app}\\R"' in section(iss, "InstallDelete"), True)
chk("uninstall removes an older bundled R", '"{app}\\R"' in section(iss, "UninstallDelete"), True)

print(f"\n{len(FAILS)} failed" if FAILS else "\nall ok")
sys.exit(1 if FAILS else 0)
