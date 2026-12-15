# ROI curator window redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the ROI curator page layout into the owner's agreed design:
- a one-row header
- a left panel with Slide / Plate / Curate / Undo action cards and Extra commands
- a right "This section" panel
- hideable panels, strip and plate slider
- a shortcuts pop-up generated from one KEYS table

**Architecture:** Only `scripts/roi_curator_page.html` changes (markup, CSS, script); 04l keeps generating it.
- Elements are moved, never recreated. Every existing id and onclick handler survives.
- Tiles get their key cap from `data-k` and their icon from `data-ic`, both drawn by CSS (`::after` / `::before`). This is because `status()` rewrites button text.
- Behaviour additions:
  - Reshape is a flag on the existing Move mode.
  - Landmarks gets a button.
  - New keys: e, l, w.
  - New view-only localStorage switches.

**Tech Stack:** Vanilla JS/CSS in one generated HTML page. The Node suites run via `tests/run.sh` against the lifted largest `<script>`. Python pytest runs against the built page.

**Spec:** `docs/superpowers/specs/2026-12-15-curator-redesign-design.md`

## Global Constraints

- Every id present in `scripts/roi_curator_page.html` on main eef112a is still present exactly once. Every `onclick` handler name still exists.
- No change to curation storage, the export CSVs, the Shotgun deck or the Review screen layout.
- CSS goes in `<style>`, never in a `<script>`. Never write the literal opening script tag inside the page outside the real script blocks: the test lifter's regex would break.
- Existing keys keep their meaning, with one exception: `p` in Outline keeps working as an alias for `w`, flagged for removal.
- `b` stays unbound (see the keydown comment).
- On = Assign-plate look: border and text `var(--accent)`, background `#ddf4ff`. Red only for Clear.
- At 1366×768 the header is one row and the left panel needs no scroll. Narrower windows still wrap and scroll the page (the "THE PAGE SCROLLS" rule in the page CSS).
- New localStorage keys use the existing `ls_roi_curator_v1_` prefix. All default to shown.
- No mention of any real study in code, tests or docs.

## Review Focus

1. **The page is opened inside the app at about 320 px height and narrow widths.** The panels must wrap and the document must scroll, never clip. Check with screenshots at 840×600 in Task 7.
2. **An older study page saved with the rail hidden (`rail-off`).** It must open with the Tools tab visible, and p must bring the panel back. Test in Task 3.
3. **Review mode active.** The new keys e, l, w must not fire while `revOn`. Test in Task 6.
4. **A key pressed while a text box has focus** (filter popover, shortcuts search). It must type, not trigger. Test in Task 6.
5. **Clicking an Extra commands mode, then pressing Esc.** The card must be closed, and the mode left the way Esc does today. Test in Task 3.

---

### Task 1: Id and handler guard

**Files:**
- Create: `tests/golden/curator_ids.txt` (sorted ids from main's page)
- Create: `tests/test_curator_layout.py`

**Interfaces:**
- Produces: `curator_ids.txt`, which is the contract every later task must keep.

- [ ] Generate the golden list from main's `scripts/roi_curator_page.html` with `re.findall(r'\bid="([^"]+)"', html)`, deduplicate and sort. Do the same for `onclick="(\w+)\(` names into a second section headed `# handlers`.
- [ ] Write `test_every_main_id_survives`: every golden id appears exactly once in the page template.
- [ ] Write `test_every_main_handler_survives`: every golden handler name still appears in some `onclick`.
- [ ] Run `python -m pytest tests/test_curator_layout.py -q`. Expected: PASS on the unchanged page.
- [ ] Commit.

### Task 2: KEYS table drives the shortcuts pop-up

**Files:**
- Modify: `scripts/roi_curator_page.html` (`#keysDlg` markup, new `KEYS` const, `keysRender()`, the search input `#keysFind`)
- Create: `tests/keys_table.test.js`
- Modify: `tests/run.sh` (add the suite)

**Interfaces:**
- Produces: `const KEYS = [{screen:"curate"|"review", group:string, keys:string[], words:string, isNew?:true}]`.
- Produces: `keysRender(filter:string)`, which fills `#keysList`.
- Group order: Move around, Slide, Plate, Curate, Extra commands, This section, Undo and panels, Review screen.

- [ ] Write the test.
  - Read `tests/build/curator.js` as text. Split the keydown handler at `if(revOn){`. Collect every `e.key==="X"` literal in each part.
  - Normalise case and the aliases `= → +`, `_ → -`, `< → ,`, `> → .`.
  - Assert each key is in some KEYS row of the matching screen.
  - Also assert `keysRender("undo")` leaves only rows whose words contain "undo".
- [ ] Run it. Expected: FAIL (KEYS not defined).
- [ ] Add KEYS, including e, l, w with `isNew:true`. Then replace the two `.keyscols` divs with `<div id="keysList" class="keyscols">`, filled by `keysRender`. Add the search box. Keep the explanatory `<p>` paragraphs and the colour legend below the list. Use the spec's wording: Reset tilt, Reset order, Atlas fill.
- [ ] Run `bash tests/run.sh`. Expected: keys_table and keys PASS, and the others unchanged.
- [ ] Commit.

### Task 3: Left panel cards and Extra commands

**Files:**
- Modify: `scripts/roi_curator_page.html` (`#rail` markup, rail CSS, `status()` labels, `coach()`)
- Test: `tests/rail_layout.test.js`, and `tests/test_curator_layout.py` (extend)

**Interfaces:**
- Produces:
  - `extraToggle(open?:boolean)`
  - `#extraBtn`, `#extraCard`
  - `#lmBtn` (`landmarksMode()`, which turns off guided, bg, rot, cut, move and outline)
  - `#reshapeBtn` (`toggleReshapeMode()`)
  - global `reshapeOnly:boolean`
- Consumes: the existing toggle functions.

- [ ] Write `test_rail_card_order`. Parse the template and assert that the `#rail` `.cd` titles read Slide, Plate, Curate, Undo action in that order. Assert that `#extraCard` contains `#selBtn`, `#addRoiBtn`, `#outlineBtn`, `#outlineResetBtn` and `#lmBtn`. Assert that `#outlineOkBtn` has `hidden`.
- [ ] Write `rail_layout.test.js`:
  - `extraToggle(true)` opens the card.
  - Pressing `#outlineBtn` from the card closes it.
  - `landmarksMode()` leaves `guided===false` and `moveMode===false`.
  - Old-rail-off: with `localStorage[RAIL_KEY]="off"`, the body has `rail-off` and `railToggle()` clears it.
  - Escape after picking Outline from the card leaves `extraOpen===false`.
- [ ] Run both. Expected: FAIL.
- [ ] Move the markup into the cards following the spec's Layout section. Then:
  - Add `data-k` and `data-ic` to every tile, using the icons from the spec and the icons thread.
  - Add `.tile` CSS: 4-column grid, horizontal tiles in Slide, key-cap `::after` from `attr(data-k)`.
  - Restyle `#railShow` as the vertical Tools tab.
  - Make the panel scroll when needed. `extraToggle` scrolls `#rail` to the end.
- [ ] Update `status()` labels to the spec's table (no ✓ / ⚑). Update the label assertions in `hard.test.js` and `interpolate.test.js` to match.
- [ ] Add `reshapeOnly`. In move mode's pointer-down, when `reshapeOnly` is set, skip the whole-region drag branch. Corners, edge-add and Delete stay. The coach shows "Reshape".
- [ ] Run `bash tests/run.sh` and `pytest tests/test_curator_layout.py`. Expected: PASS, with move.test.js unchanged.
- [ ] Commit.

### Task 4: Show row (DAPI / Marker / Atlas fill)

**Files:**
- Modify: `scripts/roi_curator_page.html` (`dapiBtnState`, `markBtnState`, hull button state)
- Test: `tests/channels.test.js` (extend); `tests/test_review_colour.py` (labels only, if it asserts curate-side text)

- [ ] Write a test: when the DAPI layer is visible, `#dapiBtn` has class `on` and `aria-pressed="true"`, and its text is exactly the counterstain name. Toggling hides the layer and removes `on`. Write the same for Marker and Atlas fill (`hullsOn`).
- [ ] Run. Expected: FAIL (today lit means hidden).
- [ ] Invert the lit meaning. Drop "Show" / "Hide" from the labels. Use an independent toggle per button.
- [ ] Run the suite. Expected: PASS.
- [ ] Commit.

### Task 5: Header, Filter popover, Export menu, right panel

**Files:**
- Modify: `scripts/roi_curator_page.html` (header markup and CSS, `#side` markup, `sideToggle()`, `#sideShow` tab)
- Test: `tests/test_curator_layout.py` (extend), `tests/rail_layout.test.js` (extend)

**Interfaces:**
- Produces:
  - `filtToggle()`, `expToggle()`
  - `sideToggle(on?)`, with key `ls_roi_curator_v1_side`
  - `#filtPop`, `#expMenu`, `#sideShow`

- [ ] Write the tests.
  - `#favOnly`, `#hardOnly` and `#hideExcl` are inside `#filtPop`.
  - `#expDirBtn`, `#sidesChk`, `#shotBtn`, `#shotRegBtn`, `#shotWhy`, `#expStat` and `#shotStat` are inside `#expMenu`.
  - `#savedAt` is inside `header`.
  - `#favBtn`, `#hardBtn`, `#noroiBtn` and `#exclBtn` are inside `#side`.
  - `#slider` is inside `.pane` (plate).
  - JS: `sideToggle()` flips `side-off` on the body and stores the state.
- [ ] Run. Expected: FAIL.
- [ ] Move the markup.
  - Popovers close on an outside click and on Esc.
  - The right panel becomes a "This section" card (marks 2×2, `#secInfo`, `#rotInfo`, `#cutInfo`, cut row) and a Progress card.
  - `#slider`, `#plName` and `#plGuess` go into an overlay bar in the plate pane, with a hide chevron. Use `plBarToggle()` with key `ls_roi_curator_v1_plbar`, plus a "Plate N" restore button `#plBarShow`.
- [ ] Run the suites. Expected: PASS.
- [ ] Commit.

### Task 6: New keys e, l, w and the p alias

**Files:**
- Modify: `scripts/roi_curator_page.html` (keydown handler)
- Test: `tests/keys.test.js` (extend)

- [ ] Write the tests:
  - `e` toggles reshape. In review mode it does nothing.
  - `l` toggles `side-off`.
  - In Outline mode, `w` calls the new-piece path and so does `p` (alias). Outside Outline, `p` toggles the rail.
  - `e` while target is INPUT does nothing.
  - `b` still does nothing.
- [ ] Run. Expected: FAIL.
- [ ] Add the branches. Put the comment `// p alias for w: remove after v2.14` on the alias.
- [ ] Run. Expected: PASS, including keys_table.
- [ ] Commit.

### Task 7: Strip, coach line, look; verify in a browser

**Files:**
- Modify: `scripts/roi_curator_page.html` (strip render: open-section ring and caret, title row with `#stripHide`, `#stripShow` bar with key `ls_roi_curator_v1_strip`, scroll cue; coach single line with mode tag; selected style for all on-classes; focus-visible; disabled)
- Test: `tests/rail_layout.test.js` (extend: `stripToggle()` stores the state, and `#stripShow` is shown when hidden)

- [ ] Write the test, run it (FAIL), implement, run it (PASS).
- [ ] Build the page from the synthetic study:
  - `python3 tests/_curator_study.py $S`
  - `LS_CONFIG=... python3 scripts/04l_roi_curator.py --worklist --rgb --no-seed --out /tmp/cur/curator.html`
  - Screenshot with Playwright at 1366×768, 1600×900 and 840×600. Also screenshot with Extra open, with the shortcuts pop-up open, and with every panel hidden.
  - Expected:
    - The header is one row at 1366.
    - The left panel has no scrollbar at 768 with Extra closed.
    - Nothing is clipped at 840×600: the page scrolls.
- [ ] Run the full `bash tests/run.sh` and `pytest -q tests`. Expected: all PASS.
- [ ] Commit, push, and open a draft PR.
