# Plate interpolation between anchor sections (ROI curator)

## Why
Assigning a plate to every section of a series by hand is slow. The operator
assigns plates to a few "anchor" (focal) sections; the curator fills in the
plates for the sections between them. 04c's automatic atlas match is
documented as uninformative about level (order-vs-plate correlation ~0), so
spacing between hand-chosen anchors is the useful signal.

## User decisions (2026-12-04)
- Live suggestions, exported: interpolated plates are shown in their own
  colour, written to the export marked as interpolated, and recomputed live
  whenever an anchor changes. Touching an interpolated section (Assign `a`,
  slider drag, plate step, a landmark or a drawn region) makes it manual: from
  then on it is an anchor and is never overwritten.
- Must be fully compatible with started studies: no stored-format change, no
  migration; existing exports and importers keep working.

## Design (my calls, stated to the user, not contradicted)
- **Anchor** = a section with plate work (`hasPlateWork`: assigned, a
  landmark, or a drawn region; no-ROI sets assigned) that is not excluded and
  whose plate still exists in the atlas (verified != "gone"). Existing
  curation therefore becomes anchors with no migration.
- **Series** = one animal + one marker (pERK and PCNA are separate physical
  ribbons). Sorted by `d.order`, ties by uid. `d.order` is the strip order, so
  hand reordering (PR #174 rewrites `d.order` in place) and scene-cut halves
  (own rows) are followed automatically.
- **Position** = index in the series, counting excluded sections (they are
  physical sections occupying a level) but never giving them a plate.
- **Formula**, between consecutive anchors (i, p) and (j, q):
  plate(k) = round(p + (q - p) * (k - i) / (j - i)). More sections than plates
  -> neighbours share a plate; fewer -> plates are skipped. Works in either
  direction (q < p). No extrapolation before the first / after the last anchor.
- **Nothing is stored.** The interpolation is a pure function of S + DATA,
  recomputed on demand (cached on a signature of anchors), so "live" is free
  and the localStorage format is unchanged.
- **Page**: strip cell gets class `interp` (purple, dashed) and tag `~pl 012`;
  selecting such a section moves the slider to its interpolated plate; the
  Assign button reads "Interpolated - press a to keep"; plate steps / slider
  drag / `a` set `assigned` (manual). After any change every cell whose
  interpolated plate changed is repainted.
- **Export** (`roi_plates.csv`): a section with an interpolated plate gets a
  row (even with no other work) with plate_id/plate_index/plate_fp/plate_px of
  the current atlas, plate_verified "ok", status `plate_interpolated` (unless
  excluded/no_roi/registered, which cannot occur for an interpolated section).
  A trailing `plate_source` column (manual / interpolated / blank) is added
  ONLY when the export holds at least one interpolated row, so a study without
  interpolation exports byte-identically. roi_landmarks / roi_regions are
  unchanged (an interpolated section has no landmarks or regions; background
  disc rows keep a blank plate as today).
- **Importers** (04q, app/import_exports) via one helper in ls_atlas: an
  interpolated row restores with no plate, so re-importing an export does not
  turn suggestions into anchors; the live interpolation recreates them.
- **Shotgun**: a favourite with an interpolated plate is included on that
  plate.
- Downstream (05a, 04e, 04u, workflow counts) read regions/landmarks/excluded,
  which interpolated rows do not change.

## Non-goals
No extrapolation, no use of 04b/04c guesses, no per-study on/off switch.
