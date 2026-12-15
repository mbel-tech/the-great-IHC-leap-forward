# Button icons, part 1 (icon tool + ROI curator): implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a small Material Symbols icon set and put the owner's icons on
every ROI curator control. Remove the old text symbols. DAPI and Marker become
plain show/hide toggles.

**Architecture:**
- A developer tool subsets the pinned upstream variable font into a few
  committed files under `scripts/icons/`.
- `scripts/ls_icons.py` turns the manifest into one CSS block: an
  `@font-face` with a data URI, plus one `[data-ic="name"]::before` rule per
  icon.
- `04l` inserts that block into the page's `<style>` before filling the
  template. Buttons carry `data-ic`, so the icon survives `status()`
  rewriting their text.

**Tech Stack:** Python 3, fontTools (build time only, CLI entry points), plain
CSS/JS in `scripts/roi_curator_page.html`, the node page suites in
`tests/*.test.js`, and the Python suites run by `tests/run.sh`.

**Spec:** `docs/superpowers/specs/2026-12-15-button-icons-design.md`

## Global Constraints

- Upstream: `google/material-design-icons` at commit
  `10ecc14790612ca8fd164e3f4ffe9c16fc50d5b7`, file
  `variablefont/MaterialSymbolsRounded[FILL,GRAD,opsz,wght].ttf`.
  Apache-2.0.
- Pinned axes: wght 400, GRAD 0, opsz 20. FILL kept variable in the woff2.
- Private family name: `LS Symbols`.
- Sizes: 18 px beside text, 20 px icon-only, 6 px gap.
- Icon CSS goes only in `<style>`, never in `<script>`: `tests/run.sh` lifts
  the largest `<script>` block.
- No change to curation files, exports, element ids, handlers or keys.
  Pages built before this keep working.
- No runtime dependency: generated files are committed, and fontTools is
  needed only to rebuild them.
- No mention of any real study in the repo.

## Review Focus

1. **Font fails to load** (old QtWebEngine, or blocked data URI): every
   button must still show its label. Icon-only buttons keep `aria-label`
   and `title`. Test: the built page still has the text label of every
   labelled button.
2. **`status()` rewrites** must not drop the icon. Test: after toggling
   Favourite, Hulls and Guided, `textContent` is the plain label and
   `data-ic` is unchanged.
3. **A `data-ic` name with no rule** would draw nothing. Test: every
   `data-ic`/`data-ic2` value in the template and in JS string literals
   is in `icons.json`.
4. **A custom stain name** (e.g. "Hoechst") on the DAPI button: the label
   is the stain name exactly, with no "Show"/"Hide". Test via
   `FILTERS.nuclearLabel`.
5. **Narrow rail:** the half-width Look buttons must not truncate the
   stain name at 840 px. Checked in a browser screenshot, not a suite.

---

### Task 1: Icon assets and build tool

**Files:**
- Create: `tools/build_icons.py`
- Create: `scripts/icons/icons.json`
- Create (generated): `scripts/icons/ls-symbols.woff2`,
  `scripts/icons/ls-symbols.ttf`, `scripts/icons/ls-symbols-filled.ttf`
- Create: `scripts/icons/NOTICE.txt`
- Modify: `REFERENCES.md`
- Test: `tests/test_icons.py`

**Interfaces:**
- Produces `scripts/icons/icons.json` with:
  - `upstream`: repo, commit, file, licence
  - `axes`: `{"wght":400,"GRAD":0,"opsz":20}`
  - `icons`: name → hex codepoint string, sorted by name
- Produces `python tools/build_icons.py --font PATH --codepoints PATH
  [--add NAME ...]`. It validates names, adds any `--add` names, then
  writes the three font files and rewrites `icons.json`.

Steps:
- [ ] **Test** `tests/test_icons.py::test_manifest_and_fonts`:
  - every manifest name maps to a 4-hex-digit codepoint;
  - the woff2 cmap holds exactly those codepoints;
  - the woff2 fvar axes are `['FILL']`;
  - both TTFs have no fvar and hold the same codepoints.
- [ ] Run it and see it fail (no files).
- [ ] Write the tool:
  - `fontTools.subset.main([...,'--unicodes=...','--layout-features=','--no-layout-closure'])`;
  - then `fontTools.varLib.instancer.instantiateVariableFont` with
    wght/GRAD/opsz pinned for the woff2, and FILL also pinned (0 or 1)
    for each TTF;
  - save the woff2 with `flavor='woff2'`.
- [ ] Build with the initial name list: every symbol in the spec's picks
  for the curator, plus `polyline`, `keyboard_alt`, `help`, `star` and
  `warning`.
- [ ] Write the NOTICE with the Apache 2.0 text, the upstream commit and
  "subset and instanced".
- [ ] Add a REFERENCES.md entry.
- [ ] Run the test and see it pass. Commit.

### Task 2: `ls_icons` CSS and injection into the curator page

**Files:**
- Create: `scripts/ls_icons.py`
- Modify: `scripts/04l_roi_curator.py`
- Modify: `scripts/roi_curator_page.html`: add the `/*__ICONS__*/` marker
  at the end of its `<style>`
- Test: `tests/test_icons.py`

**Interfaces:**
- `ls_icons.codepoints() -> dict[str, int]`
- `ls_icons.page_css(family="LS Symbols") -> str`. It returns:
  - a one-line credit comment;
  - an `@font-face` with the woff2 as a data URI;
  - a base `[data-ic]::before` rule (font, 18 px, line-height 1, FILL 0,
    `margin-right:6px`);
  - per name, `[data-ic="n"]::before{content:"\XXXX";content:"\XXXX"/""}`;
  - per name, `[data-ic2="n"]::after{...}` for the corner badge;
  - fill rules: `.mode-on,.fav-on,.hard-on,.kill-on,.bg-on,.reg-on,.guide-on,
    [aria-pressed="true"]` then `[data-ic]::before{font-variation-settings:"FILL" 1}`;
  - `.ic-only{font-size:0;padding:6px 7px}`, with
    `.ic-only[data-ic]::before{font-size:20px;margin:0}` and
    `.ic-only::after{display:none}`.
- `ls_icons.inject(page: str) -> str` replaces the `/*__ICONS__*/` marker
  once. It raises if the marker is missing.

Steps:
- [ ] **Tests**:
  - `test_page_css_rules`: a rule exists for `star`, content `"\e838"`;
    the data URI decodes to the woff2 bytes; `"__"` does not appear in
    the CSS (IO.fill safety).
  - `test_inject_once`: raises without the marker.
- [ ] In 04l, `PAGE = ICONS.inject(PAGE)` right after the read. The stamp
  then hashes the injected template.
- [ ] Run the tests. Commit.

### Task 3: Curator controls get icons; old symbols go

**Files:**
- Modify: `scripts/roi_curator_page.html`
- Modify tests that assert the old suffixes:
  - `tests/hard.test.js:24`
  - `tests/interpolate.test.js:91`
  - `tests/review.test.js:212,231`
  - `tests/test_review_colour.py:287`
- Test: `tests/icons.test.js` (new page suite)

Per-control `data-ic` follows the spec's picks, with the recommendation
where the owner made no change. Icon-only controls get class `ic-only` and
keep their text for screen readers (font-size 0):
- rotBtn
- moveBtn
- undoBtn
- railHide
- cutApply and cutUndoBtn
- keysClose
- the zoom − and +
- the four pane arrows
- revStep ‹ ›
- interpInfoBtn
- keysBtn

Glyph swaps happen in JS by setting `dataset.ic`:
- revFullBtn: `fullscreen` ↔ `fullscreen_exit`
- the Hide panel / Tools pair: already two buttons

The Shortcuts button: `data-ic="keyboard_alt" data-ic2="help"`, label
"Shortcuts" shown.

Steps:
- [ ] **Test** `tests/icons.test.js`:
  - after `toggleFav()`, `favBtn.textContent === "Favourite"` and
    `aria-pressed === "true"`;
  - `hardBtn` reads "Hard to attribute"; `exclBtn` reads "Excluded";
  - `interpBtn` reads "Interpolate plates";
  - `dapiBtn.textContent === FILTERS.nuclearLabel` with `mode-on` while
    shown, and after `toggleDapi()`, no `mode-on` and `aria-pressed`
    "false";
  - `markBtn.textContent` is the marker label, with no Show/Hide;
  - every `data-ic` in the page source is a key of `codepoints()` (read
    from a JSON the runner passes; the suite reads
    `scripts/icons/icons.json` directly).
- [ ] Update the five old assertions to the plain labels.
- [ ] Edit the template:
  - add the `data-ic` attributes and `ic-only` classes;
  - drop the ✓ ★ ⚑ ✕ suffixes in `status()`, `interpBtnState`,
    `cutBtn`, revLayer label code and `revFsRestore`, and set
    `aria-pressed` there;
  - change "&#9974; Full" / "✖ Exit" to "Full" / "Exit" plus the
    `dataset.ic` swap;
  - change "Tools &#9656;" to "Tools" and "&#9666; Hide panel" to
    "Hide panel";
  - make ‹ Earlier / Later › and the ‹ › arrows plain text plus icon;
  - replace ★ in the counts and ⚠ in the strip and area-check lines with
    `<span class="ic" data-ic="star|warning">`, with a filled star;
  - make DAPI and Marker labels the channel name, with `mode-on` and
    `aria-pressed` while the layer is shown;
  - review-pane layer buttons: `mode-on` while on, no ✓;
  - draw `data-k` hints as key caps:
    `content:attr(data-k)`, 1 px border in currentColor, 4 px radius,
    `font:600 11px ui-monospace`, opacity .75, no brackets.
- [ ] Run `bash tests/run.sh`. All 44 page suites plus the new one must
  pass. The Python suites that fail on main for missing optional
  libraries stay as they were:
  - test_config_resolver
  - test_export_outlines
  - test_share_training
- [ ] Screenshot the built test page at 1366×768 and 840 px with
  Playwright and check it. Commit.

### Task 4: Draft PR

- [ ] Push `claude/project-thread-0r6rvv`.
- [ ] Open a draft PR with the attribution lines. Assign and request a
  review from the owner. Subscribe to it.
- [ ] Message the redesign thread with the PR number and the data-ic how-to.
