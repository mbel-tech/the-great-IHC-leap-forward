"""The icon set: Material Symbols, cut down to the icons the pages use.

What it checks:
- The manifest (scripts/icons/icons.json) and the three generated fonts say the
  same thing: one codepoint per name, the woff2 keeps only the FILL axis (so a
  button can fill its icon when switched on), and the two TTFs for Qt are
  static.
- ls_icons.page_css() has a rule for every name, carries the font as a data
  URI, and has nothing IO.fill would take for a placeholder.
- Every data-ic the curator template uses is in the set, so no button is left
  with an empty icon.

Run: python tests/test_icons.py
"""

import base64
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "scripts"))

ICONS = os.path.join(REPO, "scripts", "icons")
failures = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label.ljust(62) + " " + repr(got)[:120])
    if not ok:
        print("     want " + repr(want)[:200])
        failures.append(label)


def test_manifest_and_fonts():
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        print("SKIP fonts: fontTools is a build-time tool and is not installed")
        return
    man = json.load(open(os.path.join(ICONS, "icons.json"), encoding="utf-8"))
    icons = man["icons"]
    chk("the manifest names the upstream commit", len(man["upstream"]["commit"]), 40)
    chk("every codepoint is 4 hex digits",
        [n for n, c in icons.items() if not re.fullmatch(r"[0-9a-f]{4}", c)], [])
    chk("names are sorted", list(icons), sorted(icons))
    want = sorted(int(c, 16) for c in icons.values())
    app_only = set(man.get("app_only", ()))
    chk("app-only names are in the set", sorted(app_only - set(icons)), [])
    want_page = sorted(int(c, 16) for n, c in icons.items() if n not in app_only)
    try:
        import brotli  # noqa: F401  (fontTools needs it to read woff2)
    except ImportError:
        print("SKIP woff2: brotli is a build-time tool and is not installed")
    else:
        w = TTFont(os.path.join(ICONS, "ls-symbols.woff2"))
        chk("the woff2 holds the manifest's codepoints but the app-only ones",
            sorted(c for c in w.getBestCmap() if c >= 0xE000), want_page)
        chk("the woff2 keeps only the FILL axis",
            [a.axisTag for a in w["fvar"].axes], ["FILL"])
    for f in ("ls-symbols.ttf", "ls-symbols-filled.ttf"):
        t = TTFont(os.path.join(ICONS, f))
        chk(f + " is static", "fvar" in t, False)
        chk(f + " holds the same codepoints",
            sorted(c for c in t.getBestCmap() if c >= 0xE000), want)
    chk("the Apache notice ships beside the fonts",
        "Apache License" in open(os.path.join(ICONS, "NOTICE.txt"), encoding="utf-8").read(), True)


def test_page_css_rules():
    import ls_icons
    css = ls_icons.page_css()
    cps = ls_icons.codepoints()
    chk("star is in the set", "star" in cps, True)
    chk("a rule draws star", '[data-ic="star"]::before{content:"\\%x"' % cps.get("star", 0) in css, True)
    chk("every name has a rule",
        [n for n in cps if f'[data-ic="{n}"]::before' not in css], [])
    m = re.search(r"url\(data:font/woff2;base64,([A-Za-z0-9+/=]+)\)", css)
    chk("the font travels as a data URI", bool(m), True)
    if m:
        chk("...and it is the shipped woff2",
            base64.b64decode(m.group(1)) == open(os.path.join(ICONS, "ls-symbols.woff2"), "rb").read(), True)
    chk("nothing in it looks like an IO.fill placeholder", "__" in css, False)
    chk("the credit line names the licence", "Apache" in css.split("\n")[0], True)


def test_inject_once():
    import ls_icons
    try:
        ls_icons.inject("<style></style>")
        chk("a page without the marker is refused", "no error", "ValueError")
    except ValueError:
        chk("a page without the marker is refused", "ValueError", "ValueError")
    out = ls_icons.inject("<style>a{}/*__ICONS__*/</style>")
    chk("the marker is replaced", "/*__ICONS__*/" in out, False)
    chk("...by the icon css", "LS Symbols" in out, True)


def test_template_names_known():
    import ls_icons
    cps = ls_icons.codepoints()
    page = open(os.path.join(REPO, "scripts", "roi_curator_page.html"), encoding="utf-8").read()
    used = set(re.findall(r'data-ic2?="([a-z0-9_]+)"', page))
    used |= set(re.findall(r'\.dataset\.ic2? *= *[^;]*?"([a-z0-9_]+)"', page))
    used |= set(re.findall(r'dataset\.ic2? *= *\w+ *\? *"([a-z0-9_]+)" *: *"([a-z0-9_]+)"', page) and
                [x for t in re.findall(r'dataset\.ic2? *= *\w+ *\? *"([a-z0-9_]+)" *: *"([a-z0-9_]+)"', page) for x in t])
    chk("the curator uses icons", len(used) > 30, True)
    chk("every icon the curator names is in the set", sorted(used - set(cps)), [])
    chk("the template carries the icon marker", page.count("/*__ICONS__*/"), 1)
    bare = [m.group(0)[:80] for m in re.finditer(r"<button\b[^>]*>", page, re.S)
            if "ic-only" in m.group(0) and "title=" not in m.group(0)]
    chk("every icon-only button has a tooltip", bare, [])


def test_built_page_is_current():
    """04l stamps the page with the template as it builds it (icons in), so the
    app's 'Page made by an older version' check must hash the same text."""
    import ls_page_stamp as P
    import ls_icons as I
    with open(os.path.join(REPO, "scripts", "roi_curator_page.html"), encoding="utf-8") as fh:
        raw = fh.read()
    chk("template stamp = stamp of the page 04l fills", P.template_stamp("roi_curator"),
        P.stamp(I.inject(raw)))
    built = os.path.join(HERE, "build", "curator.html")
    if os.path.exists(built):
        chk("a freshly built curator page is not reported behind",
            P.page_behind("roi_curator", built), False)


if __name__ == "__main__":
    for t in (test_manifest_and_fonts, test_page_css_rules, test_inject_once,
              test_template_names_known, test_built_page_is_current):
        print(f"--- {t.__name__}")
        try:
            t()
        except Exception as e:                                     # noqa: BLE001
            chk(t.__name__ + " ran", f"{type(e).__name__}: {e}", "no error")
    print()
    print("ALL PASS" if not failures else f"{len(failures)} FAILED")
    sys.exit(1 if failures else 0)
