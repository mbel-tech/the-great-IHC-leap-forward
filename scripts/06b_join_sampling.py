"""Stage 6b - join the measurements to the experiment. The unblinding step.

`config.blinding` says "no stage before 06b may read a group label", which is
why the numbering lands here and not earlier. Everything upstream is keyed by
animal ID alone.

**Which columns.** The study's `sampling` block says which sheet column is the
animal and which hold the treatment; it is chosen in Set up > Slides > Match
the sheet, and read here only when this stage runs. Two or more treatment
columns make one group ("exercise \u00b7 1"). A study with no block stops and
says to choose the columns.

**A blank treatment is filled only by a fill rule, never guessed.** A fill
rule says, for example, that a blank treatment on a row whose tank is 21 or 22
is "exercise" - useful when whoever filled the sheet typed only one side and the
tanks partition the groups cleanly. Every row
carries `treatment_source` (sheet / rule / unresolved) so the inference stays
visible and can be undone. A blank no rule fills stops the stage, naming the
animals, unless config.groups.by_animal gives them a group or the study has no
groups at all. So does a sheet row two animals match (AN1 and AN01 by number).

Every other sheet column not marked Ignore is carried into both outputs under
its header, lower-cased with `_` for spaces. The reader and the matching live
in ls_sampling.py, shared with Set up, which runs this join early and writes
nothing.

Writes:
    results/animal_metadata.csv   one row per animal
    results/roi_dataset.csv       the analysis table: 06a's columns, then the
                                  sheet's, then 06a's qc_merge_frac and
                                  qc_merge_flag last (TRAILING)

Run:  python 06b_join_sampling.py
      python 06b_join_sampling.py --xlsx "D:/path/to/sampling.xlsx"
"""

import sys
import argparse
import csv
import importlib.util
import os
import re

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("_g5", os.path.join(_HERE, "05a_roi_geometry.py"))
G5 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G5)

_lsio = importlib.util.spec_from_file_location(
    "_lsio", os.path.join(os.path.dirname(os.path.abspath(__file__)), "ls_io.py"))
IO = importlib.util.module_from_spec(_lsio)
_lsio.loader.exec_module(IO)

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
# ls_config resolves LS_CONFIG, applies the defaults and validates once for
# the whole process. Imported, not re-implemented: this block used to be four
# lines copy-pasted into every stage.
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402
OUT_ROOT = G5.OUT_ROOT
RESULTS = os.path.join(OUT_ROOT, "results")
MEAS_CSV = os.path.join(RESULTS, "roi_measurements.csv")
META_CSV = os.path.join(RESULTS, "animal_metadata.csv")
DATASET_CSV = os.path.join(RESULTS, "roi_dataset.csv")

# The reader and the matching are ls_sampling's, shared with Set up's "Check
# workbook", so the check made at the start of a study and this join cannot
# disagree. Re-exported under their old names: 06c and the tests reach them
# through this module.
import ls_sampling as SAMPLING  # noqa: E402
from ls_sampling import _norm, read_sheet  # noqa: E402,F401

#: 06a columns added after roi_dataset.csv was released: written last, after
#: the sampling columns, so no released column moves.
TRAILING = ("qc_merge_frac", "qc_merge_flag")

#: No default workbook: the study names it (Set up > Slides, or --xlsx).
DEFAULT_XLSX = ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlsx", default=DEFAULT_XLSX)
    args = ap.parse_args()

    if not os.path.exists(MEAS_CSV):
        print(f"no {MEAS_CSV} - run 06a_roi_dataset.py first")
        return 1
    if not args.xlsx:
        print("no sampling workbook chosen - choose it in Set up > Slides, or pass --xlsx")
        return 1
    if not os.path.exists(args.xlsx):
        print(f"no workbook at {args.xlsx}")
        return 1

    meas = G5.load_csv(MEAS_CSV)
    animals = sorted({r["animal"] for r in meas},
                     key=lambda a: (int(re.sub(r"\D", "", a) or 0), a))

    saved = CONFIG.get("sampling") or {}
    headers, rows = SAMPLING.table(args.xlsx, saved.get("sheet") or None)
    mapping = SAMPLING.mapping_for(saved, headers)
    if mapping is None:
        print("FAIL: the animal and treatment columns are not chosen - use Set up > "
              "Slides > Match the sheet")
        return 1
    joined = SAMPLING.join(animals, headers, rows, mapping)

    # Every measured animal must have exactly one row: an animal joined to the
    # wrong row, or to none, would put it in a group it is not in.
    if joined["duplicate"]:
        print(f"FAIL: {joined['duplicate']} are on more than one row of the sheet")
        return 1
    # The same mistake the other way round: by number AN1 and AN01 are both row
    # "1". One row's group written for two animals is a wrong group for one.
    if joined["shared"]:
        print("FAIL: one sheet row for two or more animals - "
              + "; ".join(f"row {sid}: {', '.join(names)}" for sid, names in joined["shared"])
              + " - fix the sheet or the animal names")
        return 1
    if joined["missing"]:
        print(f"FAIL: no sheet row for {joined['missing']} (IDs matched "
              f"{'by name' if joined['rule'] == 'exact' else 'by number'} in column "
              f"'{mapping['id_column']}') - check it in Set up > Slides > Match the sheet")
        return 1

    meta, unresolved = joined["meta"], joined["unresolved"]
    # A blank treatment no rule fills is not a group. Written as "" with exit
    # 0, the animal dropped out of every comparison and Run all went on. It
    # stops here, named, unless the study has no groups at all - no animal got
    # one from the sheet and groups.by_animal is empty, the same "no key, stay
    # blind" case 05c keeps - or groups.by_animal gives it one, which 06c
    # (resolve_groups) reads alongside this table.
    by_animal = (CONFIG.get("groups") or {}).get("by_animal") or {}
    any_group = by_animal or any(m["treatment"] for m in meta.values())
    blank = [(a, why) for a, why in unresolved if a not in by_animal]
    if blank and any_group:
        print("FAIL: blank treatment, and no fill rule gives one: "
              + "; ".join(f"{a} ({why})" for a, why in blank)
              + " - fill the sheet, or add a rule in Set up > Slides > Match the sheet")
        return 1
    cols = list(next(iter(meta.values())).keys())
    IO.atomic_write_csv(META_CSV, [meta[a] for a in animals], cols)

    carry = [c for c in cols if c != "animal"]
    out = []
    for r in meas:
        m = meta.get(r["animal"], {})
        out.append({**r, **{k: m.get(k, "") for k in carry}})
    # roi_dataset.csv was released as 06a's columns, then the sheet's. 06a's
    # merged-nuclei columns came later, so they go at the very end, after the
    # sheet's: every released column keeps its place.
    order = [k for k in out[0].keys() if k not in TRAILING] + [
        k for k in TRAILING if k in out[0]]
    IO.atomic_write_csv(DATASET_CSV, out, order)

    print("=" * 72)
    print(f"{len(animals)} animals -> {META_CSV}")
    print(f"{len(out)} rows      -> {DATASET_CSV}")
    print(f"  id column '{mapping['id_column']}', matched "
          f"{'by name' if joined['rule'] == 'exact' else 'by number'}; groups from "
          + ", ".join(f"'{h}'" for h in mapping["group_columns"]))
    print()
    print(f"  {'animal':8} {'sheet id':>8} {'group':24} {'from':10} {'ROIs':>5}")
    for a in animals:
        m = meta[a]
        n = sum(1 for r in meas if r["animal"] == a and r["roi_kind"] == "roi")
        print(f"  {a:8} {m['sheet_id']:>8} {m['treatment'] or '(none)':24} "
              f"{m['treatment_source']:10} {n:>5}")
    if unresolved:
        print(f"\n  UNRESOLVED treatment: {unresolved} - left blank, not guessed")
    print()
    cells = {}
    for a in animals:
        cells.setdefault(meta[a]["treatment"], []).append(a)
    print("  design:")
    for k in sorted(cells):
        print(f"    {k or '(none)':24} n={len(cells[k])}  {', '.join(cells[k])}")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
