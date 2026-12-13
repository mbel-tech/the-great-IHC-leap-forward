"""Workbook columns by name, groups checked against the unblinding, 12 shapes.

Run:  python tests/test_join_metadata.py
"""

import sys
import csv
import importlib.util
import os
import re
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SCRIPTS = os.path.join(REPO, "scripts")

# This suite imports stage modules, which read config at import. Without a
# config of its own it would fall through to the operator's live study and
# then pass or fail on their data. See tests/_fixture.py.
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from _fixture import use_temp_study  # noqa: E402

STUDY = use_temp_study()


def load(name, fname):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SCRIPTS, fname))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fails = 0


def chk(label, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(("ok   " if ok else "FAIL ") + label.ljust(54) + f" {got!r}"
          + ("" if ok else f"   want {want!r}"))


B = load("b", "06b_join_sampling.py")
# A sampling sheet header, and the choice a study saves for it in config.json.
LIVE = {0: "Fish ID", 1: "timepoint", 2: "environment", 3: "Tank", 4: "treatment",
        5: "Body weight(g)", 6: "notes"}
SAVED = {"id_column": "Fish ID", "group_columns": ["treatment"], "ignore_columns": [],
         "match": "number", "lowercase": True,
         "fill": [{"when": "Tank", "is": ["21", "22"], "set": "treatment", "to": "exercise"},
                  {"when": "Tank", "is": ["23", "24"], "set": "treatment", "to": "control"}]}
# Excel writes a formatted blank cell, and an empty row, as self-closing tags.
# Read as an open tag, the blank cell swallowed its neighbour's value (a blank
# treatment took the tank number) and the empty row swallowed the next row.
import zipfile  # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    book = os.path.join(tmp, "s.xlsx")
    sheet_xml = (
        '<worksheet><sheetData>'
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c>'
        '<c r="C1" t="s"><v>2</v></c></row>'
        '<row r="2"><c r="A2"><v>7</v></c><c r="B2" s="3"/><c r="C2"><v>21</v></c></row>'
        '<row r="3" spans="1:3"/>'
        '<row r="4"><c r="A4"><v>8</v></c><c r="B4" t="inlineStr"><is><t>EX</t></is></c>'
        '<c r="C4"><v>31</v></c></row>'
        '</sheetData></worksheet>')
    with zipfile.ZipFile(book, "w") as z:
        z.writestr("xl/sharedStrings.xml",
                   "<sst><si><t>Fish ID</t></si><si><t>treatment</t></si>"
                   "<si><t>Tank</t></si></sst>")
        z.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    rows = B.read_sheet(book)
    chk("a styled blank cell stays blank", rows[1].get(1, ""), "")
    chk("...and its neighbour keeps its value", rows[1].get(2), "21")
    chk("an empty row is its own (empty) row", rows[2], {})
    chk("...and the row after it is read whole", rows[3], {0: "8", 1: "EX", 2: "31"})


C = load("c", "06c_excel_dataset.py")
tmp = tempfile.mkdtemp(prefix="meta_")
try:
    meta = os.path.join(tmp, "animal_metadata.csv")
    chk("no metadata yet: config stands", C.resolve_groups({"AN1": "control"}, meta), {"AN1": "control"})
    with open(meta, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["animal", "treatment"])
        w.writeheader()
        w.writerows([{"animal": "AN1", "treatment": "control"}, {"animal": "AN2", "treatment": "exercise"}])
    chk("agreement: metadata fills what config lacks",
        C.resolve_groups({"AN1": "control"}, meta), {"AN1": "control", "AN2": "exercise"})
    msg = ""
    try:
        C.resolve_groups({"AN1": "exercise"}, meta)
    except SystemExit as exc:
        msg = str(exc)
    chk("disagreement fails and names the animal", "AN1" in msg and "06b" in msg, True)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

with open(os.path.join(REPO, "analysis", "plot_roi_figures.R"), encoding="utf-8") as fh:
    r_src = fh.read()
# SHAPE IS NO LONGER PER ANIMAL, and these three checks had to move with it.
#
# They used to read a 12-entry `SHAPES` palette and assert that `animal_shapes`
# STOPS rather than recycling, because recycling was silent: a thirteenth
# animal reused the first animal's shape and two animals on one panel became
# indistinguishable with nothing said. The operator replaced the whole palette
# with one shape for every point on 2026-09-07 (plot_roi_figures.R:130-141) and
# separates the arms by colour instead, so `SHAPES` and `animal_shapes` are
# gone - and this file kept searching for them, which is why it failed with
# `'NoneType' object has no attribute 'group'` rather than a named assertion.
#
# One shape cannot recycle, so what is worth guarding now is that a per-animal
# shape scale has not come BACK without its overflow check coming back too.
chk("one shape for every point",
    bool(re.search(r"^PT_SHAPE <- \d+$", r_src, re.M)), True)
chk("no per-animal shape palette is left behind", "animal_shapes" in r_src, False)
chk("...and nothing recycles a scale to fit", "rep_len" in r_src, False)

# ---- Check workbook: 06b's matching, run early and writing nothing ---------
# Set up's "Check workbook" is the same join 06b makes at Unblind, so it must
# read with 06b's own functions - two readers would let the check pass a
# workbook the join then refuses.
S = load("ls_sampling", "ls_sampling.py")


def _where(fn):
    """The file a function is defined in: one reader, wherever it is imported from."""
    return os.path.basename(fn.__code__.co_filename)


chk("06b reads the sheet with the shared reader",
    _where(B.read_sheet), _where(S.read_sheet))
chk("...and 06c's reader is the same one",
    _where(C.G6B.read_sheet), _where(S.read_sheet))

import openpyxl  # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    book = os.path.join(tmp, "sampling.xlsx")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append([LIVE[i] for i in range(len(LIVE))])

    def fish_row(fid, treatment, tank, sliced="x"):
        row = [None] * len(LIVE)
        row[0], row[1], row[3], row[4] = fid, 1, tank, treatment
        return row
    ws.append(fish_row(1, "control", "23"))
    ws.append(fish_row(2, "exercise", "21"))
    ws.append(fish_row(3, None, "22"))           # blank, the tank recovers it
    ws.append(fish_row(4, None, "99"))           # blank, and no tank says
    wb.save(book)
    before = sorted(os.listdir(tmp))
    rep = S.check(book, {"AN1": 2, "AN2": 2, "AN3": 1, "AN4": 1, "AN9": 3}, SAVED)
    chk("check: no error on a readable workbook", rep["error"], None)
    chk("check: the saved choice's matching rule", rep["rule"], "number")
    chk("check: fish matched to a group", sorted(rep["matched"]), ["AN1", "AN2", "AN3"])
    chk("check: ...and the slides they cover", rep["slides_matched"], 5)
    chk("check: a fish with no row is named", rep["missing"], ["AN9"])
    chk("check: a blank group no rule fills is named", [a for a, _w in rep["blank"]], ["AN4"])
    chk("check: a group filled by the tank rule is said so", rep["from_rule"], ["AN3"])
    chk("check: groups counted as 06b would write them", rep["groups"],
        {"control": 1, "exercise": 2})
    chk("check: nothing written beside the workbook", sorted(os.listdir(tmp)), before)
    chk("group_key: the Shotgun key holds only fish with a group",
        S.group_key(rep), {"order": ["control", "exercise"],
                           "by_animal": {"AN1": "control", "AN2": "exercise",
                                         "AN3": "exercise"}})
    chk("group_key: a failed check gives no key",
        S.group_key({"error": "x", "by_animal": {"AN1": "control"}}),
        {"order": [], "by_animal": {}})
    lines = S.words(rep)
    chk("check: the words name the missing fish", any("AN9" in ln for ln in lines), True)
    rep = S.check(book, {"AN1": 1})
    chk("check: no choice saved says to choose the columns",
        "Match the sheet" in (rep["error"] or ""), True)
    # 06b's own join of the same rows gives the same groups, with sources.
    headers, rows = S.table(book)
    j = S.join(["AN1", "AN2", "AN3", "AN4"], headers, rows, SAVED)
    chk("06b's join and the check agree on every group",
        {a: (x["treatment"], x["treatment_source"]) for a, x in j["meta"].items()},
        {"AN1": ("control", "sheet"), "AN2": ("exercise", "sheet"),
         "AN3": ("exercise", "rule"), "AN4": ("", "unresolved")})
    chk("...every other column carried under its header",
        {"timepoint", "tank", "environment"} <= set(j["meta"]["AN1"]), True)
    chk("...and the ID column as sheet_id", j["meta"]["AN1"]["sheet_id"], "1")

print("--- any sheet: the columns are chosen ---")
with tempfile.TemporaryDirectory() as tmp:
    book = os.path.join(tmp, "other.xlsx")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "notes"
    ws.append(["nothing here"])
    ws2 = wb.create_sheet("animals")
    ws2.append(["Animal", "Diet", "Week", "Weight", "Comment"])
    ws2.append(["AN1", "High", 1, 3.5, "ok"])
    ws2.append(["an2", "Low", 1, 3.1, ""])
    ws2.append(["AN3", "High", 2, 2.9, "x"])
    ws2.append(["AN4", "", 2, 3.0, ""])
    ws2.append(["AN63", "Low", 1, 3.0, ""])
    wb.save(book)
    chk("sheet_names: every worksheet, in order", [n for n, _m in S.sheet_names(book)],
        ["notes", "animals"])
    headers, rows = S.table(book, "animals")
    chk("table: the header row", headers, ["Animal", "Diet", "Week", "Weight", "Comment"])
    rep = S.check(book, {"AN1": 1, "AN2": 1})
    chk("no choice saved: says to choose the columns",
        "Match the sheet" in (rep["error"] or ""), True)
    g = S.guess(headers, rows, ["AN1", "AN2", "AN3"])
    chk("guess: the column that matches the animals is the ID", g["id_column"], "Animal")
    chk("guess: no treatment-like header, none guessed", g["group_columns"], [])
    m = {"id_column": "animal", "group_columns": ["Diet", "Week"],
         "ignore_columns": ["Comment"], "match": "auto", "fill": [], "sheet": "animals"}
    j = S.join(["AN1", "AN2", "AN3", "AN4", "AN9"], headers, rows, m)
    chk("exact match, case ignored", j["rule"], "exact")
    chk("two treatment columns make one group",
        {a: x["treatment"] for a, x in j["meta"].items()},
        {"AN1": "High \u00b7 1", "AN2": "Low \u00b7 1", "AN3": "High \u00b7 2", "AN4": ""})
    chk("...an animal with no row is missing", j["missing"], ["AN9"])
    chk("...a sheet ID with no slide is listed", j["unused_ids"], ["AN63"])
    chk("...Ignore keeps a column out of the results", "comment" in j["meta"]["AN1"], False)
    chk("...Keep carries it", j["meta"]["AN1"]["weight"], "3.5")
    m["fill"] = [{"when": "Weight", "is": ["3"], "set": "Diet", "to": "Low"}]
    j = S.join(["AN4"], headers, rows, m)
    chk("a fill rule gives the blank cell its value",
        (j["meta"]["AN4"]["treatment"], j["meta"]["AN4"]["treatment_source"]),
        ("Low \u00b7 2", "rule"))
    m2 = dict(m, id_column="Gone")
    rep = S.check(book, {"AN1": 1}, m2)
    chk("a renamed header is named, not guessed", "'Gone'" in (rep["error"] or ""), True)
    found, rule, dup = S.match_ids(["7", "7.0", "8"], ["AN7", "AN8"], "number")
    chk("an ID on two rows matches nobody", (sorted(found), dup), (["AN8"], ["AN7"]))
    found, rule, _d = S.match_ids(["14", "15"], ["AN14"], "auto")
    chk("auto falls back to the number when no name matches", (found, rule),
        ({"AN14": 0}, "number"))

with tempfile.TemporaryDirectory() as tmp:
    junk = os.path.join(tmp, "junk.xlsx")
    open(junk, "wb").write(b"not a workbook")
    rep = S.check(junk, {"AN1": 1})
    chk("check: an unreadable workbook is an error, not a crash",
        bool(rep["error"]) and rep["matched"] == [], True)
    rep = S.check(os.path.join(tmp, "nope.xlsx"), {"AN1": 1})
    chk("check: a missing workbook says so", "no workbook" in (rep["error"] or ""), True)
    wb = openpyxl.Workbook()
    wb.active.append(["Fish ID", "something else"])
    odd = os.path.join(tmp, "odd.xlsx")
    wb.save(odd)
    rep = S.check(odd, {"AN1": 1})
    chk("check: a sheet with no choice saved asks for the columns",
        "Match the sheet" in (rep["error"] or ""), True)

print("--- 06b itself, end to end ---")
with tempfile.TemporaryDirectory() as tmp:
    book = os.path.join(tmp, "sampling.xlsx")
    wb = openpyxl.Workbook()
    wb.active.append([LIVE[i] for i in range(len(LIVE))])
    for fid, tr, tank in ((1, "control", "23"), (2, None, "21")):
        row = [None] * len(LIVE)
        row[0], row[1], row[3], row[4] = fid, 1, tank, tr
        wb.active.append(row)
    wb.save(book)
    os.makedirs(os.path.dirname(B.MEAS_CSV), exist_ok=True)
    with open(B.MEAS_CSV, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["animal", "roi_kind", "value"])
        w.writeheader()
        w.writerows([{"animal": "AN1", "roi_kind": "roi", "value": "1"},
                     {"animal": "AN2", "roi_kind": "roi", "value": "2"}])
    argv = sys.argv
    sys.argv = ["06b"]
    try:
        code = B.main()
    finally:
        sys.argv = argv
    chk("06b with no workbook chosen stops", code, 1)
    sys.argv = ["06b", "--xlsx", book]
    B.CONFIG["sampling"] = SAVED
    try:
        code = B.main()
    finally:
        sys.argv = argv
        B.CONFIG.pop("sampling", None)
    chk("06b with the study's saved choice runs", code, 0)
    with open(B.META_CSV, newline="", encoding="utf-8") as fh:
        got = {r["animal"]: (r["treatment"], r["treatment_source"]) for r in csv.DictReader(fh)}
    chk("...and writes the groups, the blank one filled by its tank", got,
        {"AN1": ("control", "sheet"), "AN2": ("exercise", "rule")})
    with open(B.DATASET_CSV, newline="", encoding="utf-8") as fh:
        ds = list(csv.DictReader(fh))
    chk("...the dataset carries the group and the sheet's columns",
        (ds[1]["treatment"], "timepoint" in ds[1]), ("exercise", True))
    sys.argv = ["06b", "--xlsx", book]
    B.CONFIG["sampling"] = {"id_column": "Fish ID", "group_columns": ["treatment"],
                            "match": "exact", "fill": []}
    try:
        code = B.main()
    finally:
        sys.argv = argv
        B.CONFIG.pop("sampling", None)
    chk("a saved choice that matches no animal stops 06b", code, 1)


def run_06b(book, sampling, by_animal=None):
    """06b's exit code and its last printed line, on `book` with this choice."""
    import contextlib
    import io
    argv, out = sys.argv, io.StringIO()
    sys.argv = ["06b", "--xlsx", book]
    B.CONFIG["sampling"] = sampling
    B.CONFIG["groups"] = {"order": [], "by_animal": dict(by_animal or {})}
    if os.path.exists(B.META_CSV):
        os.remove(B.META_CSV)
    try:
        with contextlib.redirect_stdout(out):
            code = B.main()
    finally:
        sys.argv = argv
        B.CONFIG.pop("sampling", None)
        B.CONFIG.pop("groups", None)
    lines = [ln for ln in out.getvalue().splitlines() if ln.strip()]
    return code, (lines[-1] if lines else "")


print("--- 06b refuses a join that would put an animal in the wrong group ---")
with tempfile.TemporaryDirectory() as tmp:
    with open(B.MEAS_CSV, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["animal", "roi_kind", "value"])
        w.writeheader()
        w.writerows([{"animal": a, "roi_kind": "roi", "value": "1"}
                     for a in ("AN1", "AN01", "AN2")])
    book = os.path.join(tmp, "s.xlsx")
    wb = openpyxl.Workbook()
    for r in (["Fish", "Group", "Tank", "Sex"], [1, "control", 23, "F"],
              [2, "exercise", 21, "M"]):
        wb.active.append(r)
    wb.save(book)
    choice = {"id_column": "Fish", "group_columns": ["Group"], "match": "number", "fill": []}
    code, last = run_06b(book, choice)
    chk("one sheet row joined to two animals stops 06b", code, 1)
    chk("...naming both animals in its last line",
        (last.startswith("FAIL") and "AN1" in last and "AN01" in last), True)
    chk("...and writes no metadata", os.path.exists(B.META_CSV), False)

    with open(B.MEAS_CSV, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["animal", "roi_kind", "value"])
        w.writeheader()
        w.writerows([{"animal": a, "roi_kind": "roi", "value": "1"}
                     for a in ("AN1", "AN2", "AN3")])
    wb = openpyxl.Workbook()
    for r in (["Fish", "Group"], [1, "control"], [2, None], [3, "exercise"]):
        wb.active.append(r)
    wb.save(book)
    code, last = run_06b(book, choice)
    chk("an animal with a blank treatment stops 06b", code, 1)
    chk("...and is named", "AN2" in last and "AN1" not in last, True)
    code, _last = run_06b(book, choice, by_animal={"AN2": "control"})
    chk("...unless groups.by_animal gives it one (06c reads that too)", code, 0)
    wb = openpyxl.Workbook()
    for r in (["Fish", "Group"], [1, None], [2, None], [3, None]):
        wb.active.append(r)
    wb.save(book)
    code, _last = run_06b(book, choice)
    chk("a study with no groups at all still joins its columns", code, 0)

print("--- 06b puts 06a's merged-nuclei columns last in roi_dataset.csv ---")
# roi_dataset.csv was released as 06a's columns then the sheet's. 06a's new
# qc_merge_frac / qc_merge_flag must not land between the two: they go after
# the sampling columns, and every other column keeps its place and value.
with tempfile.TemporaryDirectory() as tmp:
    head = ["animal", "roi_kind", "value", "qc_area_flag", "qc_area_ratio",
            "qc_merge_frac", "qc_merge_flag"]
    meas = [{"animal": "AN1", "roi_kind": "roi", "value": "1", "qc_area_flag": "0",
             "qc_area_ratio": "1.1", "qc_merge_frac": "0.2", "qc_merge_flag": "1"},
            {"animal": "AN2", "roi_kind": "roi", "value": "2", "qc_area_flag": "1",
             "qc_area_ratio": "0.4", "qc_merge_frac": "0.05", "qc_merge_flag": "0"}]
    with open(B.MEAS_CSV, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=head)
        w.writeheader()
        w.writerows(meas)
    book = os.path.join(tmp, "s.xlsx")
    wb = openpyxl.Workbook()
    for r in (["Fish", "Group", "Tank"], [1, "control", 23], [2, "exercise", 21]):
        wb.active.append(r)
    wb.save(book)
    choice = {"id_column": "Fish", "group_columns": ["Group"], "match": "number", "fill": []}
    code, _last = run_06b(book, choice)
    chk("06b joins a table with the merge columns", code, 0)
    with open(B.DATASET_CSV, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        cols, ds = rd.fieldnames, list(rd)
    chk("qc_merge_frac and qc_merge_flag are the last two columns",
        cols[-2:], ["qc_merge_frac", "qc_merge_flag"])
    old_cols = [c for c in cols if c not in ("qc_merge_frac", "qc_merge_flag")]
    chk("...06a's other columns first, in their order (qc_area_* where they were)",
        old_cols[:5], head[:5])
    chk("...then the sampling columns, as before",
        "treatment" in old_cols[5:] and "tank" in old_cols[5:], True)
    chk("...every value unchanged",
        [{k: r[k] for k in head} for r in ds], meas)
    with open(B.MEAS_CSV, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=head[:5])
        w.writeheader()
        w.writerows([{k: r[k] for k in head[:5]} for r in meas])
    code, _last = run_06b(book, choice)
    with open(B.DATASET_CSV, newline="", encoding="utf-8") as fh:
        cols2 = csv.DictReader(fh).fieldnames
    chk("an older 06a table (no merge columns) joins as before",
        (code, cols2[:5], "qc_merge_flag" in cols2), (0, head[:5], False))

print("--- 06c's environment follows 06b's join ---")
# 06c read the environment from the DEFAULT workbook path itself, kept only
# all-digit IDs and prefixed a fixed letter code: a workbook passed with --xlsx gave none, and
# an "AN14" ID was dropped. It now reads 06b's animal_metadata.csv by animal.
with tempfile.TemporaryDirectory() as tmp:
    with open(B.MEAS_CSV, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["animal", "roi_kind", "value"])
        w.writeheader()
        w.writerows([{"animal": a, "roi_kind": "roi", "value": "1"}
                     for a in ("AN07", "AN14")])
    book = os.path.join(tmp, "not_the_default_name.xlsx")
    wb = openpyxl.Workbook()
    for r in (["Animal", "Group", "Environment"], ["07", "control", "env A"],
              ["AN14", "exercise", "env B"]):
        wb.active.append(r)
    wb.save(book)
    choice = {"id_column": "Animal", "group_columns": ["Group"], "match": "number",
              "fill": []}
    code, _last = run_06b(book, choice)
    chk("06b joins a padded ID and a prefixed one", code, 0)
    chk("06c's environment is 06b's, by animal",
        C.animal_environment(), {"AN07": "env A", "AN14": "env B"})
    wb = openpyxl.Workbook()
    for r in (["Animal", "Group"], ["07", "control"], ["AN14", "exercise"]):
        wb.active.append(r)
    wb.save(book)
    run_06b(book, choice)
    import contextlib
    import io as _io
    said = _io.StringIO()
    with contextlib.redirect_stdout(said):
        got = C.animal_environment()
    chk("no environment column: none, and said - not read from the default workbook",
        (got, "no environment column" in said.getvalue()), ({}, True))

print("\n" + ("ALL PASS" if not fails else f"{fails} FAILED"))
raise SystemExit(1 if fails else 0)
