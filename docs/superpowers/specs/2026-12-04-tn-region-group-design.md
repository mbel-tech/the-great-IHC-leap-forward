# Group the salmon tuberal nuclei as TN (design)

Date: 2026-12-04. Short design (a small change).

## Intent

On the salmon atlas the user wants to treat the tuberal ("Tn") areas as one
region, TN, both while curating and in the results. It must be an option a
study can switch on and off, not a change to the atlas files.

The four areas (the salmon atlas's own names, `atlas/plates_final/seeds.csv`,
plates 038-044):

- Nucleus Anterior tuberal
- Nucleus Lateral tuberal
- Nucleus Posterior Tuberal
- Migrated posterior tuberal nucleus

## Decisions (the user's, 2026-12-04)

- One switch per study, off by default.
- It acts in both the ROI curator and the results.
- In the curator the four areas become ONE merged TN outline (a convex hull of
  all their seeds, split into lobes by the same gap rule as every region), so
  one ROI is placed over the whole of TN.

## Approaches considered

1. Results only: curator unchanged, Measure pools. Rejected by the user: they
   want to see and draw TN in the curator.
2. Same four outlines, each labelled TN. Rejected by the user in favour of one
   merged outline.
3. **Chosen:** merged TN outline in the curator, and results pool any of the
   four atlas names into TN.

## Design

- **Setting** `atlas_region_groups.tuberal` (bool, default false), label
  "Group tuberal nuclei as TN", in Set up > Atlas, greyed out unless the study
  uses the salmon atlas. Consumers: 04l, 06a.
- **One table** in a new `scripts/ls_regions.py`: `GROUPS = {"tuberal": ("TN",
  (the four names))}` and `pooled_name(region, cfg)`. A later group is one more
  line and one more switch.
- **Curator (04l)**: with the switch on, `load_seeds` renames those seeds' region
  to TN (keeping the atlas name in `atlas_region`), so `region_hulls` builds the
  merged TN outline and polygons/exports record region TN. The ambiguity rule
  (Vd/Vv/POA) is untouched.
- **Already-curated sections**: polygons drawn on one of the four areas keep their
  shape and name. The page counts such a polygon as answering the TN ROI
  (`usedRois`), so the guided walk does not ask for TN again on top of it.
- **Results (06a)**: every region read from the nuclei and geometry rows goes
  through `pooled_name`, so old curations (four names) and new ones (TN) both
  report TN, and per-region h, areas, counts and densities pool. `roi_measurements.csv`
  gains an `atlas_region` column with the name as curated. 06c, 06d and the R
  scripts read `region` and need no change.
- **Switching off**: the curator shows the four areas again; TN polygons drawn
  while it was on stay TN in the results (they cannot be split back). Changing
  the switch puts 06a and later out of date, through the usual consumers rule.

## Non-goals

No change to atlas files or plate fingerprints; no grouping for the Wullimann
atlas; no user-editable group table in Set up (YAGNI until a second group is wanted).

## Left to the builder

Exact UI greying hook, test fixtures, and the wording of the setting's note.
