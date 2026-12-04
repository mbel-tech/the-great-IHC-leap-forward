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

## Revised after Fable's design review and the user's follow-ups (2026-12-04)
- **Export:** suggestions never go in the plate columns. Two trailing columns
  `interp_plate_id`, `interp_plate_index`, appended only when some row has a
  suggestion; statuses unchanged except a new `plate_interpolated` for a
  section with nothing else. No `plate_fp`/`plate_verified` claim is made for
  a suggestion. Importers (04q, app/import_exports, make_demo_pack) and other
  readers (04u, 04s, workflow) see exactly what they saw before: no importer
  change.
- **Atlas depth (user):** interpolate in depth, not plate number. Depth =
  plates.csv `level` or `section_level` (Wullimann has it) when every plate
  has one, else index. Each section takes the nearest-depth plate among the
  showable plates between the two anchors; plates with no image are never
  suggested.
- **Excluded sections (user):** count as positions, never receive.
- **Anchors:** verified ok / resized / unchecked / by_index (old records) /
  absent. A plated section whose plate is gone or changed is a barrier: no
  suggestion crosses it.
- **Multiplex:** series = animal, each uid once. Paired: animal + marker.
  Positions from DATA (never the filtered strip); ties keep DATA order.
- **Plate step** sets `assigned` only on a section currently showing a
  suggestion, inside the same undo entry.
- **Button (user, 2026-12-04):** "Interpolate plate assignment" button in the
  Atlas plate group with an (i) explanation; press to turn suggestions on,
  again to clear; per browser, OFF by default; off
  restores the old behaviour and export shape exactly.
- **Later (user asked, separate PR):** learn the salmon plate spacing from
  anchors across all fish.
- **Export, final (user, 2026-12-04: "if not changed, the interpolated
  assignation are exported ... treated as normal assignation"):** an unchanged
  suggestion is exported as an ordinary assignment (plate columns filled and
  stamped against the current atlas, status plate_only), with a trailing 0/1
  `plate_interpolated` column added only when some row was interpolated. This
  replaces the interp_plate_id/index columns above. The importers (04q, app
  Bring in) read such rows through ls_atlas.without_suggestion, so a
  re-imported suggestion stays a suggestion instead of becoming an anchor;
  exports without the column import exactly as before.

## Follow-up: learned spacing (user asked 2026-12-04, after #176)
For a plate set without levels, the gaps between neighbouring plates are
learned from the anchors: each pair of consecutive anchors in a series (not
across a barrier, different plates) says scale_series * sum(g[p..q-1]) = n
sections. Alternating least squares (per-series scale, then gaps via normal
equations with a weak ridge towards the mean gap), gaps clamped positive and
normalised to mean 1 over covered gaps; uncovered gaps stay 1. Used only with
at least 4 pairs (LEARN_MIN_PAIRS); a line under the button says which spacing
is in use (atlas levels / learned from N pairs in M fish / even). Atlas levels
always win. Live: recomputed with the suggestions whenever an anchor changes.

After Fable's review of the learned spacing: the fit is now ONE linear least
squares in (gaps, per-series t = gap units per section), not an alternation
that could stop anywhere in a flat valley; pairs far from their fish's median
sections-per-plate are dropped (allowance widened for short pairs), then IRLS
towards least absolute deviation; ridge 0.3 towards even. Learning needs
sum over fish of (pairs - 1) >= 3 (a fish's first pair only sets its own
interval). The gaps are cached on a signature of the pairs. The export records
the spacing in `interp_spacing` beside `plate_interpolated`.
