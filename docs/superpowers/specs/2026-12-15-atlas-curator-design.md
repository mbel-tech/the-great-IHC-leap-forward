# Atlas curator and Update atlas: design

Date: 2026-12-15. Status: design, awaiting the owner's approval. No code yet.
Advisor: Fable (read-only review of the code, findings folded in below).
Mockup: https://claude.ai/artifact/63avgrKRYznhYEUYib3UNc (two real Wullimann plates).

## 1. Why

The built-in atlases were cut from printed books by OCR and contour tracing.
Some outlines carry misread names, some are missing, and some are one merged
area where the book draws several regions with no shared border. PR #206 fixed
five whole-name misreads (Om, Od, Op, DI, VI) with an alias map, but a name map
cannot fix the rest:

- Wullimann plate 71 has two outlines that were both read "VI". The
  upper-lateral one is really Dl; the alias map turned both into Vl.
- Plate 85's "Op" (now Dp) outline is one merged area covering Dc, Dm, Dp
  and more.
- Missing outlines: Dl on 71/85/92, Dd on 71/107, Hc on 158/162, Hv on
  162/173, LH on 158/162/173. Possible further misreads to check against the
  book: PGI/PGl, NVlc, NLLI, LVLL, LVIT, and a Vs name clash (92 vs 219).

The owner used to review atlas outlines in interactive Claude artifacts and
wants the same in the app, so that a person can fix a plate mid-study, and
the fixes can flow back into the atlas the app ships.

A second gap: a study keeps its own copy of a built-in atlas in
`<out_root>/atlas/<set>`, copied once by `ls_atlas.seed_from_bundle` and never
refreshed. Fixes shipped in a new release never reach a started study.

## 2. Goals, non-goals, anti-goals

Goals
- **Atlas curator**: an in-app page to rename, draw, reshape, split, merge and
  delete region outlines on a study's atlas plates, and mark each plate
  checked. Button in the app: "Correct atlas…".
- **Export corrections**: one file with the fixed CSVs and a change list, to
  send upstream so the shipped atlas gets them.
- **Update atlas…**: refresh a study's atlas copy from the shipped set,
  showing what changes per plate, after a backup.

Non-goals
- No editing of plate images, midlines or plate order (midline tilt already
  has its own tool path, PR #184).
- No change to how ROIs are drawn on sections in the ROI curator.
Anti-goals (a failure even if it works)
- A started study whose curation, exports or results change without the
  operator asking. (Standing rule: studies already started must keep working.)
- Any rewrite of plate image bytes: curation fingerprints are digests of them
  (`ls_atlas.fingerprint`).
- An automatic refresh behind the operator's back.

## 3. Owner's decisions

1. Fixes are made **in the study's atlas copy**, with **Export corrections**
   to send them upstream (chosen on a card, 2026-12-15).
2. A region renamed after ROIs were drawn under the old name: the drawn ROIs
   keep their shapes and **count under the new name from the next Measure**.
   Old exports and results are kept as they are; saved curation is not
   rewritten (chosen on a card, 2026-12-15).
3. It should feel like the owner's review artifacts, inside the app.
4. ROIs drawn on an outline later split, reshaped or deleted: mark for a
   check, keep counting (see 6.7).
5. After an ease-of-use re-appraisal: one big plate, hold h to hide
   outlines (card).
6. Merged areas: draw the real areas, then delete the merged outline; no
   Split tool in the first version (card).

## 4. Approaches considered

| Approach | Trade-off | Verdict |
|---|---|---|
| A. A separate HTML page hosted in the app like the ROI curator (QWebChannel save bridge, `app/curator_view.py`), growing out of the 04x review page | Reuses the curator's drawing code and the review page's tools; same look as the artifacts the owner used; separate from the 8,800-line curator page | **Chosen** (Fable's pick) |
| B. A new mode inside the ROI curator page | One window, but adds a whole tool set to the largest file in the repo, and the curator was just redesigned (PR #205) | Rejected |
| C. A native Qt editor | No HTML, but rebuilds polygon editing from scratch and looks unlike the curator | Rejected |

Where edits live: (a) repo only, (b) per-study override layer, (c) the study
copy plus export upstream. The owner chose (c). An override layer would need a
merge step in every reader (04e, 04l, 04x, the page); the study copy already is
the per-study layer.

## 5. What a started study depends on (Fable's findings)

- `atlas_polygons.plate_view` **renumbers** a plate's regions 1..n in reading
  order on every page build, over reviewed polygons plus their mirrored copies.
  The `roi_number` column of `polygons.csv` is not used. So adding or deleting
  an outline (or reshaping one so its interior point moves) shifts numbers.
- The ROI curator decides which regions are done by those numbers
  (`usedRois`, `roi_curator_page.html` ~4072): a drawing made in the browser
  trusts its number alone; one restored by 04q needs number and name to match.
  After a shift the wrong region shows done, or a done one is asked again, and a
  second drawing would double the area in 06a.
- Custom "ADD ROI" regions get number max+1 when made (~4175). A new atlas
  outline can take that number and `applyCustom` then hides the custom region.
- Measurements do **not** use these numbers: 05a/05d/06a key on region name.
- Plate fingerprints cover image bytes only, so CSV edits never trip them.
- A study copy may already hold hand edits (`04x --import-review` writes into
  the study copy by default), so refresh cannot assume an untouched copy.
- `plates.csv` has a `regions` column that also carries names (read by 04x,
  04k, 04a_reformat); the editor regenerates it.
- Teleocichla outlines are generated by `04v2` from
  `atlas/teleocichla2025/region_names.csv`; edits to that set must also be
  written back there or a rebuild would undo them (upstream step only).

## 6. Design

### 6.1 Stable region identity (first, and on its own)

Needed before any editing, and useful on its own.

- `polygons.csv` gets an optional `poly_id` column: a stable id per outline,
  never reused. Missing ids are assigned once (in file order) when a set is
  first opened by the Atlas curator or Update atlas; readers treat a missing
  column as before.
- The page data carries `poly_id` and `part` on each hull.
- `usedRois` matches a drawing to a hull by plate + region + part (and
  `poly_id` when the drawing has one); the number is only the last fallback.
  On page load each stored drawing's `roi` is re-pointed to its hull's
  current number (display only; nothing written back unless the operator
  saves as normal).
- Custom ADD ROI regions: if the name now exists as an atlas outline on that
  plate, the atlas outline is used; otherwise the custom region gets a free
  number.
- Numbering on screen stays reading order, so a study that changes nothing sees
  exactly the same numbers as today.

### 6.2 Atlas curator page

Built by a new stage script (working name `04y_atlas_curator.py`) from a page
template (`scripts/atlas_curator_page.html`), hosted in the app the way the ROI
curator is, with the same save bridge. Opens on any plate set with
`polygons.csv`; in the app, on the study's current set. Button "Correct
atlas…" in Set up > Atlas, beside "Add atlas from Fiji…".

The two core jobs (owner, 2026-12-15): **correct the names of existing
outlines** and **add and name new outlines**. The page was re-appraised for
ease (Fable) and simplified; the mockup (v2) shows the result.

Layout (1366x768 first; owner chose one big plate on a card):
- Header: plate name with previous/next, "n to look at" badge, **Next
  problem** (the one solid button, key n), Undo (u), More (Export
  corrections, Shortcuts), Save and close.
- Left: tile panel in the ROI curator's style: Rename/select (Esc), New
  outline (w), Reshape (e), Hide outlines (hold h, same key as the ROI
  curator), Fit (0); a one-line coach under the tiles says what a click does.
- Middle: **one big plate**, zoom (wheel, + - 0) and pan (drag empty space).
  Outlines on the drawing half; their mirror dashed on the micrograph half.
  One neutral outline colour; outlines that need a look are amber and dashed
  with a warning mark (not red: red is for destructive actions only).
- Right: plate list with problem counts and checked ticks, "x of 42 checked",
  and a Legend button that opens a drawer over the plate (closed by default).
- Font that tells I from l apart (e.g. Atkinson Hyperlegible), so "VI" and
  "Vl" never look the same.

Renaming: click an outline or its label and a **name box opens on the
outline**, focused with the text selected. Suggestions: the known fix first,
then this plate's legend (with full names), then names used on other plates
of the set; anything typed can be used as a new name. Enter saves and jumps to
the next problem; Esc closes. A flagged outline offers "Name is right", which
silences that flag (stored with the plate checks) so flags stay meaningful.

New outline (w): click corners on either half (clicks on the micrograph half
fold over the midline onto the drawing half); finish with Enter, a
double-click or the first corner (large target); Backspace drops the last
corner; the same name box opens where it closed.

Reshape (e): drag corners, click an edge to add a corner, double-click a
corner to delete it. Delete key or the red button in the name box deletes an
outline (warning first if drawn ROIs in this study sit on it).

Next problem walks outlines with no name, a known misread, a name used twice
by outlines a person should tell apart, or a name not in the legend; it zooms
to each and opens the name box. When a plate has none left it offers "Mark
checked, next plate" (no separate tick box).

Merged areas (owner's choice on a card): draw the real areas with
New outline over the merged one, then delete it. No Split or Merge tool in the
first version.

Update atlas is not on this page; it lives in Set up > Atlas (6.5).

**Every atlas** (owner, 2026-12-15): the page works on every plate set the
app can use, built-in or added from Fiji. Two kinds exist:
- Outline atlases (`polygons.csv`: Wullimann, Teleocichla, Fiji imports):
  edit outlines as above.
- Dot atlases (`seeds.csv`: the salmon atlas): a region is a set of coloured
  dots and the curator draws the area around them (`region_hulls`). Here the
  same page edits dots: click a dot or name to rename the region (all its dots
  on that plate, or just one), New region places a dot and names it, Reshape
  becomes move/delete dots (the area follows). Same name box, Next problem,
  Save, Export and Update atlas. The checks differ: "not in legend" uses the
  set's own region list where no legend exists.
A plate stays one kind; the page never mixes outlines and dots on a plate
(04l picks outlines per plate when a plate has any).
Stable identity on dot atlases is region + part (hulls carry no `pid`), which
6.1's matching already uses.

Saving (Save and close):
1. Back up the set's CSVs to `<out_root>/atlas/_backups/<set>_<timestamp>/`
   (first save of a session only).
2. Write `polygons.csv` (with `poly_id`, status `reviewed` for every touched
   outline) and regenerate the `regions` column of `plates.csv`, each
   atomically (write beside, then replace).
3. Append to `<out_root>/atlas/<set>/changes.csv`: time, plate, poly_id,
   kind (rename, add, delete, reshape, split, merge, checked), old name,
   new name.
4. Keep per-plate "checked" in `<out_root>/atlas/<set>/plate_checks.csv`.
5. Rebuild the ROI curator page automatically and mark Measure as out of
   date if any name changed (nothing for the operator to remember).

Images are never written. The page refuses to open while the ROI curator page
for the same study is open with unsaved changes (same busy rule as other
stages).

### 6.3 Renames and existing curation (owner's decision 2)

From `changes.csv` each rename (plate, poly_id, old name → new name) becomes a
**per-plate rename** applied at read time in the same places PR #206 applies
`REGION_ALIASES` (05a, 05d, 04q, the curator page, `read_polygons` callers),
and before the global alias. A drawing under the old name on that plate is
matched to the renamed outline by plate + old name + part, and counted under
the new name from the next Measure. Saved curation and old exports are not
rewritten. Per-plate renames win over the global alias, so plate 71's
upper "VI" can become Dl while the other stays Vl.

### 6.4 Export corrections

"Export corrections…" in the Atlas curator writes one zip:
`polygons.csv`, `plates.csv`, `changes.csv`, `plate_checks.csv`, and a short
README naming the set and the app version. No images, no study data. The
maintainer applies it to `atlas/<set>/` in the repo (for Teleocichla, also to
`region_names.csv`), bumps the set's version (6.5), and ships it in a release.
A helper script checks and applies a corrections zip (validation as
`ls_atlas_import` does: plate ids exist, vertices on the plate, names set).

### 6.5 Update atlas

- Each shipped polygon set gets `atlas_version.json`: version, the digests of
  its CSVs, and the digests of earlier shipped versions. A study copy whose
  digests match an earlier shipped version is "untouched"; otherwise it is
  "edited here".
- On opening a study, if the shipped set is newer than the study copy, Set up >
  Atlas shows "Atlas update available" and an **Update atlas…** button.
  Never automatic: `seed_from_bundle` stays copy-when-absent only.
- The dialog (as in the mockup) lists, per plate: what changes (renamed,
  added, removed, reshaped outlines), how many of this study's sections and
  drawn ROIs sit on that plate, and for plates edited here a choice: keep mine
  or take shipped (default keep mine).
- "Back up and update": backs up the set folder's CSVs and the study's
  `curation/*.json` to `<out_root>/atlas/_backups/`, then replaces only the
  CSVs and the version file, atomically. Images are copied only where missing;
  a shipped image whose bytes differ from the study's is refused for that
  plate and reported.
- Renames brought in by the update are added to the study's rename list (6.3)
  with the same rule: from the next Measure, old results kept. Old→new outline
  matching uses `poly_id`, or geometry overlap for copies made before ids
  existed (the backup holds the old set, so the old numbering can be
  recomputed with the study's mirror setting).
- Then Rebuild page for the ROI curator, Measure marked out of date if any name
  changed.

### 6.6 Calls made after the builder check (mine, open to correction)

- **04x and its review import.** Once a set has `poly_id`s or a
  `changes.csv`, 04x refuses to rebuild that set's `polygons.csv` (it says to
  use the Atlas curator, or pass `--force`, which backs up first).
  `04x --import-review` keeps working but assigns ids and appends to
  `changes.csv`. Guard ships in PR 1.
- **Copies made before versioning.** A maintainer script computes the CSV
  digests of every past release's shipped sets from git history into each
  `atlas_version.json`, so a study copy seeded from any earlier release reads
  as untouched and takes the update by default. Copies that match nothing
  (built by 04x in the study, or hand-edited) read as "edited here" and show
  the full diff; default keep mine.
- **Drawings that can't be matched to one outline** (two outlines with one
  old name, as on plate 71, and no `roi_n`/`part` recorded): they keep their
  old name and are listed for the operator in the ROI curator (the same
  "check this ROI" mark as 6.7), never guessed.
- Folder names: shipped polygon sets are `atlas/plates_wullimann` and
  `atlas/plates_teleocichla`; `atlas_version.json` lives in those, keyed like
  `REGION_ALIASES`.

### 6.7 ROIs drawn on an outline that is later split, reshaped or deleted (owner's decision 4)

Chosen on a card, 2026-12-15: **mark for a check, keep counting.** Drawn ROIs
on that plate whose outline was deleted, or reshaped so its area moved by
more than 10% (my call, so a corner nudge does not mark everything), get a
"check this ROI" mark in the ROI curator (strip badge on the section and a mark
on the ROI) and keep counting under their name until the operator redraws or
confirms them. Nothing is changed or left out on its own. Confirming clears the
mark (stored with the curation, per ROI). While a section has a marked ROI, the
curator does not ask for the new outlines on that plate as missing in Guided
mode, so the same tissue is not drawn twice by accident; they can still be drawn
by hand. 06a carries a `qc_atlas_changed` 0/1 column so results show which ROIs
still sit on a changed outline. The mark comes from `changes.csv` (and from
Update atlas, 6.5).

## 7. Delivery (staged, one PR at a time, each from main)

1. Stable region identity (6.1), with tests on an existing-study fixture:
   same numbers when nothing changed; adding an outline leaves done-ness right.
2. Atlas curator page + save + per-plate renames (6.2, 6.3).
3. Export corrections + apply helper (6.4).
4. Update atlas (6.5) and `atlas_version.json` for the shipped sets.
5. Data PR: the owner's corrections to the shipped Wullimann set (plate 71
   Dl, merged areas, missing outlines), made with the tool.

Each PR keeps started studies working; Fable reviews each before it leaves draft.
User guide and UI design guide updated in the PR that adds the visible part.

## 8. Left to the builder

- Exact file and function names, test layout.
- Geometry-overlap threshold for matching old/new outlines.
- Icons (Material Symbols, per the UI design guide).
