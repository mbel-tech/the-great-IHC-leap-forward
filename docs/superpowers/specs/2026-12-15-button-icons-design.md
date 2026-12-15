# Button icons (Material Symbols): design

Date: 2026-12-15. Reviewed by the owner in an interactive deck, with picks
and comments recorded per button. Advisor: Fable.

## Intent

Give the ROI curator page and the desktop app consistent icons, so people can
find a button again quickly. Today they see a mix of text symbols (★ ⚑ ✕ ⛶ ▸ ◂
‹ › ↺ ⌂, a Georgia "i", "(f)" shortcut brackets) that render differently on
every computer (★ and ⚠ can become colour emoji on macOS, and ⛶ is missing
from many Windows fonts).

## Goals

- Icons from Google Material Symbols (Apache 2.0), Rounded style, weight 400,
  grade 0, 18 px beside text and 20 px when shown alone.
- Icon plus label on almost every button. Icon-only where the owner chose it,
  or where the meaning is universal.
- An on/off button's icon fills in (FILL 1) while it is on. The icon layer
  does not depend on any colour: the glyph draws in `currentColor`, and "on" is
  read from `aria-pressed="true"` (set by the page's `pressed()` helper) or the
  existing on-classes. Which colours an on button wears is the UI design
  guide's decision, not this spec's (the curator redesign moves to neutral
  tiles with one shared selected look).
- Remove the stray text symbols the icons replace: arrows (‹ › ▸ ◂), ⛶, ★ ⚑ ✕
  ✓ suffixes on toggles, ↺, ⌂, the italic "i" and the "(k)" brackets around
  shortcut hints. Shortcut hints stay, drawn as key caps without brackets.
- Works offline from file:// and in the app's embedded view.
- Full compatibility with studies already started. No change to curation
  files, exports, ids, handlers or shortcuts. Old built pages keep working,
  and Build page brings the icons in.

## Non-goals

- No icons on standard dialog buttons (OK, Cancel, Save, Close, Apply, Open)
  or on menu entries.
- The Shotgun deck file is not touched.

## Approaches considered

1. Subset variable font: one build script, one manifest, embedded in the
   page's style block and loaded in Qt. About 10 KB. Fill toggles come free.
   **Chosen.**
2. One SVG per icon: about ten times larger in the page, and needs two
   pictures for every on/off button.
3. Linking Google Fonts: breaks offline use. Rejected.

## How it is built

- Build tool `tools/build_icons.py`. It reads `app/assets/icons.json` (name →
  Material Symbol) and checks every name against the upstream codepoints
  file. It subsets the pinned upstream font with the fontTools command line,
  keeping only the FILL axis (wght 400, GRAD 0, opsz 20 pinned). It writes:
  - `app/assets/icons.woff2` for the pages, injected as a data URI under the
    private family name "LS Symbols";
  - static TTFs (outline and filled) for Qt;
  - a generated CSS block.
  The outputs are committed, so there is no runtime dependency.
- Pages:
  - A `data-ic="name"` attribute on each button.
  - The icon is drawn by CSS `::before`, so status() rewriting textContent
    cannot remove it.
  - The CSS block goes into `<style>`, never `<script>` (tests lift the
    largest script block).
  - Toggles get `aria-pressed`.
- Qt:
  - `QFontDatabase.addApplicationFontFromData`.
  - An `icon(name)` helper with a QIconEngine that paints the glyph in the
    widget's text colour, so disabled, primary and danger buttons work.
- Licence: a third-party notice (Apache 2.0 text, upstream commit, "subset
  and instanced") in the installers and REFERENCES.md. A one-line credit goes
  in each built page.

## Behaviour change the owner asked for

- **DAPI button**: label is just the nuclear stain's name ("DAPI"). It works
  like Marker: on means the layer is shown, off means hidden. Only the button
  wording and on/off look change; the saved view state and the drawing are the same.
- **Step list**: "Instrument characterisation" reads "Instrument".
- **Keyboard shortcuts button**: keyboard and help symbols combined, shown as
  `keyboard_alt` with a small `help` badge.

## Owner's picks (differences from the recommendation)

Rail:
- Hulls → pentagon.
- Rotate → icon only.
- Guided → route.
- Skip ROI → step_over.
- Interpolate plates → auto_fix_high.
- Outline → activity_zone.
- DAPI → grain, in the rail and in the review pane.
- Move (PR 196) → pan_tool, icon only.
- Undo last → icon only.
- Hide panel → icon only.

Panes and bars:
- Cut in two and Undo cut → icon only.
- Earlier / Later → move_up / move_down.
- Scanner order → format_list_numbered.

Header:
- Shotgun → slide_library.

Pop-ups:
- Close → icon only.
- ROI filter → filter_list.

App:
- Prepare → conveyor_belt.
- Show log → receipt_long.
- Reset → reset_settings.
- Delete → icon only.
- Done → task_alt.
- Tutorial → menu_book.
- Read settings → auto_fix_high.
- Move left / right → chevron_left / chevron_right.

All other buttons use the recommendation. The deck stores the full list
(artifact 65045550-3404-4174-b282-7d607f25e12b, collection `picks`).

## Order of work (draft PRs from the latest main)

1. Icon build tool, font, notice, curator page (rail, header, panes, review,
   pop-ups, marks), DAPI wording and symbol clean-up, and updated tests.
2. App: step list, action buttons, (i) and reset buttons.
3. The other generated pages (count check, level curator, Wullimann polygons,
   plate reframe, build curator, atlas match).

Part 1 waits for the two curator PRs in flight (curator fixes, Move tool
#196) to merge, or rebases onto them.

## Left to the builder

- The exact key-cap styling.
- The half-width rail cells at a narrow window and at 150% Windows scaling.
- Retaking guide screenshots afterwards.
