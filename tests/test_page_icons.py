"""Icons on the smaller generated pages (part 3 of the button icons).

What it checks:
- ls_icons.inject_before_style_end() puts the icon CSS inside the page's first
  <style> block (never a <script>), once.
- Each page builder (count check, level curator, Wullimann polygons, plate
  reframe, build curator, atlas match) puts the CSS in and gives every button
  an icon from the set; no arrow characters are left on its buttons.

Run: python tests/test_page_icons.py
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "scripts"))

PAGES = ["01j_build_curator.py", "04a3_plate_reframe.py", "04b_atlas_match.py",
         "04k_level_curator.py", "04x_wullimann_polygons.py", "05e_count_check.py"]
failures = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label.ljust(62) + " " + repr(got)[:120])
    if not ok:
        print("     want " + repr(want)[:200])
        failures.append(label)


def main():
    import ls_icons as I
    page = "<html><style>a{}</style><script>x</script><style>b{}</style></html>"
    out = I.inject_before_style_end(page)
    first = out[:out.index("</style>")]
    chk("the CSS goes in the first <style>", "@font-face" in first, True)
    chk("...once", out.count("@font-face"), 1)
    chk("...not in a <script>", "@font-face" in out[out.index("<script>"):out.index("</script>")], False)
    try:
        I.inject_before_style_end("<p>no style</p>")
        chk("a page with no <style> is refused", "no error", "ValueError")
    except ValueError:
        chk("a page with no <style> is refused", "ValueError", "ValueError")

    known = set(I.codepoints())
    for name in PAGES:
        src = open(os.path.join(REPO, "scripts", name), encoding="utf-8").read()
        chk(f"{name}: puts the icon CSS in", "inject_before_style_end(" in src, True)
        buttons = re.findall(r"<button\b[^>]*>.*?</button>", src, re.S)
        bare = [b[:60] for b in buttons if "data-ic=" not in b]
        chk(f"{name}: every button has an icon", bare, [])
        used = set(re.findall(r'data-ic2?="([a-z0-9_]+)"', src))
        chk(f"{name}: icons are in the page set", sorted(used - known), [])
        arrows = [b[:60] for b in buttons if re.search(r"&larr;|&rarr;|[←→‹›]", b)]
        chk(f"{name}: no arrow characters on buttons", arrows, [])


if __name__ == "__main__":
    try:
        main()
    except Exception as e:                                         # noqa: BLE001
        import traceback
        traceback.print_exc()
        chk("ran", f"{type(e).__name__}: {e}", "no error")
    print()
    print("ALL PASS" if not failures else f"{len(failures)} FAILED")
    sys.exit(1 if failures else 0)
