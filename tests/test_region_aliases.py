"""Region names the shipped Wullimann outlines carried wrong, and their correction.

OCR read the book's D as O and a lower-case l as a capital I, so polygons.csv
named plate 71's Dm "Om" and plate 98's Dl "DI". A study choosing Dm saw those
outlines stay grey. Pinned here:

  - the shipped set now carries the right names, and none of the misreads;
  - a study's OWN older copy of the set (never refreshed from the bundle) reads
    corrected, because `read_polygons` applies the map;
  - the map touches only the Wullimann set, is case-sensitive (Dp and DP are
    different regions) and never turns two outlines of a plate into one name;
  - an old export saying "Om" is measured (05a), QC-matched (05d) and imported
    (04q) as Dm.

Run:  python tests/test_region_aliases.py
"""

import csv
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "scripts"))

import atlas_polygons as AP  # noqa: E402

failures = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label.ljust(66) + " " + repr(got))
    if not ok:
        print("     want " + repr(want))
        failures.append(label)


WULL = os.path.join(REPO, "atlas", "plates_wullimann")
MISREAD = AP.REGION_ALIASES["plates_wullimann"]

# ---- the map itself ----------------------------------------------------------

chk("Om is Dm on the Wullimann set", AP.canonical_region("plates_wullimann", "Om"), "Dm")
chk("DI (capital i) is Dl", AP.canonical_region("plates_wullimann", "DI"), "Dl")
chk("a full folder path names the set too", AP.canonical_region(WULL, "Od"), "Dd")
chk("a correct name is unchanged", AP.canonical_region("plates_wullimann", "Dm"), "Dm")
chk("case-sensitive: DP (thalamic) is not Dp", AP.canonical_region("plates_wullimann", "DP"), "DP")
chk("case-sensitive: VL (thalamic) is not Vl", AP.canonical_region("plates_wullimann", "VL"), "VL")
chk("DIL is not touched", AP.canonical_region("plates_wullimann", "DIL"), "DIL")
chk("another set is never renamed", AP.canonical_region("plates_final", "Om"), "Om")
chk("a custom atlas is never renamed", AP.canonical_region("my_atlas", "DI"), "DI")
chk("no set, no rename", AP.canonical_region("", "Om"), "Om")
chk("region_aliases is a copy, not the table",
    AP.region_aliases("plates_wullimann") is not MISREAD, True)

# ---- the shipped set ---------------------------------------------------------

with open(os.path.join(WULL, "polygons.csv"), newline="", encoding="utf-8") as fh:
    raw = list(csv.DictReader(fh))
chk("the shipped polygons.csv carries no misread name",
    sorted({r["region"] for r in raw if r["region"] in MISREAD}), [])
by_plate = {}
for r in raw:
    by_plate.setdefault(r["plate_id"], set()).add(r["region"])
chk("plate 71 has Dm and Vl", {"Dm", "Vl"} <= by_plate["wplate_071"], True)
chk("plate 85 has Dd", "Dd" in by_plate["wplate_085"], True)
chk("plate 92 has Dm and Dd", {"Dm", "Dd"} <= by_plate["wplate_092"], True)
chk("plates 98 and 107 have Dl", "Dl" in by_plate["wplate_098"] and "Dl" in by_plate["wplate_107"], True)
with open(os.path.join(WULL, "plates.csv"), newline="", encoding="utf-8") as fh:
    legends = {r["plate_id"]: r["regions"].split("|") for r in csv.DictReader(fh)}
chk("the plates.csv legends carry no misread name",
    sorted({n for v in legends.values() for n in v if n in MISREAD}), [])

# ---- a study's own older copy -------------------------------------------------

tmp = tempfile.mkdtemp()
try:
    old = os.path.join(tmp, "atlas", "plates_wullimann")
    os.makedirs(old)
    with open(os.path.join(old, "polygons.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=AP.KEYS)
        w.writeheader()
        for r in raw:
            back = {v: k for k, v in MISREAD.items()}
            # Put the misreads back, exactly as a study copied before the fix has them.
            row = dict(r)
            if r["plate_id"] in ("wplate_071", "wplate_092", "wplate_098") and r["region"] in back:
                row["region"] = back[r["region"]]
            w.writerow(row)
    got = AP.read_polygons(os.path.join(old, "polygons.csv"))
    chk("an old copy reads Dm on plate 71",
        "Dm" in {p["region"] for p in got["wplate_071"]}, True)
    chk("...and no Om anywhere",
        sorted({p["region"] for v in got.values() for p in v if p["region"] in MISREAD}), [])
    chk("...and reads exactly as the shipped set",
        {k: sorted(p["region"] for p in v) for k, v in got.items()}
        == {k: sorted(p["region"] for p in v)
            for k, v in AP.read_polygons(os.path.join(WULL, "polygons.csv")).items()}, True)
    # The same file under another set's folder keeps its names.
    other = os.path.join(tmp, "atlas", "my_atlas")
    shutil.copytree(old, other)
    got2 = AP.read_polygons(os.path.join(other, "polygons.csv"))
    chk("the same file in a custom set's folder is not renamed",
        "Om" in {p["region"] for p in got2["wplate_071"]}, True)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ---- no plate gets two outlines under one name it did not have ----------------

collide = []
for pid, names in by_plate.items():
    for bad, good in MISREAD.items():
        if bad in names and good in names:
            collide.append((pid, bad))
chk("no plate holds a misread and its corrected name", collide, [])

# ---- the readers of an old export ---------------------------------------------

src = {n: open(os.path.join(REPO, "scripts", n), encoding="utf-8").read()
       for n in ("05a_roi_geometry.py", "05d_roi_area_qc.py", "04q_import_curation.py",
                 "04l_roi_curator.py")}
# 05a and 05d name a region through atlas_polygons.RenameBook, which corrects
# the misread first (then applies the study's own per-plate renames).
chk("05a measures a region under its corrected name",
    'RENAMES.name(row.get("plate_set", ""), row.get("plate_id", ""), row.get("region", "") or "")'
    in src["05a_roi_geometry.py"], True)
chk("05d matches the export under the corrected name",
    'RENAMES.name(r.get("plate_set", ""), r.get("plate_id", "")' in src["05d_roi_area_qc.py"], True)
chk("RenameBook corrects the misread", AP.RenameBook("").name("plates_wullimann", "wplate_071", "Om"), "Dm")
chk("04q imports a region under its corrected name",
    'AP.canonical_region(cell(r, "plate_set"), cell(r, "region"))'
    in src["04q_import_curation.py"], True)
chk("04l hands the page this set's map",
    '"__REGIONALIAS__": aliases' in src["04l_roi_curator.py"], True)

print()
print("%d failure(s)" % len(failures) if failures else "all passed")
sys.exit(1 if failures else 0)
