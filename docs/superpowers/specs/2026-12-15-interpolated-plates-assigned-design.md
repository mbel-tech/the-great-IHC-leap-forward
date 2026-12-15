# Interpolated plates count as assigned (2026-12-15)

## Why
With *Interpolate plates* on, the curator suggested a plate for every section
between (and past) anchors, and the export already wrote it as a normal plate
(`plate_interpolated` = 1). But the page still treated it as unassigned: the
strip showed it as a suggestion, the button read "Keep interpolated plate", and
Guided stopped with "no plate assigned yet". The operator had to press `a` on
every interpolated section before drawing.

## Decided
- With *Interpolate plates* on, an interpolated plate counts as assigned: strip
  (plate-only blue, dashed, `≈`), counts, plate button ("Plate assigned
  (interpolated)"), and Guided walks its ROIs straight away.
- Past-the-end (extrapolated) plates too, keeping their dotted border and `?`.
- **Chosen by the user (card): it moves with the anchors until touched.** Drawing
  a landmark or region, stepping the plate or pressing `a` fixes it.
- Drawing on it keeps the flag: the record gets `interp` (the spacing used), the
  export writes `plate_interpolated` = 1 and `interp_spacing` = `<how>+kept`.
  `a` or a plate step makes it the operator's own pick and clears the flag.
- Importers (04q, Bring in) restore a `+kept` row's plate and its `interp` flag
  (ls_atlas.kept_suggestion); plain suggestions are still read without a plate.
- *Interpolate plates* off: nothing changes. Older exports and stores read as before.

## Approaches considered
1. Live: interpolated = assigned, follows anchors until touched (picked).
2. Fixed: write every suggestion into the store as a real assignment the moment
   it appears. Rejected by the user: correcting one anchor would not fix its
   neighbours.
