# UI design guide Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `docs/guides/ui-design-guide.md`, its table generator and the drift tests, and apply one selected look to the app and the curator.

**Architecture:** Same pattern as the technical guide.
- Hand-written prose with generated tables between `<!-- ui:<key> -->` / `<!-- /ui:<key> -->` markers.
- `docs/make_ui_tables.py` reads `app/theme.py` and `scripts/roi_curator_page.html` as text; nothing is imported, so no Qt is needed.
- `tests/test_ui_guide.py` fails when the guide or the code drifts.

**Tech Stack:** Python 3 stdlib (re, ast, json), pytest.

**Spec:** `docs/superpowers/specs/2026-12-15-ui-design-guide-design.md`

## Global Constraints

- Selected / on look: border `#0969da`, text `#0969da`, fill `#ddf4ff`.
- No real study data in examples. Generic names only (`A01`, `Marker`).
- No change to element ids, handlers, keys or stored state.
- Status lines are exactly `Status: Built`, `Status: Decided, not built (spec: <path>)` or `Status: Proposed`.
- Related specs: icons `docs/superpowers/specs/2026-12-15-button-icons-design.md` (PR #198); curator redesign `docs/superpowers/specs/2026-12-15-curator-redesign-design.md` (PR #199). Neither file is on main yet, so a status line may cite a spec that is on an open PR by naming the PR.

## Review Focus

- The guide's markers have been edited by hand or are missing. The generator must refuse to splice, as `make_technical_tables.splice` does.
- A theme constant has no trailing comment. It still gets a table row, with an empty meaning.
- A curator `:root` variable has no theme twin (for example `--ink`). It is listed but not compared.
- A new `.py` file in `app/` has hex colours. The cap test treats a file missing from the allowlist as a cap of 0.
- A status line cites a PR instead of a path. The citation test accepts `(spec: PR #NNN)`.

---

### Task 1: Generator and generated tables

**Files:**
- Create: `docs/make_ui_tables.py`
- Create: `docs/guides/ui-design-guide.md` (skeleton: headings plus marker pairs `tokens`, `curator-colours`, `curator-keys`)
- Test: `tests/test_ui_guide.py`

**Interfaces:**
- Produces:
  - `GUIDE`, `THEME`, `PAGE` (paths)
  - `KEYS = ("tokens", "curator-colours", "curator-keys")`
  - `theme_tokens() -> list[tuple[name, value, comment]]`
  - `curator_root() -> dict[str, str]` (`--name` → value)
  - `curator_classes() -> list[tuple[cls, c, b, onbg, ont]]`
  - `curator_keys() -> list[tuple[keys, meaning]]`, parsed from the `#keysDlg` two-column block: each `<kbd>` run, then the text up to `<br>` or `</div>`
  - `build_tables() -> dict[key, markdown]`
  - `splice(doc, tables) -> str` (raises `ValueError` on a missing or unbalanced marker)
  - `main(argv)` with `--check`

- [ ] Test `test_tables_current`: `splice(doc, build_tables()) == doc`.
- [ ] Test `test_splice_refuses_bad_markers`: a doc missing `<!-- /ui:tokens -->` raises `ValueError`.
- [ ] Test `test_keys_parsed`: `("g", ...)`, `("[ ]", ...)` and `("← →", ...)` are present, and there are at least 20 rows.
- [ ] Run; they fail (no module).
- [ ] Implement, run the generator, and the tests pass.
- [ ] Commit.

### Task 2: Guard-rail tests

**Files:**
- Create: `tests/ui_hex_allowlist.json` (`{"app/workflow.py": 20, ...}`, today's counts from the scan; `theme.py` excluded)
- Modify: `tests/test_ui_guide.py`

- [ ] Test `test_curator_root_matches_theme`. Pairs:
  - `--bg`=BG, `--fg`=TEXT, `--dim`=TEXT_MUTED, `--line`=LINE, `--line-soft`=LINE_SOFT
  - `--accent`=ACCENT, `--ok`=OK, `--warn`=WARN, `--done`=PURPLE_TEXT
  - `--surface`=SURFACE, `--surface-hover`=SURFACE_HOVER
- [ ] Test `test_hex_colours_capped`: per `app/*.py` file except `theme.py`, the hex count is at most the allowlist value (0 if the file is missing). The message names the token module.
- [ ] Test `test_status_lines_cite_specs`: every `Status: Decided, not built (spec: X)` has an X that is an existing path or matches `PR #\d+`. Every `##`/`###` rule section in the guide has a status line, except sections 1 and 13.
- [ ] Run, pass, commit.

### Task 3: One selected look

**Files:**
- Modify: `app/theme.py`:
  - add `SELECTED_LINE = ACCENT`, `SELECTED_TEXT = ACCENT`, `SELECTED_BG = ACCENT_BG`;
  - `QPushButton:checked`, `#advButton:checked` and `QToolButton:checked` use them;
  - repoint the "section 3.1/3.2" comments to the guide.
- Modify: `scripts/roi_curator_page.html`:
  - the shared on-rule fallback and text become `#0969da`: `.mode-on,...{color:var(--ont…)}`, with `--ont` set to `#0969da` for `.btn-plate` and the fallback;
  - per-function `--ont` values stay until the redesign (known deviation);
  - repoint the "(6.3)" comment.
- Test: `tests/test_ui_guide.py`

- [ ] Test `test_selected_look`:
  - theme `SELECTED_*` equal `#0969da`, `#0969da`, `#ddf4ff`;
  - the stylesheet text's `:checked` rules contain `SELECTED_LINE`'s value;
  - the curator `.btn-plate` `--ont` is `#0969da`.
- [ ] Run (fails), implement, run (passes).
- [ ] Run the existing curator and theme tests: `pytest tests -q -k "theme or curator or page"` and `node --test tests/*.test.js` if present. They pass.
- [ ] Regenerate the tables (tokens changed) and commit.

### Task 4: Guide prose and links

**Files:**
- Modify: `docs/guides/ui-design-guide.md` (sections 1–13 from the spec, status lines, known deviations with file:line from the Fable review)
- Modify: `docs/guides/technical-guide.md` (one pointer line in the browser-curators and app chapters)
- Modify: `docs/guides/user-guide.md` (one line in "Where to look for more detail")

- [ ] Write the prose. The test from Task 2 checks the status lines.
- [ ] `python docs/make_ui_tables.py --check` passes. `pytest tests/test_ui_guide.py tests/test_technical_guide.py tests/test_wiki.py -q` passes.
- [ ] Grep the guide for study-style IDs (`[A-Z]{2}\d{2,3}`); none.
- [ ] Commit, push, open a draft PR.
