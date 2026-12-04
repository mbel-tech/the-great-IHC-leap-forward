# ROI pictures for articles (stage 04u) - design

Date: 2026-12-04. Asked for by the study owner in the project thread
"Export ROI outline pictures for articles".

## Why

The owner wants pictures of brain sections with the ROI outlines drawn on
them, before any cell detection, good enough to put in an article. Nothing
in the app does this today:

- 06i "Renderings of cell detection" draws ROI shapes, tissue edge, colour
  key and scale bar, but only after 05c + 06a, and always draws nuclei.
- 04o curation pictures and the Shotgun deck show sections without ROIs.
- 04s exports outlines as GeoJSON / Fiji zips, not as pictures.

## Goals

- One step, run on request, that draws the **favourite** sections only
  (the `f` flag in the ROI curator), from the newest complete curator export.
- **Full scan resolution**: the CZI's own pixels, nothing resampled,
  nothing blanked, lossless PNG. (Owner's choice; the project rule is never
  to lose resolution.)
- Works right after "Done: export" in the curator. Does not need 05a, 05c
  or 06a to have run.

## Non-goals

- No nuclei, no counts, no positivity. That is 06i.
- No change to anything measured. Pictures only.
- Not part of Run all; never touches the analysis index.

## Decisions taken with the owner (decision cards, 2026-12-04)

1. Resolution: full scan resolution.
2. Channels: tick boxes in Set up for which channels go in the picture,
   plus a switch for colour or grey.
3. Which pictures: tick boxes in Set up for (a) whole section and
   (b) one close-up per ROI.
4. Name, colour key, scale bar: tick boxes in Set up for the strip above the
   picture and for the scale bar.
5. ROI colours: outline only, no fill; each atlas region has its own colour,
   the same in every section; a tick for the region's label on the image.
6. Brightness: one display range per channel shared by every favourite, so
   panels compare directly.
7. Treatment folders: a tick that sorts the pictures into one folder per
   treatment, with a drop-down of the sampling sheet's treatment columns
   (`sampling.group_columns`). Folder names are the blinded Shotgun letters
   (Group A, Group B...) by default, with a tick to use the real names.

### Treatment folders and blinding

With the tick on, the path becomes
`roi_pictures/<marker>/<group>/<animal>/`. The group comes from the chosen
column via the same sheet matching Set up > Slides already does
(ls_sampling). Blinded names use `shotgun.labels` (dealt by
`ls_sampling.complete_labels` when absent). Like the Shotgun deck this reads
the group key before 06b: a declared, opt-in exception that reaches folder
names only, never a count or a curation decision. An animal with no group in
the sheet goes in `ungrouped/` and is listed at the end of the run. The
strip shows the folder's group name (blinded or real, matching the folder).
Switching the tick or the column moves nothing: the next run writes the new
tree and index.csv records which grouping each picture was written under.

## Design

### Inputs

- Favourites, plates and ROIs: the newest complete curator export, found the
  way 04q / 04s find it (output folder, exports folder, backup folder).
- Geometry: 05a's `section_frame`, as 04s uses it (`rois_um`), so ROIs land
  on the slide exactly where 05a will put them for measuring.
- Tissue outline: the curator export's own outline, else 04r's automatic
  one, as 04s does. Drawn only if switched on and one exists.
- Pixels: the CZI scene, read in bands of rows like 06i, at native pixels.

### What it writes

Under `<out_root>/roi_pictures/<marker>/<animal>/`:

    <marker>_<uid>_plate_<N>_section[_<channel>].png
    <marker>_<uid>_plate_<N>_roi<NN>_<region>[_<channel>].png

(the curation plate is in every name, owner's request 2026-12-04; `noplate`
when a favourite has none)

and `roi_pictures/index.csv` (one row per picture: file, section, plate,
channels, colour/grey, display range used per channel, um per pixel,
fingerprint of the inputs). A rerun skips pictures whose fingerprint is
unchanged; `--force` redraws.

Every PNG carries its pixel size in the file (pHYs) so Fiji / Illustrator
read the physical scale.

### Picture

- Base: the ticked channels. Colour: each channel in its display colour
  (`display.nuclear_colour`, `display.colours`), added. Grey: one picture
  per ticked channel (two channels cannot share one grey picture).
- Brightness: per channel, one range for all favourites: the 1st and 99.8th
  percentile of tissue pixels pooled over every favourite (a sampled first
  pass), unless Set up gives fixed numbers. The range is in index.csv for the
  methods section.
- ROI outlines: lines only, no fill, in the region's colour. Line width set
  in micrometres (default 3 um) so it stays visible when the picture is
  shrunk for a figure.
- Labels (tick): the region's short name beside its outline, in the same
  colour, on a small dark tag.
- Tissue outline (own colour or off, default green as in 06i).
- Close-ups: the ROI's bounding box plus a margin (default 50 um), native
  pixels.
- Strip (tick): black strip stacked ABOVE the picture, never over it, with
  section name, plate, colour key of the regions shown, and scale bar.
- Scale bar (tick, on by default; white, length from the CZI pixel size): in the strip if the strip is on; otherwise a white bar in
  the bottom-right corner (drawn over image pixels), labelled only when
  labels are on. Length from ls_scalebar's steps.

### Region colours

A fixed colour-blind-safe palette assigned to regions in atlas order, so a
region keeps its colour across sections and runs. Set up > "ROI pictures"
lists the regions that occur in the favourites with a colour picker each;
a changed colour is stored as `roi_pictures.region_colours.<region>`.

### Set up card "ROI pictures"

    roi_pictures.channels          ticks: counterstain, marker
    roi_pictures.mode              colour | grey
    roi_pictures.whole_section     tick (on)
    roi_pictures.roi_closeups      tick (off)
    roi_pictures.strip             tick (on)
    roi_pictures.scale_bar         tick (ON by default, owner asked 2026-12-04)
    roi_pictures.labels            tick (on)
    roi_pictures.tissue            colour | off (green)
    roi_pictures.line_um           number (3)
    roi_pictures.closeup_margin_um number (50)
    roi_pictures.range.<channel>   auto | "lo,hi"
    roi_pictures.region_colours.*  pickers
    roi_pictures.by_group          tick (off)
    roi_pictures.group_column      drop-down: sampling sheet treatment columns
    roi_pictures.real_group_names  tick (off = blinded letters)

### Running it

- Stage `04u  ROI pictures for articles (favourites only)`, reader pylibCZIrw,
  view-only, not in run order.
- Placed in Results as its own part, **before** "Check detection" (the
  renderings of cell detection), titled "ROI pictures for articles -
  favourites only". Owner's words (2026-12-04): "runs for favourites only
  has to be clearly stated; this whole thing will be in export before the
  detection outlines".
- "Favourites only" is stated everywhere the step appears: the part title,
  its blurb, the Run button's tooltip, the Set up card's heading text, the
  run log's first line ("Drawing N favourite sections; non-favourites are
  skipped"), and the strip of every picture is drawn only for favourites so
  no file exists for a non-favourite.
- Also a button in the curator bar after "Done: export" (same stage).
- CLI: `python scripts/04u_roi_pictures.py [--marker M] [--animal A]
  [--force] [--workers N]`.
- No favourites in the export: refuses with "No favourite sections in the
  curator export. Mark sections with f in the ROI curator, export, then run
  this again."

## Approaches considered

1. **New stage drawing from the CZI (chosen).** Full resolution, works
   before 05a/05c, reuses 04s geometry and 06i's banded reading.
2. Add a "no nuclei" mode to 06i. Rejected: 06i needs 05c/06a outputs and
   is built to check pictures against the numbers; bending it risks a
   checking tool.
3. Draw on the 04o curation pictures. Ruled out by the owner's choice of
   full scan resolution (04o is 2.6 um/px).

## Left to the builder

Band size, worker count, file naming details, exact palette values, how the
Set up region list is filled (from the export at Build page time).
