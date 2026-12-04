# TN region group Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A per-study switch that pools the salmon atlas's four tuberal nuclei into one region, TN, in the ROI curator (one merged outline) and in the results.

**Architecture:** One table in `scripts/ls_regions.py` names the group and its members; `04l` renames the member seeds to TN before hulls are built, and `06a` passes every region it reads through the same table, so curations made before the switch (four names, maybe with `_left`/`_right`) pool into TN too.

**Tech Stack:** Python 3 stdlib, the curator page's plain JS, PySide6 Set up form.

**Spec:** docs/superpowers/specs/2026-12-04-tn-region-group-design.md

## Global Constraints

- Setting path `atlas_region_groups.tuberal`, bool, default false, label "Group tuberal nuclei as TN", Set up > Atlas card, consumers 04l and 06a.
- Members, exactly as the atlas writes them: "Nucleus Anterior tuberal", "Nucleus Lateral tuberal", "Nucleus Posterior Tuberal", "Migrated posterior tuberal nucleus". Pooled name "TN".
- Never edit files under `atlas/` (fingerprints).

## Review Focus

- A side-split region from 05a ("Nucleus Lateral tuberal_left") must pool to "TN_left", not stay unpooled.
- Switch off: names pass through unchanged, byte-identical results to today.
- A study on the Wullimann atlas with the switch somehow on: nothing in it matches, nothing changes.
- A curator ROI selection saved before the switch (SEL holding the old member names) must still select the TN outline.
- A section curated with the four old names must count as having answered TN (guided walk does not ask again).

---

### Task 1: Group table and setting

**Files:** Create `scripts/ls_regions.py`; modify `scripts/ls_config.py` (Key after `atlas_polygon_mirror`), `app/workflow.py` (Atlas card list and basic-view list); test `tests/test_region_groups.py`.

**Interfaces — Produces:**
- `GROUPS: dict[str, tuple[str, tuple[str, ...]]]` = `{"tuberal": ("TN", (members...))}`
- `active(cfg) -> dict[str, str]` member name -> pooled name, for switches on in `cfg["atlas_region_groups"]`.
- `pooled_name(region: str, mapping: dict) -> str`, keeping a `_left`/`_right` suffix.

- [ ] Test: off -> `{}`; on -> 4 entries to "TN"; `pooled_name("Nucleus Lateral tuberal_left", m) == "TN_left"`; `pooled_name("Dl", m) == "Dl"`; key is in Atlas card.
- [ ] Implement, run `python tests/test_region_groups.py`, commit.

### Task 2: Curator merged outline (04l + page)

**Files:** modify `scripts/04l_roi_curator.py` (`load_seeds`, `region_hulls`), `scripts/roi_curator_page.html` (`isSel`, `selRank`, `usedRois`); test in `tests/test_region_groups.py`.

- `load_seeds(plate_dir=None, groups=None)`: `groups` None reads `RG.active(CONFIG)`; member seeds get `region` = pooled name and `atlas_region` = original.
- `region_hulls` adds `members`: sorted atlas names under the hull (only when any seed had `atlas_region`).
- Page: a hull matches a name if `name === h.region || (h.members||[]).includes(name)`; used in `isSel`, `selRank`, `usedRois`.
- [ ] Test: with groups on, plate_041's hulls contain region "TN" and none of the four names; with off, unchanged.
- [ ] Implement, run test + `tests/run.sh` JS suite, commit.

### Task 3: Pooled results (06a)

**Files:** modify `scripts/06a_roi_dataset.py`.

- After boxes load and per nuclei row: `r["region"] = RG.pooled_name(r["region"], MAP)`, keeping the original in `atlas_region`; emitted rows carry `atlas_region`.
- [ ] Test via existing 06a fixture tests still passing with switch off; add a pooled-name unit test.
- [ ] Commit, push, draft PR.
