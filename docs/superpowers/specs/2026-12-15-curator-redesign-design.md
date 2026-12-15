# ROI curator window redesign: design

Date: 2026-12-15. Agreed with the owner step by step on an interactive mockup
(Design canvas "ROI curator redesign mockup", final version 1797324755-f56f).
Advisor: Fable (first usability review, harmony spec, whole-design review).

## Intent

Make the ROI curator window easier to use at a laptop size (1366 x 768):
regroup the commands around how the owner actually works, and put every
keyboard shortcut in one pop-up behind a visible button.

The owner's order of work is:

1. For all sections: rotate, reorder, cut.
2. Then assign plates.
3. Then draw the ROIs. This is where DAPI or the marker gets hidden.

The left panel follows that order.

## Goals

- At 1366 x 768 the header is one row, and the whole left panel is visible
  without scrolling. Today the header wraps to 3 rows and Draw ROIs sits below
  the fold.
- The left panel holds three cards, stacked in work order: **Slide**,
  **Plate**, **Curate**. Below them come **Undo action** and an
  **Extra commands** button.
- The commands about the open section (Favourite, Hard, No ROI, Exclude) move
  to the right panel, "This section".
- A Shortcuts button (keyboard icon with a "?" key cap) opens a pop-up that
  lists every key. The list comes from one table in the code, and a test
  fails when a handled key is missing from it.
- The left panel, the right panel, the section strip and the plate slider can
  each be hidden, with an icon to bring them back.

## Non-goals

- No change to curation files, localStorage keys, exports, the Shotgun deck,
  or the Review screen's layout.
- No change to what any existing key does, with one exception: `p` in Outline
  mode (see Keys).
- The icon font itself belongs to the icons work (see Dependencies).

## Anti-goals

- **Breaking anything that reaches the page by id or handler name.** The
  suites, the app, the tutorial hooks and the Shotgun deck all do this. Every
  id and every onclick handler is kept. Elements are moved, never recreated
  under new ids.
- **Losing an existing study's state.** Saved curation, the rail-hidden
  setting, disc size and the interpolation switch all carry over.

## Approaches considered

1. **Mode bar on top, with step tabs** (Fable's first option B). The owner
   rejected the tabs: "no step tabs on top".
2. **Left panel showing only the current mode's tools.** This was chosen at
   first, then replaced by the owner's work-order cards, so that nothing
   appears or disappears depending on the mode.
3. **Three stacked work-order cards, with rarely used commands behind
   "Extra commands", and section marks in the right panel. Chosen.**

## Layout (what the owner agreed)

### Header (one row)

- Title.
- Animal select and Marker select.
- A **Filter** button opening a popover with favOnly, hardOnly and hideExcl.
- Counts, each with a tooltip.
- The saved time (`#savedAt`, moved here from the rail foot).
- **Review** (`#revBtn`).
- An **Export** menu button. Its menu holds:
  - Folder... (`#expDirBtn`, `#expDirLbl`)
  - Keep left and right separate (`#sidesLbl`, `#sidesChk`)
  - Export CSVs (the existing exportCsv button)
  - Shotgun and By region (`#shotBtn`, `#shotRegBtn`)
  - `#shotWhy`, `#expStat` and `#shotStat`
- **Shortcuts** (`#keysBtn`).

The `#scope` span stays in the header.

### Left panel (`#rail`, 316 px)

Each card has a small title row. A card title carries no number and no colour.

**Slide.** Two columns of horizontal tiles (icon and label side by side):

| Left | Right |
|---|---|
| Rotate (`#rotBtn`) | Reset tilt (`#rotReset`, r) |
| Scissors (`#cutBtn`, c) | Join back (`#cutJoin`) |
| Earlier (`#ordEarlier`, ,) | Later (`#ordLater`, .) |
| Reset order (`#ordReset`), full width | |

- The title row shows "tilt N° · cut / not cut" (from `#rotInfo` / `#cutInfo`).
- The panel-hide icon (`#railHide`) sits at the right end of the title row.
- Join back is disabled when the section is not cut.
- `#cutApply` and `#cutUndoBtn` keep their own show/hide logic, as a row in
  this card.
- `#cutAsk` stays on the section picture.

**Plate.**

- An (i) icon (`#interpInfoBtn`) sits next to the title. The title row also
  shows the current plate name.
- Tiles: Assign plate (`#assignBtn`, a) and Interpolate (`#interpBtn`, i).
- Below them: `#interpSpacing` and `#interpCheck` as small text, and the
  `#interpNote` explanation opening inside the card.

**Curate.** Three columns:

1. Skip ROI (`#skipBtn`, s), full width.
2. A **Show** row: an eye icon, then a segmented control of
   - DAPI (`#dapiBtn`, labelled with the counterstain name)
   - Marker (`#markBtn`)
   - Atlas fill (`#hullBtn`, h; this was "Hulls")
3. Guided (`#guideBtn`, g), Move (`#moveBtn`, m), Reshape (new `#reshapeBtn`,
   e).
4. Background (`#bgBtn`, d), then the disc-size control (`#roiSize`,
   `#roiSizeVal`, showing "N px" with `[` `]` key caps) spanning two columns.

The title row shows "N of M ROIs".

**Undo action** (always last among the cards):

- Last (`#undoBtn`, u)
- Point (z)
- Region (`#undoPolyBtn`)
- Clear (clearPts), set apart from the others and coloured red.

**Extra commands** button, at the bottom. It opens a card **below** itself,
inside the panel, and the panel scrolls down to show it. The card holds:

- ROIs... (`#selBtn`, o)
- Add ROI (`#addRoiBtn`, n)
- Outline (`#outlineBtn`, t) | Reset outline (`#outlineResetBtn`)
- Landmarks, full width

Picking a mode in the card closes it. While Outline or Landmarks is on, the
button shows that mode ("Extra commands · Outline on") in the selected style.

`#outlineOkBtn` stays in the DOM but hidden: Enter already does it, and the
owner asked for no OK button.

**Panel hidden.** A 28 px vertical tab labelled "Tools" with a
left_panel_open icon. This is `#railShow`, restyled.

### Centre

- `#notices` unchanged.
- The coach line is a single line with an ellipsis. Its mode name is shown as
  a small tag with the mode's icon, in the selected style.
- The two panes have equal height, and both labels sit top-left.
- The plate slider and plate name (`#slider`, `#plName`, `#plGuess`) move from
  the right panel into a bar laid over the bottom of the plate pane.
  - A chevron hides the bar.
  - When hidden, a small "Plate N" button in the corner brings it back.
  - ← → keep working either way.
- The ‹ › section/plate arrows and the zoom bar stay where they are.

### Right panel (`#side`, 206 px), cards

- **This section**:
  - The right_panel_close icon in its title.
  - The section name and "section i of n · tilt".
  - 2 x 2 tiles: Favourite (`#favBtn`, f), Hard (`#hardBtn`, q), No ROI
    (`#noroiBtn`, no key, as today), Exclude (`#exclBtn`, x).
  - `#secInfo` keeps its content.
- **Progress**:
  - ROIs placed (`#fit`, `#regInfo`, `#regKey`)
  - Area check (`#areaQc`)
  - Background discs (`#bgInfo`)
  - Landmarks (`#npair`, `#lmHint`, `#lmlist`)
  - `#plLab`, under ROIs placed
- **Panel hidden.** A 28 px vertical tab labelled "This section".

### Section strip (`#strip`)

- The open section has a dark ring and a small caret above it. Blue keeps
  meaning "plate".
- A title row shows the animal, the count, the colour legend and "a to b of
  n", plus a bottom_panel_close icon to hide the strip.
- When hidden, a 26 px bar reads "Sections · animal · i of n" and brings it
  back.
- A left/right scroll cue shows that more sections exist.

### Look of buttons

- Tiles are neutral (white, grey border) when off.
- **When a button is on (a mode or a toggle), it gets the Assign plate look:
  blue border and text with a light blue fill.** The owner chose this over a
  dark fill. It covers modes, the Show row, the Extra button, and the coach
  tag. The existing `*-on` classes keep working.
- Red is used only for Clear.
- A key cap sits in the top-right corner of a tile (10 px), drawn from
  `data-k` by CSS. status() rewrites the label with textContent, so the cap
  must not be part of the text.
- Icons come from the icons work: `data-ic` on each button, drawn by CSS
  `::before`, with FILL 1 when the button is on.
- Buttons have focus-visible rings and a disabled style, and toggles have
  `aria-pressed`.

### Labels (button, tooltip and pop-up use the same words)

| Before | After |
|---|---|
| Restore tilt | Reset tilt |
| Scanner order | Reset order (tooltip: "put this animal's sections back in scanner order") |
| Hulls | Atlas fill |
| Hard to attribute | Hard (tooltip "Hard: hard to attribute") |
| No ROI here | No ROI |
| ADD ROI | Add ROI |
| Reset (outline) | Reset outline |
| Undo last | Last |
| Clear section | Clear |
| Move / reshape | Move, plus a new Reshape |
| Interpolate plates | Interpolate |

The ✓ / ⚑ suffixes in status() go: the on-style shows the state.

## Keys

All existing keys keep their meaning. New keys:

- **e**: Reshape.
- No key for No ROI (builder check): `b` is deliberately left dead in the
  keydown handler, because it used to place a background disc and muscle
  memory would turn it into a silent mark. My call: keep it dead.
- **l**: hide or show the right panel. This is my call. Shift is not a
  modifier on this page (keys.test.js), so `shift+P` would just be `p`.
- **w**: new outline piece in Outline mode. Today that is `p` inside Outline
  and "hide panel" everywhere else. **p** now always hides or shows the left
  panel. In Outline mode `p` keeps working as an alias for one release and
  shows a note naming `w`. This is my call, to spare fingers that learned it.

Reshape is the existing Move mode with whole-region dragging turned off.
Corners drag, a click on an edge adds a corner, and Delete removes one. Move
(m) stays exactly as it is in PR #196, so move.test.js is unchanged. The two
buttons share the move-mode code through a flag.

Landmarks is "guided off, no other mode", as today. The Landmarks tile turns
off guided and any other mode.

## Builder-check calls (mine, stated to the owner)

- **Show row meaning.** On (lit, blue) means the layer is **visible**, as in
  the mockup and the icons spec ("DAPI works like Marker: on means shown").
  Today a lit button means hidden, and the label flips between Show and Hide.
  The labels become just the counterstain name and "Marker". The three
  buttons stay independent toggles, not one choice. The marker colour stays
  only in the icon. The saved view state is unchanged.
- **Tests.** Assertions that check a button's old wording or its ✓ / ⚑
  suffix (hard.test.js, interpolate.test.js, test_review_colour.py where the
  label changes) are updated to the new words. Behaviour assertions are not
  touched. The Review screen's own buttons keep their ✓ (that screen is out of
  scope).
- **KEYS coverage test.** Each KEYS row names its screen (curate or review).
  - Keys handled inside the `revOn` branch must have a review row.
  - The other keys must have a curate row.
  - Case variants and the existing aliases (`=` for `+`, `_` for `-`, `<` / `>`
    for `,` / `.`) count as the key they alias.
  - Non-letter keys (Escape, Enter, Tab, Delete, Backspace, arrows) need a row
    each, and one row may list several keys ("+ − 0").
- The Landmarks tile is a new button, `#lmBtn`. The `p` alias in Outline mode
  is a flagged branch, marked to be removed in the release after next.

## Shortcuts pop-up

- One `KEYS` table in the script: group, key(s), words, and an optional "new"
  flag. The table builds `#keysDlg`'s lists.
- A search box filters the list.
- The groups:
  - Move around
  - Slide
  - Plate
  - Curate
  - Extra commands
  - This section
  - Undo and panels
  - Review screen
- The existing explanatory paragraphs (drawing a region, Move/Reshape, Rotate,
  Scissors, Outline, Review, the colour legend) stay below the lists.
- **The test** (tests/keys_table.test.js) collects every `e.key===` literal
  from the keydown handler of the lifted script. It fails when one is not
  covered by KEYS. Upper and lower case count as one key.

## Compatibility

- Every id and handler stays. New ids: `#reshapeBtn`, `#lmBtn`, `#extraBtn`,
  `#extraCard`, and the filter and export popover containers.
- New view-only localStorage keys: right panel, strip and plate-slider shown
  or hidden. They use the page's existing key prefix and default to shown.
- Built pages from older versions keep working. Build page brings in the new
  layout (stamped page hash, PR #190).
- Tutorial hooks use `#guideBtn` and `#cSec`; both stay.

## Dependencies and order

- This PR comes after icons part 1 (thread "Add Material Symbols icons to
  buttons"). That PR adds the font, the `data-ic` CSS and aria-pressed, and
  removes the text symbols. This PR then adds `data-ic` to the moved and new
  buttons.
- If icons part 1 is not merged when this is ready, this PR goes up from main
  with `data-ic` attributes in place (they are harmless without the font). The
  second of the two to merge rebases.

## Left to the builder

- Exact pixel sizes, within the mockup's look.
- A compact tier when the window is shorter than about 700 px (the left panel
  already scrolls).
- Folding the right panel automatically below about 1100 px width.
- Where `#scope` sits in the header.
- Retaking guide screenshots afterwards (a separate docs task).
