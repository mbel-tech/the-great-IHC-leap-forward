"""The hand work is called annotation on screen, not curation.

Earlier versions said Curate, ROI curator and Atlas curator. Only the words
people read changed: folders, files, saved keys, stage ids and code names keep
"curat" so started studies open unchanged. This suite fails when the old word
comes back into what people read: the app's visible strings, the page titles
and headings, the shortcuts list, and the user guide and wiki prose.

A mention that explains the old name, or names a folder or file that keeps it,
is allowed by the ALLOW list below. Add to it with care rather than loosen the
check. Runs on its own: python tests/test_annotation_words.py
"""
import io
import os
import re
import sys
import tokenize

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

# The word, not glued to an identifier, path or file name (roi_curator.html,
# curation_render.source and cdCurate stay as they are).
WORD = re.compile(r"(?<![\w./-])[Cc]urat[a-z]*(?![\w/-]|\.\w)")

# Mentions that stay on purpose.
ALLOW = [
    re.compile(r"Curator exports"),                  # the folder on disk (app/export_backup.py)
    re.compile(r"rotation curator"),                 # the step removed long ago, named as removed
    re.compile(r"earlier versions|formerly|[Cc]alled \*?\*?[Cc]urat|before this version|"
               r"now Annotate|up to 2\.17|old name", re.I),
]

FAILS = []


def check(label, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + label + ("" if ok else "  " + detail))
    if not ok:
        FAILS.append(label)


def offending(text):
    if not WORD.search(text):
        return False
    return not any(a.search(text) for a in ALLOW)


def app_strings(path):
    """Visible string literals of one app module: not docstrings, not literals
    that are a key, a path or an id (no spaces)."""
    src = open(path, encoding="utf-8").read()
    toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    prev = None
    out = []
    for i, t in enumerate(toks):
        if t.type in (tokenize.STRING, getattr(tokenize, "FSTRING_MIDDLE", -1)):
            nxt = toks[i + 1].type if i + 1 < len(toks) else None
            doc = (t.type == tokenize.STRING
                   and prev in (None, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT)
                   and nxt in (tokenize.NEWLINE, tokenize.ENDMARKER))
            body = t.string
            if not doc and " " in body.strip(" \"'"):
                out.append((t.start[0], body))
        if t.type not in (tokenize.NL, tokenize.COMMENT):
            prev = t.type
    return out


def md_prose(path):
    """(line number, text) of a Markdown file with code, links and comments taken out."""
    cut = re.compile(r"(`[^`\n]*`|\]\([^)]*\)|<!--.*?-->|https?://\S+)")
    fence = False
    for n, line in enumerate(open(path, encoding="utf-8"), 1):
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if not fence:
            yield n, "".join(p for i, p in enumerate(cut.split(line)) if i % 2 == 0)


print("--- the app's visible strings ---")
app = os.path.join(REPO, "app")
bad = []
for name in sorted(os.listdir(app)):
    if name.endswith(".py"):
        for n, s in app_strings(os.path.join(app, name)):
            if offending(s):
                bad.append(f"app/{name}:{n} {s[:70]}")
check("no app string says curation, curate or curator", not bad, "\n  " + "\n  ".join(bad))

print("--- page titles, headings and the shortcuts list ---")
for rel in ("scripts/roi_curator_page.html", "scripts/atlas_curator_page.html"):
    page = open(os.path.join(REPO, rel), encoding="utf-8").read()
    heads = re.findall(r"<(?:title|h1|h2|h3)>([^<]*)<", page)
    check(f"{rel}: no title or heading uses the old word",
          not [h for h in heads if offending(h)], repr(heads))
page = open(os.path.join(REPO, "scripts/roi_curator_page.html"), encoding="utf-8").read()
groups = set(re.findall(r'group:"([^"]*)"', page))
check("the shortcuts list has an Annotate group", "Annotate" in groups, repr(sorted(groups)))
check("...and no Curate group", not [g for g in groups if offending(g)], repr(sorted(groups)))
check("the page still keeps its internal screen value", 'screen:"curate"' in page)
check("the ROI page is titled ROI annotation", "<title>ROI annotation</title>" in page)

print("--- Set up's field names ---")
sys.path.insert(0, os.path.join(REPO, "scripts"))
import ls_config as C  # noqa: E402
labels = [k.label for k in C.SPEC if getattr(k, "ui", None) and k.label]  # fields Set up shows
check("no Set up field name uses the old word", not [x for x in labels if offending(x)],
      repr([x for x in labels if offending(x)]))
check("...and the picture fields say Annotation", "Annotation images from" in labels, repr(labels[:5]))

print("--- user guide and wiki ---")
docs = ["docs/guides/user-guide.md"]
wiki = os.path.join(REPO, "docs", "wiki")
docs += sorted("docs/wiki/" + f for f in os.listdir(wiki) if f.endswith(".md"))
for rel in docs:
    bad = [f"{n}: {t.strip()[:80]}" for n, t in md_prose(os.path.join(REPO, rel)) if offending(t)]
    check(f"{rel} says annotation", not bad, "\n  " + "\n  ".join(bad))
check("the old wiki address still leads somewhere",
      "(Annotate)" in open(os.path.join(wiki, "Curate.md"), encoding="utf-8").read())

print("--- saved names did not move ---")
check("the backup folder keeps its name on disk",
      'SUBFOLDER = "Curator exports"' in open(os.path.join(app, "export_backup.py"),
                                              encoding="utf-8").read())
stages = open(os.path.join(app, "stages.py"), encoding="utf-8").read()
check("the ROI stage keeps its id", 'Stage("roi_curator",' in stages)
check("its store keeps its file name", '"curation/ls_roi_curator_v1.json"' in stages)

print()
if FAILS:
    print(f"{len(FAILS)} FAILED")
    sys.exit(1)
print("ALL PASS")
