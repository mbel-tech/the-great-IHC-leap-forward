# Button icons, part 2 (desktop app) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** The PySide6 app's step list and action buttons show the Material Symbols icons the owner picked, drawn from the font part 1 ships.

**Architecture:** `app/icons.py` registers `scripts/icons/ls-symbols.ttf` (outline) and `ls-symbols-filled.ttf` with `QFontDatabase` and hands out `QIcon`s whose `QIconEngine` paints the glyph in a theme colour chosen from the button's `kind` and the icon mode/state (checked = filled + `SELECTED_TEXT`, disabled = `NOTUSED`, primary/danger = white). `decorate(button, name, only=False)` sets the icon, and for icon-only buttons clears the text but keeps it as accessible name and tooltip. Call sites set icons explicitly where each button is made.

**Tech Stack:** PySide6, existing `theme.py` tokens, `scripts/icons/icons.json`.

**Spec:** `docs/superpowers/specs/2026-12-15-button-icons-design.md`

## Global Constraints

- No icons on dialog OK/Cancel/Save/Close/Apply/Open or on menu entries.
- Studies already started keep working: no config, file or stage id changes.
- Colours only from `app/theme.py` tokens (UI design guide); the icon layer reads `SELECTED_*` for checked.
- Owner's picks: Prepare conveyor_belt; Show log receipt_long; Reset reset_settings; Delete icon only; Done task_alt; Tutorial menu_book; Read settings auto_fix_high; Move left/right chevron_left/chevron_right. Others per the deck's recommendation.
- "Instrument characterisation" reads "Instrument" (step list, screen title, Tools menu).

## Review Focus

1. A button whose `kind` changes after the icon is set (primary to plain) keeps a readable icon colour.
2. Icon-only buttons stay findable by screen readers and tests (accessible name = old label, tooltip set).
3. A font that fails to register: `icon()` returns an empty QIcon, buttons keep their text.
4. Checkable buttons (Show log, Advanced) fill their icon when checked.
5. Step list at 236 px: title plus icon must not clip.

---

### Task 1: `app/icons.py`

- [ ] Test `tests/test_app_icons.py`: font families register; `icon("star")` is not null and paints non-transparent pixels; the checked/On pixmap differs from Off; unknown name raises KeyError; `decorate(b, "delete", only=True)` leaves text "" with accessibleName and toolTip "Delete"; every name used in app/*.py (`decorate(..., "x")` / `icon("x")`) is in icons.json.
- [ ] Implement; add missing names to the set with `tools/build_icons.py --add`.

### Task 2: Call sites

- [ ] Step list icons (home in Project's circle, tune, conveyor_belt, draw, straighten, bar_chart before titles 1-5); Advanced buttons list_alt / biotech; rename Instrument.
- [ ] Action buttons from the deck table (run, stop, log, open, info, reset, reload, folder, files, save, add, delete, done, cuts, pictures, share, tutorial, import, read, paste, check, manifest, shotgun, reagent, move, send, update, unblind).
- [ ] InfoButton draws the `info` glyph instead of the italic "i"; the ↺ resets draw `reset_settings`.
- [ ] Installers carry NOTICE (scripts/ ships already); user guide wording for Instrument.
- [ ] Full test run; screenshots of main window offscreen.

### Task 3: Draft PR
