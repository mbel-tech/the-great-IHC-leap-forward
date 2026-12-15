"""Build the app's icon font from Google's Material Symbols.

A developer tool, run by hand when an icon is added. Nothing at run time needs
fontTools: the outputs are committed under scripts/icons/.

    python tools/build_icons.py --font "MaterialSymbolsRounded[FILL,GRAD,opsz,wght].ttf" \
        --codepoints "MaterialSymbolsRounded[FILL,GRAD,opsz,wght].codepoints" [--add NAME ...]

Get both files from github.com/google/material-design-icons, folder
variablefont/, at the commit named in scripts/icons/icons.json (or a newer one:
then update "commit" there too). Needs `pip install fonttools brotli`.

To add an icon: pass --add with its name (as on fonts.google.com/icons), then
use it on a button as data-ic="name". tests/test_icons.py checks every name the
curator uses is in the set.

Writes, from the names in icons.json plus any --add:
  scripts/icons/ls-symbols.woff2        FILL axis only (wght/GRAD/opsz pinned),
                                        embedded in the generated pages
  scripts/icons/ls-symbols.ttf          static, FILL 0, for the desktop app
  scripts/icons/ls-symbols-filled.ttf   static, FILL 1, for "on" buttons in the app
  scripts/icons/icons.json              the name -> codepoint list, sorted

The CLI entry point of the subsetter is used on purpose: calling its Subsetter
class directly fails on this font's variations table (fontTools 4.69).
"""

import argparse
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT = os.path.join(REPO, "scripts", "icons")
MANIFEST = os.path.join(OUT, "icons.json")


def read_codepoints(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if len(parts) == 2:
                out[parts[0]] = parts[1].lower()
    return out


def build(font, codepoints_file, add=(), add_app=()):
    from fontTools import subset
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer

    man = json.load(open(MANIFEST, encoding="utf-8"))
    known = read_codepoints(codepoints_file)
    app_only = sorted((set(man.get("app_only", ())) | set(add_app)) - set(add))
    names = sorted(set(man["icons"]) | set(add) | set(add_app))
    missing = [n for n in names if n not in known]
    if missing:
        sys.exit(f"not in Material Symbols: {', '.join(missing)}")
    man["icons"] = {n: known[n] for n in names}
    man["app_only"] = app_only
    page = [n for n in names if n not in app_only]
    axes = man["axes"]

    tmp = tempfile.mkdtemp()
    try:
        cut = os.path.join(tmp, "cut.ttf")
        cut_page = os.path.join(tmp, "cut_page.ttf")
        for out, keep in ((cut, names), (cut_page, page)):
            subset.main([font, "--unicodes=" + ",".join("U+" + known[n] for n in keep),
                         "--layout-features=", "--no-layout-closure", "--notdef-outline",
                         "--name-IDs=*", "--output-file=" + out])
        # The pages' woff2 holds only the icons the pages may use (not app_only).
        var = instancer.instantiateVariableFont(TTFont(cut_page), dict(axes))
        var.flavor = "woff2"
        woff2 = os.path.join(OUT, "ls-symbols.woff2")
        # Saving stamps the file with today's time, and the pages' template stamp
        # (ls_page_stamp) hashes it: an unchanged set of page icons keeps the
        # file as it is, so built curator pages do not read "out of date".
        if not (os.path.exists(woff2) and
                set(TTFont(woff2).getBestCmap()) == set(var.getBestCmap())):
            var.save(woff2)
        for fill, name in ((0, "ls-symbols.ttf"), (1, "ls-symbols-filled.ttf")):
            st = instancer.instantiateVariableFont(TTFont(cut), dict(axes, FILL=fill))
            # A private family per file: Qt keys fonts by family, and two files
            # both called "Material Symbols Rounded" would resolve to one.
            fam = "LS Symbols Filled" if fill else "LS Symbols"
            for rec in st["name"].names:
                if rec.nameID in (1, 16):
                    rec.string = fam
                elif rec.nameID == 4:
                    rec.string = fam + " Regular"
                elif rec.nameID == 6:
                    rec.string = fam.replace(" ", "") + "-Regular"
            st.save(os.path.join(OUT, name))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    with open(MANIFEST, "w", encoding="utf-8", newline="\n") as f:
        json.dump(man, f, indent=1)
        f.write("\n")
    print(f"{len(names)} icons -> {OUT}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--font", required=True)
    ap.add_argument("--codepoints", required=True)
    ap.add_argument("--add", nargs="*", default=[],
                    help="icons for the pages and the app")
    ap.add_argument("--add-app", nargs="*", default=[],
                    help="icons for the desktop app only (kept out of the pages' woff2)")
    a = ap.parse_args(argv)
    build(a.font, a.codepoints, a.add, a.add_app)


if __name__ == "__main__":
    main()
