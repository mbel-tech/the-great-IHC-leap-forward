"""Icons for the generated pages: Material Symbols, as one CSS block.

A button gets an icon by carrying data-ic="name" (a name in icons/icons.json).
The icon is drawn by CSS ::before, never written into the button, because the
pages' scripts rewrite button text on every redraw (status() in the ROI
curator) and would wipe a child element. data-ic2="name" adds a small badge in
the corner (the Shortcuts button's "?").

- On/off buttons fill their icon while on: the same classes that tint them
  (mode-on, fav-on, ...) or aria-pressed="true".
- class "ic-only" shows the icon alone. The label stays in the button at size
  0, so screen readers, tooltips and the tests still read it.
- If the font cannot load, the label is still there: every button that is not
  icon-only reads exactly as it did before icons.

The font is embedded as a data URI so a page opened from disk works offline.
The family is given a private name so a system-installed Material Symbols
cannot replace it.

Nothing here may contain two underscores in a row: the curator template is
filled by IO.fill afterwards, which treats __NAME__ as a placeholder.
"""

import base64
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ICONS_DIR = os.path.join(HERE, "icons")
MARKER = "/*__ICONS__*/"
FAMILY = "LS Symbols"

# Classes the pages already use for "this button is switched on".
ON_CLASSES = ("mode-on", "fav-on", "hard-on", "kill-on", "bg-on", "reg-on", "guide-on")


def manifest():
    with open(os.path.join(ICONS_DIR, "icons.json"), encoding="utf-8") as f:
        return json.load(f)


def codepoints():
    """name -> codepoint (int) for every icon the pages can use.

    Names listed under "app_only" are in the desktop app's fonts but not in the
    page font, so adding an app icon changes no built page (nor its stamp)."""
    man = manifest()
    skip = set(man.get("app_only", ()))
    return {n: int(c, 16) for n, c in man["icons"].items() if n not in skip}


def page_css(family=FAMILY):
    """The whole icon CSS for a page: font, base rule, one rule per icon."""
    man = manifest()
    with open(os.path.join(ICONS_DIR, "ls-symbols.woff2"), "rb") as f:
        font = base64.b64encode(f.read()).decode("ascii")
    up = man["upstream"]
    on = ",".join(f".{c}[data-ic]::before" for c in ON_CLASSES)
    lines = [
        f"/* Icons: Material Symbols Rounded by Google, Apache License 2.0, "
        f"{up['repo']}@{up['commit'][:12]}, subset and instanced (scripts/icons/NOTICE.txt). */",
        f"@font-face{{font-family:'{family}';font-style:normal;font-weight:400;font-display:block;"
        f"src:url(data:font/woff2;base64,{font}) format('woff2')}}",
        f"[data-ic]::before,[data-ic2]::after,.ic[data-ic]::before{{font-family:'{family}';font-weight:400;"
        "font-style:normal;line-height:1;letter-spacing:normal;text-transform:none;white-space:nowrap;"
        "direction:ltr;-webkit-font-smoothing:antialiased;font-variation-settings:'FILL' 0}",
        "[data-ic]::before{font-size:18px;margin-right:6px;flex:none;display:inline-block;vertical-align:-4px}",
        f"{on},[aria-pressed=\"true\"][data-ic]::before,.ic.filled[data-ic]::before"
        "{font-variation-settings:'FILL' 1}",
        ".ic-only{font-size:0 !important;gap:0}",
        ".ic-only[data-ic]::before{font-size:20px;margin:0}",
        ".ic-only:not([data-ic2])::after{display:none !important}",
        "[data-ic2]{position:relative}",
        "[data-ic2]::after{position:absolute;font-size:12px;right:3px;top:2px;"
        "background:inherit;border-radius:50%}",
        ".ic[data-ic]::before{font-size:1.15em;margin:0;vertical-align:-0.18em}",
    ]
    for name, cp in sorted(codepoints().items()):
        ch = "\\%x" % cp
        # The plain declaration first: a browser that does not know the
        # "/ alt text" form drops the second and keeps the first.
        lines.append(f'[data-ic="{name}"]::before{{content:"{ch}";content:"{ch}"/""}}')
        lines.append(f'[data-ic2="{name}"]::after{{content:"{ch}";content:"{ch}"/""}}')
    css = "\n".join(lines)
    if "__" in css:
        raise ValueError("icon css holds '__', which IO.fill would read as a placeholder")
    return css


def inject_before_style_end(page):
    """Put the icon CSS at the end of the page's first <style> block.

    For the smaller generated pages, which carry no marker. Call it on the
    finished page (after any placeholder filling): the CSS is plain text.
    """
    at = page.find("</style>")
    if at < 0:
        raise ValueError("the page has no <style> block for the icon CSS")
    return page[:at] + page_css() + "\n" + page[at:]


def inject(page):
    """Put the icon CSS where the template's MARKER is (exactly once)."""
    if page.count(MARKER) != 1:
        raise ValueError(f"the page must carry {MARKER} exactly once, in its <style>")
    return page.replace(MARKER, page_css(), 1)
