"""Generate the tables in docs/guides/ui-design-guide.md from the code.

The guide's prose is written by hand. The facts below live in code, so they
are generated between marker comments and cannot drift:

  tokens           every colour constant in app/theme.py, with its comment
  curator-colours  the ROI curator page's button classes: resting text and
                   border, and the fill and text they wear when on
  curator-keys     the curator's keyboard shortcuts, read from its shortcuts
                   pop-up (#keysDlg)
  icons            every Material Symbol in scripts/icons/icons.json, with
                   the curator elements that show it (data-ic / data-ic2)

Nothing is imported: theme.py needs Qt, and the page is HTML. Both are read as
text. The markers are `<!-- ui:<key> -->` and `<!-- /ui:<key> -->`. Run this
after changing a token, a curator colour or a shortcut;
tests/test_ui_guide.py fails until you do.

    python docs/make_ui_tables.py          rewrite the guide in place
    python docs/make_ui_tables.py --check  exit 1 if it is out of date
"""

import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
GUIDE = os.path.join(HERE, "guides", "ui-design-guide.md")
THEME = os.path.join(REPO, "app", "theme.py")
PAGE = os.path.join(REPO, "scripts", "roi_curator_page.html")
ICONS = os.path.join(REPO, "scripts", "icons", "icons.json")

KEYS = ("tokens", "curator-colours", "curator-keys", "icons")

_CONST = re.compile(r'^([A-Z][A-Z0-9_]*)\s*=\s*("#[0-9a-fA-F]{3,6}"|[A-Z][A-Z0-9_]*)\s*(?:#\s*(.*))?$')
_ROOT = re.compile(r":root\s*\{([^}]*)\}")
_VAR = re.compile(r"(--[a-z-]+)\s*:\s*([^;}\s]+)")
_CLASS = re.compile(r"^((?:\.[a-z-]+,?)+)\s*\{([^}]*--onbg[^}]*)\}", re.M)


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def theme_tokens():
    """[(name, value, comment)] for each colour constant in theme.py, in file
    order. An alias (RUNNING = ACCENT) is resolved and says so."""
    out, seen = [], {}
    for line in _read(THEME).splitlines():
        m = _CONST.match(line)
        if not m:
            continue
        name, raw, comment = m.group(1), m.group(2), (m.group(3) or "").strip()
        if raw.startswith('"'):
            value = raw.strip('"').lower()
        elif raw in seen:
            value = seen[raw]
            comment = f"same as {raw}" + (f"; {comment}" if comment else "")
        else:
            continue
        seen[name] = value
        out.append((name, value, comment))
    return out


def curator_root():
    """{--var: value} from the curator page's :root."""
    m = _ROOT.search(_read(PAGE))
    if not m:
        raise ValueError("no :root block in " + PAGE)
    return {k: v for k, v in _VAR.findall(m.group(1))}


def curator_classes():
    """[(class, text, border, on fill, on text)] for each button colour class."""
    out = []
    for sel, body in _CLASS.findall(_read(PAGE)):
        v = dict(_VAR.findall(body))
        if "--c" not in v:      # the shared on-rule reads the variables; it sets none
            continue
        for cls in sel.split(","):
            out.append((cls, v.get("--c", ""), v.get("--b", ""),
                        v.get("--onbg", ""), v.get("--ont", "")))
    return out


def curator_keys():
    """[(keys, meaning)] from the two-column list in the shortcuts pop-up."""
    page = _read(PAGE)
    start = page.index('id="keysDlg"')
    block = page[start:page.index("</p>", start)]
    out = []
    for col in re.findall(r"<div>(.*?)</div>", block, re.S):
        for item in re.split(r"<br\s*/?>", col):
            keys = re.findall(r"<kbd>(.*?)</kbd>", item)
            if not keys:
                continue
            first = item.index("<kbd>")
            text = item[first:]
            # The meaning starts after the leading run of key caps.
            lead = re.match(r"(?:\s*<kbd>.*?</kbd>)+", text).group(0)
            meaning = re.sub(r"<[^>]+>", "", text[len(lead):])
            meaning = html.unescape(re.sub(r"\s+", " ", meaning)).strip(" ;")
            lead_keys = " ".join(html.unescape(k) for k in re.findall(r"<kbd>(.*?)</kbd>", lead))
            out.append((lead_keys, meaning))
    return out


_TAG = re.compile(r"<[a-z]+\b[^>]*\bdata-ic2?=[^>]*>")
_ATTR = re.compile(r'([a-z0-9-]+)="([^"]*)"')


def icon_names():
    """[(name, codepoint)] from the icon manifest, sorted by name."""
    with open(ICONS, encoding="utf-8") as fh:
        return sorted(json.load(fh)["icons"].items())


def icon_uses():
    """{icon name: [where]} for each curator element with data-ic or data-ic2.
    An element is named by its id, else its handler, else its text."""
    page = _read(PAGE)
    uses = {}
    for m in _TAG.finditer(page):
        a = dict(_ATTR.findall(m.group(0)))
        if "id" in a:
            where = "#" + a["id"]
        elif "onclick" in a:
            where = a["onclick"].split(";")[0].strip()
        else:
            rest = page[m.end():m.end() + 80]
            where = html.unescape(re.sub(r"<[^>]+>", "", rest).split("<")[0]).strip()[:30] or "(unnamed)"
        for key in ("data-ic", "data-ic2"):
            if key in a:
                uses.setdefault(a[key], [])
                if where not in uses[a[key]]:
                    uses[a[key]].append(where)
    return uses


def cell(text):
    return re.sub(r"\s+", " ", str(text)).strip().replace("|", "\\|")


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def code(v):
    return f"`{v}`" if v else ""


def build_tables():
    return {
        "tokens": table(["Token", "Value", "Meaning"],
                        [(code(n), code(v), c) for n, v, c in theme_tokens()]),
        "curator-colours": table(["Class", "Text", "Border", "On fill", "On text"],
                                 [(code(c), code(a), code(b), code(d), code(e))
                                  for c, a, b, d, e in curator_classes()]),
        "curator-keys": table(["Key", "What it does"],
                              [(" ".join(code(k) for k in keys.split(" ")), m)
                               for keys, m in curator_keys()]),
        "icons": table(["Icon", "Codepoint", "Shown on (curator page)"],
                       [(code(n), code(cp), ", ".join(code(w) for w in icon_uses().get(n, [])) or "not used on the page yet")
                        for n, cp in icon_names()]),
    }


def splice(doc, tables):
    for key, body in tables.items():
        start, end = f"<!-- ui:{key} -->", f"<!-- /ui:{key} -->"
        if (doc.count(start) != 1 or doc.count(end) != 1
                or doc.index(start) > doc.index(end)):
            raise ValueError(f"the guide needs exactly one {start} ... {end} block, in that order")
        before, rest = doc.split(start, 1)
        _old, after = rest.split(end, 1)
        doc = f"{before}{start}\n{body}\n{end}{after}"
    return doc


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    doc = _read(GUIDE)
    new = splice(doc, build_tables())
    if "--check" in argv:
        if new != doc:
            print("ui-design-guide.md is out of date: run python docs/make_ui_tables.py")
            return 1
        return 0
    if new != doc:
        with open(GUIDE, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(new)
    return 0


if __name__ == "__main__":
    sys.exit(main())
