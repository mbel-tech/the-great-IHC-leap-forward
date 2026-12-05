"""The published methods behind each stage, setting and option: the registry's loader.

The data is `ls_citations.json` beside this file: a JSON list of entries,

    {"id": "schmidt_2018_stardist",           unique, snake_case
     "short": "Schmidt et al. 2018, MICCAI",  the citation as shown
     "doi": "10.1007/978-3-030-00934-2_30",   bare DOI, no https://
     "verified_by": "PMID ... | URL",         who checked the DOI; empty = never shown
     "why": "One plain sentence.",            at most 160 characters, no HTML
     "in_house": false,                       true: no paper does exactly this;
                                              the DOI is then the nearest paper
     "guide": "technical-guide.md#anchor",    required when in_house
     "targets": ["stage:detect", "key:...", "option:<sid>.<flag>", "page:..."],
     "order": 10}                             optional: sorts entries on one target

Target ids:
  stage:<sid>              a stage in app/stages.py
  key:<dotted.path>        a setting in ls_config.SPEC
  option:<sid>.<name>      a stage option, flag without its leading dashes
  page:<curator>.<control> a control inside a curator page (PAGE_TARGETS)

Three readers share it: the app's (i) cards (app/citations.py), the ROI curator
page (04l embeds the page: entries) and the docs. Standard library only, and it
reads no config, so importing it can never fail on an unplugged drive.

An entry with an empty `doi` or `verified_by` can sit in the file for tracking
and never reaches a card: `for_target` is the one place that rule lives.
"""

import fnmatch
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "ls_citations.json")
GUIDES = os.path.join(os.path.dirname(HERE), "docs", "guides")

#: The GitHub copy of docs/guides/, for a guide link where there is no in-app
#: viewer (the curator page in a browser). The repository is app/updates.py's
#: REPO_SLUG; tests/test_citations_ui.py checks the two agree.
GUIDE_BASE = "https://github.com/mbel-tech/the-great-IHC-leap-forward/blob/main/docs/guides/"

#: How many citations one card lists before "and N more, see Help > References".
MAX_PER_CARD = 3

#: Controls inside a curator page that may carry citations (the page: prefix).
PAGE_TARGETS = {
    "roi_curator.bg_disc": "Background disc size: the discs define each section's "
                           "background for the positivity cut",
    "roi_curator.sides": "Left/right sides: bilateral ROIs exported as separate regions",
    "roi_curator.outline": "Tissue outline drawn or confirmed on the page",
    "roi_curator.interpolate": "Interpolated plate assignment between curated sections",
}

#: Settings that change a number or a method but have no ordinary form row
#: (G-ui-inventory 3.2). Coverage counts them as well as the form's own keys.
NO_ROW_KEYS = (
    "positivity.cut_k", "positivity.cut_k_source", "acquisition.markers",
    "detection.auto", "reagent_controls.files", "reagent_controls.scenes",
    "reagent_controls.paired_with",
)

#: The waiver list: targets (fnmatch patterns) that are not scientific, with why.
#: Coverage passes a target that has a shown citation OR matches one of these.
NOT_SCIENTIFIC = {
    # Stages that only draw pictures, move files or keep records.
    "stage:overviews": "pictures for finding sections; nothing is measured on them",
    "stage:contactsheets": "a gallery of thumbnails",
    "stage:sections_dataset": "bookkeeping: lists every section and its fate",
    "stage:provenance": "bookkeeping: traces every scanned section",
    "stage:import_curation": "copies the curator's exports into place",
    "stage:export_outlines": "writes the outlines out for other software",
    "stage:share_training": "sends examples to the training dataset",
    "stage:roi_pictures": "figures for articles; nothing is measured",
    "stage:seg_provenance": "bookkeeping: back-fills which detector made each table",
    "stage:refresh_loop": "runs build_results on a timer; its evidence is there",
    # Folders, names, pictures and colours (G-ui-inventory 3.2).
    "key:study.name": "a name",
    "key:source_dir": "a folder",
    "key:out_root": "a folder",
    "key:atlas_pdf": "a file",
    "key:export_dir": "a folder",
    "key:curator_backup_dir": "a folder",
    "key:slide_naming.*": "how slide files are named",
    "key:curation_render.*": "pictures for curation",
    "key:scene_render.*": "pictures",
    "key:cell_detection_renderings.style.*": "colours of the detection pictures",
    "key:roi_pictures.*": "figures for articles",
    "key:display.*": "colours on screen",
    "key:training.*": "the shared training dataset",
    "key:steps.contact_sheets": "a gallery of thumbnails",
    "key:channels.dapi_index": "which plane is which; identification, not method",
    "key:channels.marker_index": "which plane is which; identification, not method",
    "key:atlas_rebuild_plates": "atlas bookkeeping",
    "key:atlas_plate_set.dir": "a folder",
    "key:atlas_figure_sections.two_sections": "atlas bookkeeping",
    # Run control and pictures (G-ui-inventory 3.3).
    "option:*.force": "run control",
    "option:*.limit": "run control",
    "option:*.workers": "run control",
    "option:*.dry-run": "run control: shows what would change",
    "option:*.scale": "picture size",
    "option:*.thumb-size": "picture size",
    "option:*.thumb": "picture size",
    "option:*.cols": "picture layout",
    "option:contactsheets.kind": "which gallery to draw",
    "option:*.qc": "extra QC pictures",
    "option:*.figures": "extra pictures",
    "option:*.montage": "extra pictures",
    "option:*.no-overlays": "pictures",
    "option:*.no-crops": "pictures",
    "option:*.no-scenes": "pictures",
    "option:roi_curator.rgb": "which pictures the page shows",
    "option:verify.no-unpack": "run control",
    "option:join_sampling.xlsx": "output format",
}

_ID = re.compile(r"^[a-z0-9]+(_[a-z0-9]+)*$")
_DOI = re.compile(r"^10\.\d{4,9}/\S+$")
_TAG = re.compile(r"<\s*/?\s*[A-Za-z!]")
REQUIRED = ("id", "short", "doi", "verified_by", "why", "in_house", "targets")

_cache = None


def load():
    """Every entry, as a list (cached). Raises on a malformed file."""
    global _cache
    if _cache is None:
        with open(PATH, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list):
            raise ValueError(f"{PATH}: expected a JSON list")
        _cache = data
    return _cache


def shown(entry):
    """True when an entry may reach a card: it has a DOI and someone checked it."""
    return bool((entry.get("doi") or "").strip() and (entry.get("verified_by") or "").strip())


def _sort_key(entry):
    return (0 if entry.get("in_house") else 1, entry.get("order", 1000))


def for_target(target, entries=None):
    """The entries shown for one target: in-house first, then by `order`.

    Verified entries only. One paper appears once per target even when both an
    in-house entry (as its nearest paper) and a published entry name it.
    """
    entries = load() if entries is None else entries
    hits = sorted((e for e in entries if target in (e.get("targets") or []) and shown(e)),
                  key=_sort_key)
    out, dois = [], set()
    for e in hits:
        doi = e["doi"].strip().lower()
        if doi in dois:
            continue
        dois.add(doi)
        out.append(e)
    return out


def all_targets(entries=None):
    """{target: [entry ids]} over the verified entries."""
    entries = load() if entries is None else entries
    out = {}
    for e in entries:
        if not shown(e):
            continue
        for t in e.get("targets") or []:
            out.setdefault(t, []).append(e["id"])
    return out


def waived(target):
    """The NOT_SCIENTIFIC reason for a target, or None."""
    for pattern, why in NOT_SCIENTIFIC.items():
        if fnmatch.fnmatchcase(target, pattern):
            return why
    return None


def coverage_gaps(universe, entries=None):
    """The targets in `universe` with no shown citation and no waiver."""
    have = all_targets(entries)
    return [t for t in universe if t not in have and waived(t) is None]


def slug(heading):
    """GitHub's anchor for a Markdown heading's text."""
    text = heading.strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


_headings = {}


def _guide_headings(name):
    """{anchor: heading text} for docs/guides/<name> (GitHub's rule, with -1,
    -2 for repeats), or None when the file is not there. Cached."""
    if name in _headings:
        return _headings[name]
    path = os.path.join(GUIDES, name)
    if not os.path.isfile(path):
        return None
    seen, out, fenced = {}, {}, False
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.lstrip().startswith("```"):
                fenced = not fenced
                continue
            m = None if fenced else re.match(r"^#{1,6}\s+(.*?)\s*#*\s*$", line)
            if not m:
                continue
            s = slug(m.group(1))
            n = seen.get(s, 0)
            seen[s] = n + 1
            out[s if n == 0 else f"{s}-{n}"] = m.group(1)
    _headings[name] = out
    return out


def guide_anchors(name):
    """The anchors the headings of docs/guides/<name> produce, or None."""
    h = _guide_headings(name)
    return None if h is None else set(h)


def guide_heading(name, anchor):
    """The heading text an anchor in docs/guides/<name> belongs to, or None."""
    return (_guide_headings(name) or {}).get(anchor)


def _target_problem(t, stages, keys, options):
    prefix, _, rest = t.partition(":")
    if prefix == "stage":
        return None if rest in stages else "no such stage"
    if prefix == "key":
        return None if rest in keys else "no such setting"
    if prefix == "option":
        sid, _, name = rest.partition(".")
        return None if name in options.get(sid, ()) else "no such stage option"
    if prefix == "page":
        return None if rest in PAGE_TARGETS else "not in PAGE_TARGETS"
    return "unknown prefix"


def problems(stages, keys, options, entries=None):
    """What is wrong with the registry, as sentences ([] when nothing is).

    `stages` are stage ids, `keys` setting paths, `options` {sid: [flag names
    without dashes]}. Used by tests/test_citations.py.
    """
    entries = load() if entries is None else entries
    stages, keys = set(stages), set(keys)
    options = {sid: set(v) for sid, v in options.items()}
    out, ids, anchors = [], set(), {}
    for i, e in enumerate(entries):
        eid = e.get("id", f"#{i}")
        missing = [f for f in REQUIRED if f not in e]
        if missing:
            out.append(f"{eid}: missing {', '.join(missing)}")
            continue
        if not _ID.match(eid):
            out.append(f"{eid}: id is not snake_case")
        if eid in ids:
            out.append(f"{eid}: id used twice")
        ids.add(eid)
        for field in ("short", "doi", "verified_by", "why", "guide"):
            v = e.get(field) or ""
            if any(ord(c) > 127 for c in v):
                out.append(f"{eid}: {field} is not plain ASCII")
        doi = e["doi"]
        if doi and (not _DOI.match(doi) or doi[-1] in ".,;:)]"):
            out.append(f"{eid}: DOI {doi!r} is not a bare DOI")
        why = e["why"]
        if len(why) > 160:
            out.append(f"{eid}: why is {len(why)} characters (at most 160)")
        if _TAG.search(why):
            out.append(f"{eid}: why holds HTML")
        if e["in_house"] and not e.get("guide"):
            out.append(f"{eid}: in-house entry without a guide link")
        if e.get("guide"):
            name, _, anchor = e["guide"].partition("#")
            if name not in anchors:
                anchors[name] = guide_anchors(name)
            if anchors[name] is None:
                out.append(f"{eid}: guide docs/guides/{name} does not exist")
            elif anchor and anchor not in anchors[name]:
                out.append(f"{eid}: guide anchor #{anchor} is no heading in {name}")
        if not isinstance(e["targets"], list):
            out.append(f"{eid}: targets is not a list")
            continue
        for t in e["targets"]:
            why_bad = _target_problem(t, stages, keys, options)
            if why_bad:
                out.append(f"{eid}: target {t}: {why_bad}")
    return out
