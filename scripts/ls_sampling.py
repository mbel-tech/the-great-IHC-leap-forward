"""The sampling workbook: read it, and join the study's animals to it.

The sheet is an Excel workbook (.xlsx) or a text table (.csv, .tsv, .txt),
comma, semicolon or tab separated; a text table has one sheet. A table pasted
from the clipboard is kept as a .tsv next to the study (`parse_text`,
`write_text`).

06b_join_sampling.py is the unblinding stage and the only one that writes what
this decides. Set up reads the same workbook early, with the same functions:
"Match the sheet" (app/sheet_match.py) is where the person says which column
is the animal and which hold the treatment, "Check workbook" runs the join and
"Shotgun groups" keeps its groups (app/shotgun_dialog.py). The check is only worth having
if it cannot disagree with the real join, so the reader and the matching live
here once. No config is read at import: the app imports this too, and its study
is not the process's LS_CONFIG.

The choice is the study's `sampling` block (ls_config):

    {"id_column": "Fish ID", "group_columns": ["treatment"],
     "ignore_columns": [], "match": "auto",
     "fill": [{"when": "brackish Tank", "is": ["303"], "set": "treatment",
               "to": "exercise"}]}

Columns are named by header text, compared with case and spacing ignored. A
study with no block whose sheet has the older-format headers gets `legacy_mapping`, which
is what 06b did before the choice existed.

    is_text(path)                     a .csv/.tsv/.txt table rather than a workbook
    parse_text(text)                  rows of a pasted or saved text table
    write_text(path, rows)            those rows as a .tsv
    sheet_names(path)                 the worksheets, in workbook order
    table(path, sheet)                (headers, data rows)
    mapping_for(saved, headers)       the saved choice, else the older-format one, else None
    guess(headers, rows, animals)     a starting choice for the window
    join(animals, headers, rows, m)   what 06b decides per animal
    check(path, animals, saved)       that join as a report, never raising
    workbook_path(cfg, options)       the workbook 06b reads
    words(report)                     the report as lines for a person
    group_key(report)                 groups.order / groups.by_animal from a check
    shotgun_state(cfg)                unasked / off / empty / on: the Shotgun choice
    shotgun_block(column, order, rep) the `shotgun` block a choice gives
    deck_groups(cfg)                  what the Shotgun deck is laid out by, BLINDED
    new_labels(groups)                {group: "Group A"...}, letters dealt at random
"""

import csv
import hashlib
import html
import io
import os
import random
import re
import zipfile

#: What 06b reads when its --xlsx is left empty: this file in the slides folder.
DEFAULT_NAME = "large scale exp sampling data.xlsx"

# Which tank means which treatment, in the older sheet format. The sheet states this
# itself on the rows written "303/304" and "307/308"; these are the same tanks
# named singly. Only legacy_mapping uses them, as fill rules.
EXERCISE_TANKS = {"303", "304", "307", "308"}
CONTROL_TANKS = {"305", "306", "309", "310"}

# The older sheet format's columns, by a prefix of the header cell after lower-casing and
# collapsing whitespace. 06b uses them to recognise an older-format sheet in a study that
# has made no choice; 06c finds the environment column 06b carried by its prefix.
COLUMN_PREFIX = {"fish": "fish id", "timepoint": "timepoint", "environment": "enviro",
                 "brackish_tank": "brackish tank", "sea_tank": "sea water tank",
                 "treatment": "treatment", "body_weight_g": "body weight",
                 "fork_length_cm": "fork length", "sex": "sex", "brain_for": "brain for",
                 "sliced_july_2025": "slicing ihc july 2025"}

#: File endings read as a text table rather than as an Excel workbook.
TEXT_ENDINGS = (".csv", ".tsv", ".tab", ".txt")

#: The name a table pasted from the clipboard is saved under, in the study folder.
PASTED_NAME = "sampling sheet (pasted).tsv"

#: Columns 06b writes itself, so a sheet column of the same name is not carried.
RESERVED = ("animal", "sheet_id", "treatment", "treatment_source")

#: How two or more treatment columns become one group label.
JOIN = " \u00b7 "

MATCHES = ("auto", "exact", "number")


def _norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def resolve_columns(header):
    """{key: column index} from the header row, or a SystemExit naming what is
    missing. Exactly one header cell may match each prefix."""
    cells = {i: _norm(v) for i, v in header.items()}
    out, bad = {}, []
    for key, prefix in COLUMN_PREFIX.items():
        hits = [i for i, v in cells.items() if v.startswith(prefix)]
        if len(hits) != 1:
            bad.append(f"{key} (header starting '{prefix}': {len(hits)} matches)")
        else:
            out[key] = hits[0]
    if bad:
        raise SystemExit("the sampling workbook's header does not match: " + "; ".join(bad))
    return out


def read_table(path):
    """(columns, data rows): the older sheet format with its header resolved (06c's reader)."""
    rows = read_sheet(path)
    if not rows:
        raise SystemExit(f"{path}: the first worksheet is empty")
    return resolve_columns(rows[0]), rows[1:]


def is_text(path):
    """True for a text table (.csv, .tsv, .tab, .txt), read by parse_text."""
    return os.path.splitext(str(path or ""))[1].lower() in TEXT_ENDINGS


def _delimiter(header):
    """Tab if the header line has one, else whichever of ; and , it has more of."""
    if "\t" in header:
        return "\t"
    return ";" if header.count(";") > header.count(",") else ","


def parse_text(text):
    """A text table (pasted, or a .csv/.tsv file's text) as a list of {column index: value}.

    The first line is the header, as in a worksheet. The separator is tab,
    semicolon or comma, taken from the header line; quoted cells may hold it.
    Blank lines are dropped. Raises ValueError when there is no header with two
    or more columns and at least one row under it, so a stray paste of a single
    word is refused rather than kept as a sheet.
    """
    text = str(text or "").lstrip("\ufeff")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise ValueError("there is no table: the text is empty")
    reader = csv.reader(io.StringIO("\n".join(lines)), delimiter=_delimiter(lines[0]))
    rows = []
    for cells in reader:
        row = {i: re.sub(r"\s+", " ", c).strip() for i, c in enumerate(cells)}
        if any(row.values()):
            rows.append({i: v for i, v in row.items() if v})
    header = rows[0] if rows else {}
    if len(header) < 2:
        raise ValueError("the first line has %d column heading%s; a sampling sheet needs "
                         "an ID column and at least one more, separated by tabs, "
                         "commas or semicolons" % (len(header), "" if len(header) == 1 else "s"))
    if len(rows) < 2:
        raise ValueError("there is a header line but no rows under it")
    return rows


def _read_text(path):
    raw = open(path, "rb").read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:          # Excel's "CSV" on Windows is the ANSI code page
        text = raw.decode("cp1252", errors="replace")
    try:
        return parse_text(text)
    except ValueError as exc:
        raise SystemExit(f"{os.path.basename(path)}: {exc}")


def write_text(path, rows):
    """Save rows ({column index: value}, header first) as a tab-separated file.

    Written to a temporary name and moved into place, so a half-written sheet
    is never what Set up or 06b reads.
    """
    width = max((max(r) + 1 for r in rows if r), default=0)
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\r\n")
        for r in rows:
            w.writerow([r.get(i, "") for i in range(width)])
    os.replace(tmp, path)
    return path


def read_sheet(path, sheet=None):
    """A worksheet (`sheet` by name, else the first) as a list of {column index: value}.

    A text table (is_text) is its one sheet, whatever `sheet` says.

    Parsed from the sheet XML directly. openpyxl would be the obvious tool and
    is not installed in the pipeline environment; this needs one sheet and no
    formulas, so it does not earn a dependency.
    """
    if is_text(path):
        return _read_text(path)
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        x = z.read("xl/sharedStrings.xml").decode("utf-8")
        for si in re.findall(r"<si>(.*?)</si>", x, re.S):
            shared.append(html.unescape(
                "".join(re.findall(r"<t[^>]*>(.*?)</t>", si, re.S))))

    def colnum(ref):
        n = 0
        for c in re.match(r"([A-Z]+)", ref).group(1):
            n = n * 26 + ord(c) - 64
        return n - 1

    sheets = sheet_names(path)
    member = sheets[0][1] if sheets else "xl/worksheets/sheet1.xml"
    if sheet is not None:
        named = [m for n, m in sheets if n == sheet]
        if not named:
            raise SystemExit(f"{os.path.basename(path)} has no worksheet '{sheet}'")
        member = named[0]
    rows = []
    x = z.read(member).decode("utf-8")
    # Excel writes an empty row, and a formatted blank cell, as a self-closing
    # tag (`<row r="5"/>`, `<c r="B2" s="3"/>`). Each pattern takes that form
    # first; read as an open tag it runs on to the NEXT closing tag and the
    # blank cell takes its neighbour's value - a blank treatment read as a tank.
    for r in re.findall(r"<row\b[^>]*?(?:/>|>(.*?)</row>)", x, re.S):
        out = {}
        for ref, attrs, body in re.findall(
                r'<c r="([A-Z]+\d+)"([^>]*?)(?:/>|>(.*?)</c>)', r, re.S):
            v = re.search(r"<v>(.*?)</v>", body, re.S)
            t = re.search(r't="([^"]*)"', attrs)
            if v is None:
                inline = re.findall(r"<t[^>]*>(.*?)</t>", body, re.S)
                val = html.unescape("".join(inline)) if inline else ""
            elif t and t.group(1) == "s":
                val = shared[int(v.group(1))]
            else:
                val = v.group(1)
            out[colnum(ref)] = html.unescape(str(val)).strip()
        rows.append(out)
    return rows


def workbook_path(cfg, options):
    """The workbook 06b reads: its --xlsx option, else DEFAULT_NAME in the slides folder.

    Here so Set up's check (app/workbook_check.py) and the app's out-of-date
    test (workflow.fingerprint) name the same file 06b opens.
    """
    chosen = (options or {}).get("--xlsx") or ""
    if chosen:
        return chosen
    source = (cfg or {}).get("source_dir") or ""
    return os.path.join(source, DEFAULT_NAME) if source else ""


def sheet_names(path):
    """[(name, member)] for every worksheet, in the order the workbook lists them.

    A text table has one, named after the file, with no member.
    """
    if is_text(path):
        return [(os.path.splitext(os.path.basename(path))[0], None)]
    z = zipfile.ZipFile(path)
    names = z.namelist()
    try:
        wb = z.read("xl/workbook.xml").decode("utf-8")
        rels = z.read("xl/_rels/workbook.xml.rels").decode("utf-8")
    except KeyError:
        return [("Sheet1", "xl/worksheets/sheet1.xml")] \
            if "xl/worksheets/sheet1.xml" in names else []
    target = {}
    for rel in re.findall(r"<Relationship\b[^>]*>", rels):
        rid = re.search(r'Id="([^"]+)"', rel)
        tgt = re.search(r'Target="([^"]+)"', rel)
        if rid and tgt:
            t = tgt.group(1).lstrip("/")
            target[rid.group(1)] = t if t.startswith("xl/") else "xl/" + t
    out = []
    for tag in re.findall(r"<sheet\b[^>]*>", wb):
        name = re.search(r'name="([^"]*)"', tag)
        rid = re.search(r'r:id="([^"]+)"', tag) or re.search(r'\bid="([^"]+)"', tag)
        member = target.get(rid.group(1)) if rid else None
        if name and member in names:
            out.append((html.unescape(name.group(1)), member))
    return out


def table(path, sheet=None):
    """(headers, data rows) of one worksheet: row 1 is the header.

    `headers` is a list, one per column up to the last one with a header, ""
    for an unnamed column. `sheet` is a worksheet name; None is the first.
    """
    rows = read_sheet(path, sheet)
    if not rows:
        raise SystemExit(f"{os.path.basename(path)}: the worksheet is empty")
    first = rows[0]
    width = max(first) + 1 if first else 0
    return [first.get(i, "") for i in range(width)], rows[1:]


def column(headers, name):
    """The index of the header `name` (case and spacing ignored), or None."""
    want = _norm(name)
    hits = [i for i, h in enumerate(headers) if _norm(h) == want and want]
    return hits[0] if hits else None


def slug(header):
    """A header as a CSV column name: lower case, `_` for anything else."""
    return re.sub(r"[^a-z0-9]+", "_", _norm(header)).strip("_") or "column"


def _id_text(v):
    """A sheet ID as text: Excel stores 22 as "22" or "22.0"."""
    v = re.sub(r"\s+", " ", str(v or "")).strip()
    return v[:-2] if re.fullmatch(r"\d+\.0", v) else v


def _number(v):
    """The one number in an ID ("AN14" -> "14", "014" -> "14"), else "".

    Only a single run of digits is a number. Joining every digit read
    "Tank 3 fish 1" as fish 31, and "AN2-1" as 21: a row matched to an animal
    it does not name. Two runs are not one ID, so they match nobody by number.
    """
    runs = re.findall(r"\d+", v or "")
    return str(int(runs[0])) if len(runs) == 1 else ""


def match_ids(values, animals, how="auto"):
    """({animal: row index}, rule used, duplicated ids) for one ID column.

    `values` is the column, one per data row. exact: the cell is the animal's
    name (case ignored). number: the digits agree, so 14 is AN14. auto: exact
    if that matches anyone, else number. A cell that names an animal twice is
    a duplicate and matches nobody: two rows for one animal cannot both be it.
    """
    animals = list(animals)
    rules = ("exact", "number") if how == "auto" else (how,)
    best = ({}, rules[0], [])
    for rule in rules:
        key = (lambda v: _id_text(v).lower()) if rule == "exact" else \
            (lambda v: _number(_id_text(v)))
        rows = {}
        for i, v in enumerate(values):
            k = key(v)
            if k:
                rows.setdefault(k, []).append(i)
        found, dup = {}, []
        for a in animals:
            hit = rows.get(key(a), [])
            if len(hit) == 1:
                found[a] = hit[0]
            elif hit:
                dup.append(a)
        if found or dup:
            return found, rule, dup
    return best


def shared_rows(found, values):
    """[(sheet ID, [animals])] for each row that more than one animal matched.

    The other half of match_ids's duplicate: by number AN1 and AN01 are both
    row "1", and AN14 and AN14b both row "14". One row is one animal, so a row
    two animals claim is the sheet's word for neither, and the join refuses
    them as it refuses an animal on two rows.
    """
    by_row = {}
    for a, i in found.items():
        by_row.setdefault(i, []).append(a)
    return sorted(((_id_text(values[i]), sorted(names)) for i, names in by_row.items()
                   if len(names) > 1), key=lambda t: (_number(t[0]) == "", len(t[0]), t[0]))


def legacy_mapping(headers):
    """The older sheet format's choice, as 06b made it before there was one; None if not that sheet."""
    try:
        col = resolve_columns(dict(enumerate(headers)))
    except SystemExit:
        return None
    tank, treat = headers[col["brackish_tank"]], headers[col["treatment"]]
    return {"id_column": headers[col["fish"]], "group_columns": [treat],
            "ignore_columns": [], "match": "number", "lowercase": True,
            "fill": [{"when": tank, "is": sorted(EXERCISE_TANKS), "set": treat,
                      "to": "exercise"},
                     {"when": tank, "is": sorted(CONTROL_TANKS), "set": treat,
                      "to": "control"}]}


def mapping_for(saved, headers):
    """The choice to use: the study's own, else the older-format one if this is the older sheet format."""
    if saved and saved.get("id_column"):
        return saved
    return legacy_mapping(headers)


def problems(mapping, headers):
    """Headers the choice names that the sheet does not have, as sentences."""
    out = []
    if not mapping or not mapping.get("id_column"):
        return ["no animal ID column is chosen"]
    if not mapping.get("group_columns"):
        out.append("no treatment column is chosen")
    named = [mapping["id_column"]] + list(mapping.get("group_columns") or []) + \
        [h for r in mapping.get("fill") or [] for h in (r.get("when"), r.get("set"))]
    gone = sorted({h for h in named if h and column(headers, h) is None})
    if gone:
        out.append("the sheet has no column %s" % ", ".join("'%s'" % h for h in gone))
    if mapping.get("match", "auto") not in MATCHES:
        out.append("match must be one of %s" % ", ".join(MATCHES))
    return out


def guess(headers, rows, animals):
    """A starting choice: the ID column that matches most animals, and a treatment column.

    The ID column is the one with the most animals matched (exact before by
    number on a tie); the treatment column is the first other header that
    starts with treatment, group or condition. Either may be None.
    """
    animals = list(animals)
    best, score = None, (0, 0)
    for i, h in enumerate(headers):
        if not h:
            continue
        found, rule, _dup = match_ids([r.get(i, "") for r in rows], animals)
        s = (len(found), rule == "exact")
        if s > score:
            best, score = h, s
    groups = [h for h in headers if h and h != best
              and re.match(r"(treatment|group|condition)", _norm(h))][:1]
    return {"id_column": best, "group_columns": groups, "ignore_columns": [],
            "match": "auto", "fill": []}


def join(animals, headers, rows, mapping):
    """What 06b decides for each animal, as a dict; writes nothing.

    `missing` are animals with no row (06b stops on any), `duplicate` those
    whose ID is on two rows, `shared` the rows two or more animals match
    ([(sheet ID, [animals])], 06b stops on these too), `meta` a row per
    matched animal. A group is the
    treatment cells joined with JOIN; a blank cell is filled by the first fill
    rule that fits, else the animal is in `unresolved` with no group.
    """
    bad = problems(mapping, headers)
    if bad:
        raise SystemExit("the sampling sheet cannot be joined: " + "; ".join(bad))
    animals = list(animals)
    idc = column(headers, mapping["id_column"])
    gcols = [column(headers, h) for h in mapping["group_columns"]]
    ignore = {column(headers, h) for h in mapping.get("ignore_columns") or []}
    keep = [i for i, h in enumerate(headers)
            if h and i != idc and i not in ignore and slug(h) not in RESERVED]
    names, seen = {}, set()
    for i in keep:                        # two headers with one slug: number the second
        n, k = slug(headers[i]), 2
        while n in seen:
            n, k = "%s_%d" % (slug(headers[i]), k), k + 1
        names[i] = n
        seen.add(n)
    values = [r.get(idc, "") for r in rows]
    found, rule, dup = match_ids(values, animals, mapping.get("match", "auto"))
    shared = shared_rows(found, values)
    for _sid, who in shared:            # not `names`: that is the column-name table
        for a in who:
            found.pop(a, None)

    def _is(v):
        # A string is one value: iterated, "303" was the set {"3", "0"}.
        return [v] if isinstance(v, (str, int, float)) else list(v or [])
    fill = [dict(r, when_i=column(headers, r["when"]), set_i=column(headers, r["set"]),
                 values={_id_text(v).lower() for v in _is(r.get("is"))})
            for r in mapping.get("fill") or []]
    low = bool(mapping.get("lowercase"))
    meta, unresolved = {}, []
    for a in animals:
        if a not in found:
            continue
        r = rows[found[a]]
        cells, src = [], "sheet"
        for g in gcols:
            v = re.sub(r"\s+", " ", str(r.get(g, "") or "")).strip()
            if not v:
                for f in fill:
                    if f["set_i"] == g and \
                            _id_text(r.get(f["when_i"], "")).lower() in f["values"]:
                        v, src = f["to"], "rule"
                        break
            cells.append(v.lower() if low else v)
        group = JOIN.join(cells) if all(cells) else ""
        if not group:
            src = "unresolved"
            unresolved.append((a, ", ".join("%s: %s" % (headers[g], r.get(g, "") or "blank")
                                            for g in gcols)))
        meta[a] = {"animal": a, "sheet_id": _id_text(r.get(idc, "")),
                   "treatment": group, "treatment_source": src,
                   **{names[i]: str(r.get(i, "") or "") for i in keep}}
    ids = {_id_text(r.get(idc, "")) for r in rows} - {""}
    used = {meta[a]["sheet_id"] for a in meta} | {sid for sid, _names in shared}
    claimed = {a for _sid, who in shared for a in who}
    return {"rule": rule, "missing": [a for a in animals if a not in found and a not in dup
                                      and a not in claimed],
            "duplicate": dup, "shared": shared, "meta": meta, "unresolved": unresolved,
            "unused_ids": sorted(ids - used, key=lambda v: (_number(v) == "", len(v), v))}


def check(path, animals, saved=None, sheet=None):
    """06b's join of `animals` ({animal: slide count}) to the workbook at `path`.

    Never raises and never writes: a workbook that cannot be read, or a choice
    it cannot be joined by, is the report's `error`.
    """
    animals = dict(animals or {})
    rep = {"path": path, "error": None, "animals": len(animals), "matched": [],
           "slides": sum(animals.values()), "slides_matched": 0, "missing": [],
           "duplicate": [], "shared": [], "blank": [], "from_rule": [], "groups": {},
           "by_animal": {}, "rule": None, "unused_ids": [], "mapping": None}
    if not path or not os.path.isfile(path):
        rep["error"] = f"no workbook at {path}" if path else "no workbook chosen"
        return rep
    sheet = sheet or (saved or {}).get("sheet") or None
    try:
        headers, rows = table(path, sheet)
    except SystemExit as exc:
        rep["error"] = str(exc)
        return rep
    except (OSError, KeyError, ValueError, IndexError, zipfile.BadZipFile,
            UnicodeDecodeError, csv.Error) as exc:
        rep["error"] = f"{os.path.basename(path)} could not be read as a workbook ({exc})"
        return rep
    mapping = mapping_for(saved, headers)
    if mapping is None:
        rep["error"] = ("the animal and treatment columns are not chosen yet: use "
                        "Set up > Slides > Match the sheet")
        return rep
    rep["mapping"] = mapping
    names = sorted(animals, key=lambda a: (int(_number(a) or 0), a))
    try:
        j = join(names, headers, rows, mapping)
    except SystemExit as exc:
        rep["error"] = str(exc)
        return rep
    rep.update(rule=j["rule"], missing=j["missing"], duplicate=j["duplicate"],
               shared=j["shared"], blank=list(j["unresolved"]), unused_ids=j["unused_ids"])
    for a, m in j["meta"].items():
        if not m["treatment"]:
            continue
        rep["matched"].append(a)
        rep["by_animal"][a] = m["treatment"]
        rep["slides_matched"] += animals[a]
        rep["groups"][m["treatment"]] = rep["groups"].get(m["treatment"], 0) + 1
        if m["treatment_source"] == "rule":
            rep["from_rule"].append(a)
    return rep


def group_key(rep):
    """The `groups` block a check gives: {"order": [...], "by_animal": {...}}.

    What the Shotgun deck (04l) lays slides out by, so a deck can be built
    before Unblind. The order is alphabetical, which puts "control" on the left
    of every slide; groups.order in the settings changes it. Only animals that
    got a group are in it: an unresolved one is left out, never guessed at.
    Empty when the check failed or matched nobody.
    """
    if rep.get("error") or not rep.get("by_animal"):
        return {"order": [], "by_animal": {}}
    by_animal = dict(rep["by_animal"])
    return {"order": sorted(set(by_animal.values())), "by_animal": by_animal}


# ---- the Shotgun deck's own groups --------------------------------------------
#
# `groups.order` / `groups.by_animal` are the study's treatment key: 06c reads
# them as each animal's treatment and stops if they disagree with what 06b
# joined, 05c balances its run by them, and the app takes a filled one to mean
# the study is unblinded. The Shotgun deck needs something narrower - ONE of the
# treatment columns, and the groups the person wants side by side, in their
# order - so it has a block of its own and the key is left whole:
#
#     "shotgun": {"use": true, "column": "treatment",
#                 "order": ["control", "exercise"], "by_animal": {...}}
#     "shotgun": {"use": false}        asked, and the study is not using Shotgun
#
# No block at all is a study from before the question existed.

UNASKED, OFF, EMPTY, ON = "unasked", "off", "empty", "on"


def _clean_key(order, by_animal):
    """(order, by_animal) with blanks, `_notes` and animals outside the order dropped."""
    order = [g for g in order or [] if g]
    by_animal = {a: g for a, g in (by_animal or {}).items()
                 if g and not str(a).startswith("_") and (not order or g in order)}
    return order, by_animal


def shotgun_state(cfg):
    """Where the study stands on the Shotgun question.

    UNASKED - no `shotgun` block: the question has never been put.
    OFF     - asked, and the answer was that Shotgun is not used.
    EMPTY   - the answer was yes but the groups are not here: what a copy shared
              as blinded arrives as, since it carries the choice and not the key.
    ON      - the deck has its groups.
    """
    block = (cfg or {}).get("shotgun")
    if not isinstance(block, dict) or "use" not in block:
        return UNASKED
    if not block.get("use"):
        return OFF
    order, by_animal = _clean_key(block.get("order"), block.get("by_animal"))
    return ON if order and by_animal else EMPTY


def shotgun_block(column, order, rep, labels=None):
    """The `shotgun` block for a choice: `column`'s groups in `order`, from that column's check.

    `rep` is the check run with `column` as the only treatment column, so its
    by_animal is that column's value per animal (fill rules applied). Animals in
    a group that was not picked are left out; the deck skips them. `labels` is
    the blinded name of each group ({group: "Group A"}); a group without one is
    dealt a letter that is free.
    """
    order = [g for g in order if g]
    return {"use": True, "column": column, "order": order,
            "by_animal": {a: g for a, g in (rep.get("by_animal") or {}).items()
                          if g in order},
            "labels": complete_labels(order, labels)}


# ---- blinded names ------------------------------------------------------------
#
# The deck is used to choose ROIs while the study is still blind, so nothing a
# person sees on it or about it names a group: the panels are "Group A",
# "Group B"... The letters are DEALT AT RANDOM, not in alphabetical order of the
# real names - "CD" before "CO" or "control" before "exercise" would otherwise
# give the game away to anyone who knows the design. The deal is kept with the
# choice (`shotgun.labels`, real name -> label) so the same group keeps its
# letter on every deck of the study. A study with no deal kept (one from before
# this existed, or one whose deck still runs off `groups.*`) gets a fixed deal
# from a hash of its key: the same every run, and no easier to read than the
# random one.

def label(i):
    """"Group A", "Group B"... "Group Z", then "Group 27"..."""
    return "Group " + (chr(ord("A") + i) if i < 26 else str(i + 1))


def new_labels(groups, rng=None):
    """{group: label} for `groups`, the letters dealt in a random order."""
    groups = sorted({g for g in groups if g})
    letters = [label(i) for i in range(len(groups))]
    (rng or random.SystemRandom()).shuffle(letters)
    return dict(zip(groups, letters))


def complete_labels(groups, labels=None, seed=""):
    """`labels` kept where valid, every other group of `groups` dealt a free letter.

    A letter is never given twice. Without `seed` the free letters are dealt at
    random; with one they are dealt by a hash of the seed and the group, so the
    same study gets the same deal every run."""
    groups = [g for g in groups if g]
    out, used = {}, set()
    for g in groups:
        lab = (labels or {}).get(g)
        if isinstance(lab, str) and lab and lab not in used:
            out[g] = lab
            used.add(lab)
    rest = [g for g in groups if g not in out]
    if rest:
        if seed:
            rest.sort(key=lambda g: hashlib.sha256(
                (seed + "\x00" + g).encode("utf-8")).hexdigest())
        else:
            random.SystemRandom().shuffle(rest)
        free = [label(i) for i in range(len(groups) + len(used)) if label(i) not in used]
        for g, lab in zip(rest, free):
            out[g] = lab
    return out


def _label_rank(lab):
    tail = lab[len("Group "):]
    return (0, ord(tail)) if len(tail) == 1 and tail.isalpha() else (1, int(tail) if tail.isdigit() else 0)


def deal_seed(cfg, groups):
    """The seed of a study's fixed deal: its name and its set of groups.

    Not its animals, which grow as slides are added: a deal that moved with
    them would swap the letters between two decks of the same study."""
    name = (((cfg or {}).get("study") or {}).get("name") or "") if isinstance(
        (cfg or {}).get("study"), dict) else ""
    return "study=" + str(name) + "|" + "|".join(sorted({g for g in groups if g}))


def deck_groups(cfg):
    """{"order", "by_animal", "off"}: what the Shotgun deck (04l) is laid out by.

    BLINDED: every group is its label ("Group A"...), never its name, so the
    page, the deck, its manifest and 04l's log cannot show a treatment.

    The `shotgun` block when it has groups. A study that said no gets nothing
    and `off` True, so the page can say that rather than "no groups". A study
    with no block, or a choice whose groups are not here, falls back to
    `groups.*` - which is what every study from before the choice existed has,
    and must keep working with.
    """
    cfg = cfg or {}
    state = shotgun_state(cfg)
    if state == OFF:
        return {"order": [], "by_animal": {}, "off": True}
    labels = None
    if state == ON:
        order, by_animal = _clean_key(cfg["shotgun"].get("order"),
                                      cfg["shotgun"].get("by_animal"))
        labels = cfg["shotgun"].get("labels")
    else:
        groups = cfg.get("groups") or {}
        order = [g for g in groups.get("order") or [] if g]
        by_animal = {a: g for a, g in (groups.get("by_animal") or {}).items()
                     if g and not str(a).startswith("_")}
    return blind(order, by_animal, labels,
                 seed=deal_seed(cfg, list(order) + list(by_animal.values())))


def blind(order, by_animal, labels=None, seed="-"):
    """{"order", "by_animal", "off"} with every group named by its label only.

    With a kept deal (`labels`, made in the blinded Shotgun window) the order
    is the left-to-right the person chose there, among labels. Without one the
    order came from the real names - alphabetical, or picked while seeing them -
    so it would give the deal away: the panels then run A, B, C... instead.
    Groups without a kept label get the study's fixed deal."""
    kept = labels if isinstance(labels, dict) and labels else None
    groups = list(order) + [g for g in by_animal.values() if g not in order]
    lab = complete_labels(groups, kept, seed=seed or "-")
    shown = [lab[g] for g in order]
    if not kept or any(g not in kept for g in order):
        shown = sorted(shown, key=_label_rank)
    return {"order": shown,
            "by_animal": {a: lab[g] for a, g in by_animal.items()},
            "off": False}


def words(rep):
    """The report as lines a person reads, the most important first."""
    if rep["error"]:
        return ["The workbook cannot be used: " + rep["error"] + "."]
    out = ["%d of %d animals (%d of %d slides) matched to a group."
           % (len(rep["matched"]), rep["animals"], rep["slides_matched"], rep["slides"])]
    if rep.get("rule"):
        out.append("IDs matched %s." % ("by name" if rep["rule"] == "exact" else "by number"))
    if rep["groups"]:
        # How many, never which: the names are the treatment, and this is shown
        # while the study is still blind.
        out.append("%d treatment group%s found." % (len(rep["groups"]),
                                                     "" if len(rep["groups"]) == 1 else "s"))
    if rep["missing"]:
        out.append("No row in the sheet for %s: Unblind stops on these."
                   % ", ".join(rep["missing"]))
    if rep.get("duplicate"):
        out.append("On two or more rows: %s. Fix the sheet; these match nothing."
                   % ", ".join(rep["duplicate"]))
    if rep.get("shared"):
        out.append("One row for two or more animals: %s. Fix the sheet; these match "
                   "nothing." % "; ".join("row %s is %s" % (sid, " and ".join(names))
                                          for sid, names in rep["shared"]))
    if rep["blank"]:
        out.append("Blank treatment, and no rule fills it: %s. Left without a group."
                   % "; ".join("%s (%s)" % (a, why) for a, why in rep["blank"]))
    if rep.get("from_rule"):
        out.append("Blank treatment filled by a rule: %s." % ", ".join(rep["from_rule"]))
    return out
