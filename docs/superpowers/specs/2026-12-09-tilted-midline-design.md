# Tilted symmetry line and left-side micrograph for atlas plates

Date: 2026-12-09. Approved in the project thread (decision card "Yes, build it").

## Why

A plate's symmetry line is stored as one number, `midline_frac`, so it can only be
vertical. Real sections are often slightly rotated on the page, and an atlas cut
from a published figure (the next one planned draws the photo on the LEFT and the
drawing on the right, the opposite of Wullimann 1996) needs both a tilted line and
a micrograph on either side.

## Goals

- plates.csv may give the line by its two ends: `midline_top_frac` and
  `midline_bottom_frac` (x of the line where it crosses the top and bottom edge, as
  a fraction of the plate width).
- Mirroring outlines (curator, `atlas_polygon_mirror`) and the registration seed
  points reflect across that line. A tilted reflection depends on the plate's
  aspect ratio, so it is done in pixels.
- Registration (04e) reads only the micrograph side of the line: for a tilted
  line, the drawing side is blanked instead of a column crop.
- A new atlas-level registry field `micrograph_side` ("right", default, or
  "left").

## Non-goals

- No new atlas plates in this change. No UI for the side (built-in and config-declared atlases only).
- 04x (Wullimann outline extraction) and 04w keep their vertical, drawing-left rule.

## Anti-goals / constraints

- Studies already started must be byte-identical: a plate without both new
  columns behaves exactly as today (same floats, same crop, same affine).
  `midline_frac` stays and is the line's middle for older readers.

## Approaches

1. Two end columns in plates.csv (chosen): the review page already exports these;
   old readers keep `midline_frac`.
2. An angle column plus `midline_frac`: equivalent, but the angle depends on the
   aspect ratio and is easy to misread; rejected.
3. Rotate the plate images so the line is vertical: changes image bytes, which
   breaks curation fingerprints; rejected.

## Design

- `atlas_polygons.midline(plate)`: float for a vertical line (today's value),
  `(top, bottom)` tuple only when both end columns are present and differ;
  None when nothing is given.
- `atlas_polygons.mirror / plate_view / registration_seeds` accept a float (old
  path unchanged) or a tuple plus `size=(px_w, px_h)`.
- 04l `plate_rows` and 04e `load_seeds` use `midline(plate)`.
- 04e: `micrograph_window(plate, side, whole_plate)` returns the column range
  `(x0, x1)` and an optional keep-mask; the vertical right-side case returns
  exactly today's `x0`.
- Registry: `micrograph_side` in Entry (default "right"); custom atlases may set it
  ("left"/"right", only with `micrograph_half`).
- Importer: validates the end columns (both or neither, each 0.2-0.8) and accepts
  them in place of `midline_frac`.
