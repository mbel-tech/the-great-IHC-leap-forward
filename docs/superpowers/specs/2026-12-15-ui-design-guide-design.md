# UI design guide: design

Date: 2026-12-15. Advisor: Fable.

## Intent

One place in the repo that says how the desktop app (`app/`) and the ROI
curator page (`scripts/04l_roi_curator.py` + `scripts/roi_curator_page.html`)
look and behave, so that every new button, screen or shortcut stays
consistent. The rules from the earlier UI handoff survive only as code
comments that cite a document no longer in the repo. Since then, new rules
have been decided in the icons and curator-redesign work.

Written now from what is decided. It is brought up to date when the icons
work (spec `docs/superpowers/specs/2026-12-15-button-icons-design.md`,
PR #198) and the curator redesign merge.

## Goals

- `docs/guides/ui-design-guide.md`, a contributor reference next to the
  technical guide. There is no wiki page, because the wiki is for users.
- Every rule carries a status line:
  - **Built**: true on main.
  - **Decided, not built**: decided, and cites its spec.
  - **Proposed**: not yet confirmed by the owner.
- Facts that live in code are generated into the guide between
  `<!-- ui:<key> -->` markers by `docs/make_ui_tables.py`.
  `tests/test_ui_guide.py` fails when the guide drifts, the same pattern as
  the technical guide.
- The other docs link to it, and the stale "section 3.1 / 6.3" comments in
  the code point to it.

## Non-goals

- No new UI behaviour. The icons and the curator layout are built by their
  own threads; this guide links their specs and does not repeat them.
- No dark theme.
- No restyle of the other generated pages (level curator, count check and
  others). The guide only records that they are still dark and use the old
  accent.

## Anti-goals

- No sample data from any real study in the examples. Use generic names
  such as `A01`.
- No rule that would break a started study. Ids, handlers, keys and stored
  state stay as they are.

## Approaches

1. **Guide plus generated tables and drift tests.** Chosen by the owner.
   Tables stay true as buttons and keys change.
2. Hand-written guide only. Quicker, but its tables go stale silently.

## Contents

1. Scope, status legend, the compatibility rule (move elements, never
   recreate ids, handlers, keys or storage).
2. Principles:
   - neutral until on;
   - one selected look everywhere;
   - red only for destructive actions;
   - a solid fill only for the single confirming action of a view;
   - status never shown by colour alone.
3. Colour tokens (generated from `app/theme.py`) and button states: resting,
   hover, on/selected, disabled, focus, primary, danger.
4. Type, spacing, radii, hit sizes. The curator's 44 px tile grid and 14 px
   key cap are marked Decided, not built.
5. Icons: a summary of the icons spec with a link. The icon table is
   generated from `app/assets/icons.json` once that file exists.
6. App layout: step column, screen header, stage rows, cards, drawer,
   dialogs, and the `kind` / object-name roles the stylesheet styles.
7. Curator layout:
   - today's layout (Built);
   - the redesign (Decided, not built): one-row header with one Export menu,
     left cards Slide / Plate / Curate, joined pairs, right-panel marks,
     hideable panels, strip and plate slider, and the Extra commands card.
   - It links the redesign's design doc.
8. Other generated pages: their state today.
9. Naming:
   - verb first, sentence case;
   - the "Reset X" family (Reset outline, Reset tilt, Reset order on a tile
     with "Restore order" in its tooltip);
   - short tile label against full tooltip;
   - a glossary of decided labels (Skip ROI, Atlas fill = Proposed).
10. Shortcuts:
    - rules for picking a key;
    - the shortcut table, generated from the curator's popup today and from
      the redesign's one `KEYS` table once it exists, with a mode column,
      because Review reuses letters.
11. Accessibility:
    - AA contrast (`#0969da` on `#ddf4ff` measures 4.56:1 and passes);
    - focus ring;
    - `aria-pressed` on toggles;
    - an accessible name on every icon-only button;
    - disabled never faint where the reason matters.
12. Checklists: add a button to the app; add a button to the curator.
13. Known deviations, with file:line, each to be fixed or accepted.

## Generated tables and tests (this PR, on main)

- `tokens`: every colour constant in `app/theme.py`, with its value and
  comment.
- `curator-colours`: the curator page's `:root` variables and its button
  classes, with their resting and on colours.
- `curator-keys`: the shortcut popup as it is today, parsed from the page.
  It is replaced by the `KEYS` table when the redesign lands.
- Tests:
  - the generated tables are current;
  - every curator `:root` colour that shares a role with a theme token has
    the same value;
  - hard-coded hex colours in `app/*.py` outside `theme.py` may not grow
    past today's per-file count (an allowlist file), so new code uses
    tokens;
  - every "Decided, not built" line cites a spec path that exists.

## One code change (owner's rule, 2026-12-15)

Selected / on looks the same everywhere: border and text `#0969da`, fill
`#ddf4ff`.
- `app/theme.py` gets a named `SELECTED_*` set.
- Qt `:checked` (today border `#54aeff`, text `#0550ae`) uses it.
- The curator's shared on-rule text moves from `#0550ae` to `#0969da`.
- Per-function hues stay until the redesign retires them; the guide records
  this as a known deviation.

## After the icons and redesign merge

- Regenerate the icon and `KEYS` tables.
- Flip the matching status lines to Built.
- Rewrite section 7 from the built page.
- Retake the user guide screenshots and update `docs/wiki/Curate.md` with
  the new labels and keys.

## Left to the builder

- The exact wording of the prose.
- Which comments in the code are repointed.
- The format of the allowlist file.
