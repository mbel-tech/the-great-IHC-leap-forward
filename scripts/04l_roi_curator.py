"""Stage 4l - assign a plate, place landmarks, warp the atlas regions onto the section.

This is SHARCQ's workflow (Lauridsen et al. 2022, eNeuro), rebuilt for the salmon
atlas. SHARCQ cannot be used directly - MATLAB, and bound to the Allen or
Franklin-Paxinos 3D atlas - but its shape is the right one, and the important
thing about it is what it does **not** automate: its user "must scroll to the
correct AP coordinate and DV/ML tilt" by eye, then clicks numbered corresponding
points between the slice and the atlas. What it automates is the landmark
registration, the warping, and the per-region counting.

That matters here because automatic level assignment has now been measured to
fail twice on this data, for a reason in the data rather than in the algorithm:

  * `04c`, silhouette IoU: correlation between serial order and best-matching
    plate is -0.05, 0.00, 0.17, -0.04;
  * giRAff's method, registered-intensity cross-correlation: -0.18 to +0.09 in
    both polarities.

See REFERENCES.md. The published tool for this exact task picks the plate by
hand, so this does too.

Interaction
-----------

  **Scrub the plate slider** until the plate matches the section, then **click
  matching points** - once on the section, once on the plate, alternating. Three
  pairs are the minimum for an affine; more improves it.

  **Press `Rotate`, then drag left or right on the section to tilt it.** Rotation
  is a mode rather than a gesture, so dragging can never be mistaken for placing
  a landmark - while it is on, clicks on the section are inert. Hold shift for
  fine control. **The tilt saves itself the moment the mouse is released** and is
  kept with that section, so leaving it and coming back shows it exactly as it was
  left. `Restore original tilt` (or `r`) puts the section back the way
  `04a_reformat` produced it, which is exactly rot = 0. The rotation is a
  **viewing aid and nothing else** - every stored coordinate stays in the
  unrotated reformatted frame, so the transform, the residuals and all three
  exports are identical whether the section was turned or not. The angle is
  carried in `roi_plates.csv` as `view_rotation_deg` for provenance only.

  **`Exclude` rejects the section**, and is a different statement from `No ROI
  here`: no-ROI says the section is fine and has nothing to measure at this
  level, exclude says the section should not be used. Landmarks already placed
  are kept in the exports; the exclusion is a flag to filter on, not a deletion.

  **Work is saved as you go**, to the browser's local storage, on every single
  change - not on a timer. On top of that a rolling snapshot is written once a
  minute under a second key, and `saved HH:MM:SS` in the header reports it. The
  snapshot exists for the one failure the per-change save cannot cover: it
  overwrites the single record every time, so a state that goes wrong has no
  earlier version to go back to. `roiRestoreBackup()` in the console rolls back
  to it - console rather than a button, because it replaces the live state
  wholesale. None of this is a substitute for `Export`, which is what produces
  the actual files.

  **`f` marks a section favourite** - the subset worth carrying into actual
  quantification. It is orthogonal to the plate assignment, because a section can
  be worth quantifying before anyone has landmarked it, so it sets no other flag
  and is reported on its own. "favourites only" narrows the strip to that subset.

  **The plate and the section step independently.** The up/down arrows move
  through sections and leave the plate where it is; left/right moves the plate.
  Consecutive sections are at neighbouring levels, so the plate rarely needs to
  move more than a notch. Arrows move, letters act: `a` assign, `f` favourite,
  `x` exclude, `z` undo a point, `r` restore the original tilt. `x` was
  previously "next section", paired with `z`; the arrows do that now.
  Returning to a section that was already assigned or landmarked does show its
  own plate again, because that is a recorded decision rather than a position.

  From three pairs on, the atlas **region seeds are warped live onto the section**
  in their atlas colours. That is the actual deliverable: it shows immediately
  whether the registration is placing Dl, Dm, Vv and POA where they belong, which
  is the only check that matters.

  The residual per landmark is shown, so a mis-clicked pair is visible as a large
  error rather than quietly degrading the fit.

Scope, deliberately bounded
---------------------------

**Vd, Vv and POA are not separable here.** A telencephalic section is
recognisable as telencephalon, but how far rostral or caudal it sits is not
readable from the section itself, and those three ventral regions occupy
overlapping positions across that range (Vd/Vv on plate_011-015, POA on
plate_020-025). A seed landing on one of them is evidence of "one of these
three", not of that region specifically, so the overlay and the summary show the
group and `roi_regions.csv` carries `region_ambiguous` and `ambiguity_group`
(and `region_uncertain_in_atlas`, for the eight seeds the atlas itself marks "??")
beside the atlas's own label. The label itself is never overwritten - pooling
them stays the reader's decision.

**30 of the 64 plates carry region seeds** - 356 seeds over 11 regions:
telencephalon and POA on plate_009 to plate_025 (Dl 142, Dm 114, Vv 16, POA 16,
Vd 10, Vl 10, Vs 4, Vc 4), then the caudal set on plate_037 to plate_057
(Anterior tuberal nucleus 14, Rm 14, Posterior tuberculum 12). A section assigned
to any other plate has no regions to receive, so the tool marks those plates and
there is no reason to place landmarks on such a section.

Affine below six points, thin-plate spline above
------------------------------------------------

Three or more pairs determine an **affine** by least squares. From **six** pairs
the tool switches to a **thin-plate spline**, and the header says which is live.

The gate is the whole argument. A TPS interpolates its landmarks *exactly*, so
its residual is zero by construction and tells you nothing; with 3-4 points it
would fit them perfectly and invent deformation everywhere else from almost no
evidence. From six well-spread points the interpolation is constrained by enough
real correspondences to be worth having - and an affine genuinely cannot follow
the local distortion that sectioning and mounting put into a slice, which is why
BigWarp and VisuAlign both use a TPS for exactly this task.

So: read the residual while it is an affine, and read the **overlay** once it is a
spline. `04e_register_elastix.py` remains available for an automatic B-spline
refinement once a plate assignment is trusted.

**The plate is shown in its ORIGINAL form, not reformatted.** The seeds are
recorded as fractions of the original plate, so using the original avoids
carrying them through the reformat's rotate-crop-pad-resize chain - a transform
that `04e` notes is not invertible from the index alone.

Three outputs, because there are three separable decisions
----------------------------------------------------------

`roi_plates.csv`     one row per section the operator has *touched*, with its
                     plate and a `status` of `registered` (3+ landmarks),
                     `plate_only` (plate chosen, not landmarked), `no_roi`
                     (deliberately marked as having nothing to measure) or
                     `excluded`.
`roi_landmarks.csv`  every landmark pair, with its residual - blank where there
                     is no fit to measure one against.
`roi_regions.csv`    one row per ROI actually placed, in the section's
                     reformatted frame, with the radius it was placed at.
                     Nothing here is positioned by the transform. `roi_kind`
                     separates the real ROIs from the background discs, which
                     carry identical columns because everything downstream
                     measures them identically.

**A plate assignment is a judgement in its own right.** An earlier version wrote
nothing for a section with fewer than three landmarks, which discarded exactly
the case where the operator had looked at a section and decided it was not worth
landmarking. `assigned` is set only by a real slider move or an explicit button -
never by merely selecting a section - so an untouched section still says
nothing.

Both channels live in ONE page. pERK and PCNA are separate physical sections cut
at different times and are curated independently - the channel selector next to
the sample selector switches between them, and every decision, count and export
row carries the channel it was made on. What they share is the tool and the atlas
plates, never a judgement: nothing about a pERK section reaches its PCNA partner.

The subset flags below are pERK subsets and say nothing about a PCNA section
(`--analysis-set` is defined by clipped-pixel censoring measured on the pERK
scans; `--worklist` is keyed on pERK uids). They therefore narrow the pERK side
only, and PCNA is offered on its own full set in the same page.

Run:  python 04l_roi_curator.py
      python 04l_roi_curator.py --rgb --worklist
      python 04l_roi_curator.py --animal AN33
"""

import argparse
import csv
import json
import math
import os

CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.json")
with open(CONFIG_PATH, encoding="utf-8") as _fh:
    CONFIG = json.load(_fh)

OUT_ROOT = CONFIG["out_root"]
REFORMAT_DIR = os.path.join(OUT_ROOT, "reformatted")
ANALYSIS_CSV = os.path.join(REFORMAT_DIR, "perk_analysis_set.csv")
PERK_MAP_CSV = os.path.join(REFORMAT_DIR, "perk_overrides.csv")
WORKLIST_CSV = os.path.join(REFORMAT_DIR, "roi_worklist.csv")

# Regions that cannot be told apart without knowing the rostrocaudal level.
# A telencephalic section is recognisable as telencephalon, but how far front or
# back it sits is not readable from the section itself - and these three ventral
# regions occupy overlapping positions across that range (Vd/Vv on plate_011 to
# plate_015, POA on plate_020 to plate_025). A seed landing on one of them is
# therefore evidence of "one of these three", not of that specific region.
#
# The atlas's own label is kept unchanged; the group is carried alongside it, so
# nothing is lost and pooling stays the reader's decision rather than being baked
# in here.
AMBIGUOUS_GROUPS = [("Vd", "Vv", "POA")]
REGION_GROUP = {r: "/".join(g) for g in AMBIGUOUS_GROUPS for r in g}
# The canonical reformatted frame every stored coordinate is expressed in. 04o may
# render the picture larger; the curator divides that back out on export.
SEC_GRID = 256


def marker_paths(marker):
    """Index and image directory for a marker, mirroring `04a_reformat`."""
    if marker == "AF568":
        return (os.path.join(REFORMAT_DIR, "reformat_index_AF568.csv"), "sections_AF568")
    return (os.path.join(REFORMAT_DIR, "reformat_index.csv"), "sections")


def analysis_uids(marker):
    """The pERK sections that survived clipped-pixel censoring - the 454.

    pERK only, and deliberately. The analysis set is defined by clipped-pixel
    censoring measured on the pERK scans, so it says nothing about a PCNA
    section; deriving a PCNA subset by following the pairing would make one
    channel's curation depend on the other's, and they are separate physical
    sections cut at different times. PCNA is curated on its own full set.
    """
    if marker != "AF568":
        raise SystemExit(
            "--analysis-set is a pERK subset (clipped-pixel censoring is measured on "
            "the pERK scans) and does not define a PCNA one.\n"
            "Run PCNA without it: python 04l_roi_curator.py --marker AF488")
    with open(ANALYSIS_CSV, newline="", encoding="utf-8") as fh:
        perk = {r["scene_uid"] for r in csv.DictReader(fh) if r["in_analysis_set"] == "1"}
    return perk, len(perk), 0
# Which plate set to use, from config. The two sets reuse the same plate_NNN
# names for different images, so this must not be hard-coded in two places.
PLATE_SET = CONFIG.get("atlas_plate_set", {}).get("dir", "plates")
PLATE_DIR = os.path.join(OUT_ROOT, "atlas", PLATE_SET)
CURATOR_HTML = os.path.join(REFORMAT_DIR, "roi_curator.html")

PAGE = """<!doctype html>
<meta charset="utf-8"><title>ROI curator</title>
<style>
:root{--bg:#14161a;--fg:#e8e8ea;--dim:#9aa0a8;--line:#2a2f37;--accent:#4da3ff;
      --ok:#3fb950;--warn:#d29922;--done:#7c5cff}
*{box-sizing:border-box}
/* The whole tool is one screen. body is a flex column, the panes take what is
   left, and only the side card and the strip scroll - inside themselves. */
html,body{height:100%}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 system-ui,sans-serif;
     display:flex;flex-direction:column;overflow:hidden}
header{flex:0 0 auto;background:var(--bg);border-bottom:1px solid var(--line);
       padding:7px 14px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
h1{font-size:15px;margin:0;font-weight:600}.grow{flex:1}
.row{color:var(--dim)}.row b{color:var(--fg)}
button,select{background:#1c2027;color:var(--fg);border:1px solid var(--line);border-radius:7px;
       padding:6px 10px;cursor:pointer;font:inherit}
button:hover{border-color:var(--accent)}
button.primary{background:var(--accent);border-color:var(--accent);color:#04121f;font-weight:600}
#panes{flex:1 1 auto;min-height:0;display:grid;grid-template-columns:1fr 1fr 250px;
       grid-template-rows:minmax(0,1fr);gap:10px;padding:10px}
.pane{position:relative;background:#0e1014;border:1px solid var(--line);border-radius:9px;
      overflow:hidden;min-width:0;min-height:0}

/* Step buttons on each pane. Absolute over the canvas so they cost no layout,
   dim until pointed at so they do not compete with the tissue, and skipped by
   the tab order because the keyboard already has the same moves on the arrows.
   z-index above the h2 so the left one is not swallowed by the title. */
.nav{position:absolute;top:50%;transform:translateY(-50%);z-index:4;
     width:34px;height:54px;border-radius:8px;border:1px solid var(--line);
     background:rgba(14,16,20,.55);color:var(--dim);font:600 20px system-ui;
     cursor:pointer;opacity:.45;transition:opacity .12s,border-color .12s,color .12s;
     display:flex;align-items:center;justify-content:center;padding:0}
.pane:hover .nav{opacity:.9}
.nav:hover{border-color:var(--accent);color:var(--accent);opacity:1}
.nav:disabled{opacity:.12;cursor:default;border-color:var(--line);color:var(--dim)}
.nav.l{left:6px} .nav.r{right:6px}
.pane h2{position:absolute;top:6px;left:8px;margin:0;font-size:11px;color:var(--dim);
         z-index:3;pointer-events:none;text-shadow:0 0 6px #000}
canvas{display:block;width:100%;height:100%;object-fit:contain;cursor:crosshair;
       user-select:none;-webkit-user-drag:none}
#cSec.rotmode{cursor:ew-resize}
#cSec.bgmode{cursor:crosshair;outline:3px solid #f778ba;outline-offset:-3px}
.btn-bg{border-color:#8b3d6b;color:#f778ba}
.btn-bg:hover{border-color:#f778ba;color:#f778ba}
.bg-on{border-color:#f778ba !important;background:#33132a;color:#ffb3d9 !important}
#cSec.rotating{cursor:ew-resize}
button[disabled]{opacity:.4;cursor:default}
button[disabled]:hover{border-color:var(--line)}
#side{display:flex;flex-direction:column;gap:9px;min-height:0;overflow-y:auto}
.card{border:1px solid var(--line);border-radius:9px;padding:9px;background:#0e1014}
.card h3{font-size:11px;margin:0 0 5px;color:var(--dim);font-weight:600;letter-spacing:.04em}
.kv{font-size:12px;color:var(--dim)}.kv b{color:var(--fg)}
input[type=range]{width:100%}
.unlab{color:var(--warn);font-size:11px}
.lab{color:var(--ok);font-size:11px}
#lmlist{font:11px ui-monospace,monospace;color:var(--dim);max-height:130px;overflow-y:auto}
#lmlist div{display:flex;justify-content:space-between}
#lmlist .bad{color:#ff6b5e}
#strip{flex:0 0 auto;display:flex;gap:4px;overflow-x:auto;overflow-y:hidden;
       padding:7px 14px;border-top:1px solid var(--line);background:#101318}
.cell{flex:0 0 auto;width:74px;border:2px solid var(--line);border-radius:6px;padding:2px;
      background:#0e1014;cursor:pointer;user-select:none}
.cell:hover{border-color:var(--accent)}
/* Three times the resting border. The strip is scanned at a glance while the
   eye is really on the section, and a 2px accent edge is not enough to find
   your place in sixty near-identical thumbnails - especially once done,
   plate-only and excluded are all colouring their borders too. box-sizing is
   border-box globally, so the cell keeps its 74px and the strip does not
   reflow as the selection moves. */
.cell.active{border-color:var(--accent);border-width:6px;
             box-shadow:0 0 0 2px rgba(77,163,255,.35)}
.cell.done{border-color:var(--done);background:#141026}
.cell.plateonly{border-color:var(--accent);background:#0d1520}
.cell.noroi{border-color:#3a3f47;opacity:.55}
.cell.fav{box-shadow:inset 0 0 0 2px #e3b341}
.fav-on{border-color:#e3b341 !important;color:#e3b341}
.mode-on{border-color:var(--accent) !important;color:var(--accent)}
/* Resting colour by function, so the toolbar reads at a glance without text:
   plate assignment, the rotation-tool group, the two per-section decisions
   (each already escalates to a brighter/filled state on toggle - fav-on and
   the inline no-roi green above - so this is deliberately the dimmer resting
   shade of the same hue, not a competing colour), and point editing. Export
   stays .primary: solid fill is its own category, the single confirming action. */
.btn-plate{border-color:#3d6d99;color:#7fb8f0}
.btn-plate:hover{border-color:var(--accent);color:var(--accent)}
.btn-rot{border-color:#6e4d99;color:#bc8cff}
.btn-rot:hover{border-color:#bc8cff;color:#bc8cff}
.btn-fav{border-color:#8a7326;color:#e3b341}
.btn-fav:hover{border-color:#e3b341;color:#e3b341}
.btn-excl{border-color:#8a5a2e;color:#f0883e}
.btn-excl:hover{border-color:#f0883e;color:#f0883e}
.btn-kill{border-color:#8a2f36;color:#f85149}
.btn-kill:hover{border-color:#f85149;color:#f85149}
.kill-on{border-color:#f85149 !important;background:#3d1417;color:#ff9d96 !important}
/* Anchored to the window rather than the pane: it is a decision about the pair,
   not about the picture underneath it, and it must stay put when the section
   pane resizes between a 3-column and a 4-column layout. */
.cell.excl{border-color:#f85149;opacity:.5}
.cell.excl img{filter:grayscale(1)}
/* The seeds are drawn in the atlas's own colours on both panes, so the key has
   to use those same colours - reading it off the seed rather than a table here
   is what keeps the two from ever disagreeing. */
#regKey{margin-top:7px;display:flex;flex-direction:column;gap:3px}
#regKey div{display:flex;align-items:center;gap:6px;font-size:11px;color:var(--dim)}
#regKey i{width:11px;height:11px;border-radius:50%;border:1px solid #000;
          flex:0 0 auto;display:inline-block}
#regKey b{color:var(--fg);font-weight:600}
.btn-guide{border-color:#2ea043;color:#3fb950}
.btn-guide:hover{border-color:#3fb950;color:#3fb950}
.guide-on{border-color:#3fb950 !important;background:#0f2e18;color:#7ee787 !important}
.btn-edit{border-color:#2c7a82;color:#39c5cf}
.btn-edit:hover{border-color:#39c5cf;color:#39c5cf}
label.chk{color:var(--dim);font-size:12px;display:flex;align-items:center;gap:4px;cursor:pointer}
/* The header wraps, and with a dozen counters between them the buttons used to
   break across lines in whatever order the width happened to allow. Filters and
   actions are each one flex box now, so they wrap as a UNIT: what narrows the
   view sits by the sample selector, what acts on a section sits by Export. */
.filters{display:flex;gap:8px;align-items:center;flex-wrap:wrap;
         padding:3px 8px;border:1px solid var(--line);border-radius:8px;background:#12151a}
.actions{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-left:auto}
.cell img{width:100%;aspect-ratio:1;object-fit:contain;display:block;border-radius:3px}
.cap{font-size:9px;color:var(--dim);text-align:center;line-height:1.15;margin-top:1px}
footer{flex:0 0 auto;background:var(--bg);border-top:1px solid var(--line);
       padding:6px 14px;font-size:12px;color:var(--dim)}
kbd{display:inline-block;padding:1px 5px;border:1px solid var(--line);border-radius:4px;
    background:#1c2027;font:600 11px ui-monospace,monospace}
</style>
<header>
  <h1>ROI curator</h1>
  <span class="row" id="scope" style="color:#7c5cff"></span>
  <span class="filters">
    <select id="animal" onchange="render(); this.blur()"></select>
    <select id="marker" onchange="onMarker(); this.blur()"></select>
    <label class="chk"><input type="checkbox" id="favOnly" onchange="render(); this.blur()">favourites only</label>
    <label class="chk"><input type="checkbox" id="hideExcl" onchange="render(); this.blur()">hide excluded</label>
    <span class="row" style="margin-left:6px">ROI <b id="roiSizeVal"></b> px</span>
    <input type="range" id="roiSize" min="2" max="60" step="1"
           title="Default radius for a new ROI. Dragging as you place one still overrides it."
           oninput="onRoiSize(this.value)" onchange="this.blur()"
           style="width:90px;vertical-align:middle">
  </span>
  <span class="row"><b id="nsec"></b> shown</span>
  <span class="row" style="color:#7c5cff"><b id="ndone"></b> registered</span>
  <span class="row" style="color:#4da3ff"><b id="nassign"></b> plate only</span>
  <span class="row" style="color:#9aa0a8"><b id="nnoroi"></b> no ROI</span>
  <span class="row" style="color:#e3b341"><b id="nfav"></b> favourite</span>
  <span class="row" style="color:#f85149"><b id="nexcl"></b> excluded</span>
  <span class="row" id="savedAt" style="color:#3fb950"></span>
  <span class="row" id="seedOffer" style="display:none"></span>
  <span class="row"><b id="npair"></b> pairs on this section</span>
  <span class="row" id="fit"></span>
  <span class="actions">
  <button class="btn-plate" onclick="markAssigned()">Assign plate</button>
  <button id="rotBtn" class="btn-rot" onclick="toggleRotMode()">Rotate</button>
  <button id="rotReset" class="btn-rot" onclick="restoreTilt()">Restore original tilt</button>
  <button id="favBtn" class="btn-fav" onclick="toggleFav()">Favourite</button>
  <button id="noroiBtn" class="btn-excl" onclick="toggleNoRoi()">No ROI here</button>
  <button id="exclBtn" class="btn-kill" onclick="toggleExcl()">Exclude</button>
  <button id="dapiBtn" class="btn-plate" onclick="toggleDapi()">DAPI</button>
  <button id="bgBtn" class="btn-bg" onclick="toggleBgMode()">Background</button>
  <button id="guideBtn" class="btn-guide" onclick="toggleGuided()">Guided</button>
  <button id="skipBtn" class="btn-guide" onclick="skipSeed()">Skip seed</button>
  <button class="btn-edit" onclick="undoPt()">Undo point</button>
  <button class="btn-edit" onclick="clearPts()">Clear points</button>
  <button class="primary" onclick="exportCsv()">Export</button>
  </span>
</header>
<div id="panes">
  <div class="pane"><h2 id="secTitle">SECTION - click to place a point</h2>
    <canvas id="cSec" tabindex="0" onmousedown="secDown(event)"></canvas>
    <button class="nav l" id="secPrev" tabindex="-1" title="Previous section (up arrow)"
            onclick="stepSection(-1)">&lsaquo;</button>
    <button class="nav r" id="secNext" tabindex="-1" title="Next section (down arrow)"
            onclick="stepSection(1)">&rsaquo;</button></div>
  <div class="pane"><h2 id="plTitle">ATLAS PLATE - click the matching point</h2>
    <canvas id="cPl" tabindex="0" onclick="clickPl(event)"></canvas>
    <button class="nav l" id="plPrev" tabindex="-1" title="Previous plate (left arrow)"
            onclick="stepPlate(-1)">&lsaquo;</button>
    <button class="nav r" id="plNext" tabindex="-1" title="Next plate (right arrow)"
            onclick="stepPlate(1)">&rsaquo;</button></div>
  <div id="side">
    <div class="card"><h3>SECTION</h3><div class="kv" id="secInfo">-</div>
      <div class="kv" id="rotInfo"></div></div>
    <div class="card"><h3>PLATE</h3>
      <input type="range" id="slider" min="0" max="0" value="0" oninput="onSlideUser(this.value)" onchange="this.blur()">
      <div class="kv"><b id="plName">-</b></div>
      <div id="plLab"></div>
    </div>
    <div class="card"><h3>LANDMARKS</h3>
      <div class="kv" id="lmHint">click section, then plate</div>
      <div id="lmlist"></div>
    </div>
    <div class="card"><h3>ROIs PLACED</h3>
      <div class="kv" id="regInfo">needs 3 pairs</div>
      <div id="regKey"></div></div>
  </div>
</div>
<div id="strip"></div>
<footer>
  <kbd>click</kbd> section then plate to add a pair &middot;
  <kbd>&larr;</kbd><kbd>&rarr;</kbd> plate &middot; <kbd>z</kbd> undo point &middot;
  <kbd>&uarr;</kbd>/<kbd>&darr;</kbd> previous / next section (the plate stays put,
  or use the arrows on the panes) &middot;
  <kbd>a</kbd> assign plate &middot;
  <kbd>Rotate</kbd> then drag the section left/right (<kbd>shift</kbd> fine) - kept on release,
  <kbd>r</kbd> restores the original &middot;
  <kbd>f</kbd> favourite &middot; <kbd>x</kbd> exclude this section &middot;
  <kbd>g</kbd> guided (walk the plate's numbered seeds, one click each) &middot;
  <kbd>s</kbd> skip a seed that is not on this section &middot;
  <kbd>b</kbd> background: mark tissue with NO signal, 2-3 per section - it is
  measured by the same detector, so it reports the false-positive rate here
  (it takes no seed number and does not move the guided cursor) &middot;
  <kbd>[</kbd><kbd>]</kbd> ROI size (or drag as you place one) &middot;
  3 pairs for an affine, 6 for a spline &middot;
  <span style="color:#7c5cff">purple</span> = registered &middot;
  <span style="color:#4da3ff">blue</span> = plate assigned only &middot;
  <span style="color:#e3b341">gold edge</span> = favourite &middot;
  <span style="color:#f778ba">pink</span> = background disc &middot;
  faded = marked no-ROI &middot; autosaves &middot;
  filters (sample, channel, favourites, excluded) are top left, actions top right
</footer>
<script>
const DATA = __DATA__;      // [{uid, animal, order, img}]
const PLATES = __PLATES__;  // [{id, img, w, h, labelled, seeds:[{region,xf,yf,hex}]}]
// Which plate set these ids belong to. plate_012 exists in every set and is a
// DIFFERENT image in each, so every export carries this and a landmark file can
// never be silently matched against the wrong plates.
const PLATE_SET = __PLATESET__;
// Which channel these sections are, and which subset of it. The two markers are
// separate physical sections curated independently, so the channel is recorded
// in every export rather than inferred later from the file name.
// Both channels are in one page. They are separate physical sections curated
// independently, so nothing is shared between them except the tool itself: each
// DATA row carries its own marker, its own subset and whether a composite exists
// for it, and every export writes the row's own marker rather than a page-wide
// one. Scene uids never collide (`_s01a_` is pERK, `_s01b_` is PCNA), which is
// what lets a single store hold both without keying on the channel.
const MARKERS = __MARKERS__;          // [{id, label, n, sub}]
const DEFAULT_MARKER = __MARKER__;
// The canonical reformatted grid (04a GRID). Display may be a multiple of it.
const SEC_GRID = __SECGRID__;
const KEY = "ls_roi_curator_v1";
// Curation as it stood when this page was generated. localStorage is partitioned
// per origin AND per browser profile, so a page opened from disk in one browser
// cannot see what the app - or the same file in another browser - recorded. That
// is not a bug to route around; it means a page handed to someone has to carry
// the state with it or arrive empty.
//
// Whatever this browser already holds wins. The seed only fills an empty store,
// so opening a stale copy of the page can never overwrite work in progress.
const SEED_STATE = __SEED__;
let S = (function(){
  try {
    const raw = localStorage.getItem(KEY);
    if (raw) { const v = JSON.parse(raw); if (v && Object.keys(v).length) return v; }
  } catch (e) {}
  return SEED_STATE && Object.keys(SEED_STATE).length ? SEED_STATE : {};
})();
let active = null, pending = null;   // pending section point awaiting its plate partner
const el = id => document.getElementById(id);
const save = () => localStorage.setItem(KEY, JSON.stringify(S));
// AUTOSAVE.
//
// save() already runs on every change - all twelve mutation sites call it - so
// this is not what keeps the work; localStorage is written the moment a decision
// is made. What the timer adds is a **recovery point**: a rolling snapshot under
// a second key, so a state that gets corrupted or overwritten can be rolled back
// instead of being the only copy. That is the failure the per-change save cannot
// protect against, because it overwrites the one record every time.
//
// It also gives a visible "saved HH:MM:SS", so the tool says so rather than
// leaving it to be assumed.
const BACKUP_KEY = KEY + "_backup";
const AUTOSAVE_MS = 60000;
function autosave(){
  save();
  try {
    localStorage.setItem(BACKUP_KEY, JSON.stringify(
      {at: new Date().toISOString(), marker: el("marker").value, S}));
  } catch(e) {
    // Quota is the only realistic failure and it must not take the session with
    // it: the live save above has already happened, which is the copy that matters.
    console.warn("autosave backup skipped:", e && e.message);
  }
  const t = new Date().toTimeString().slice(0,8);
  const el2 = el("savedAt"); if(el2) el2.textContent = "saved " + t;
}
setInterval(autosave, AUTOSAVE_MS);
// Restoring is deliberately not a button: it overwrites the live state wholesale
// and should not sit one stray click away from a day's curation. Run
// `roiRestoreBackup()` in the console.
function roiRestoreBackup(){
  const raw = localStorage.getItem(BACKUP_KEY);
  if(!raw){ console.warn("no backup yet - one is written every minute"); return; }
  const b = JSON.parse(raw);
  const n = Object.keys(b.S || {}).length;
  if(!confirm(`Restore the snapshot from ${b.at} (${n} sections)?

`
            + `This REPLACES everything currently in the tool.`)) return;
  S = b.S; save(); render(); status();
  console.log("restored", n, "sections from", b.at);
}
// Leaving the page is exactly when an unsaved change would be lost, and hiding
// the tab is the usual prelude to it.
addEventListener("beforeunload", save);
document.addEventListener("visibilitychange", ()=>{ if(document.hidden) autosave(); });

const animals = [...new Set(DATA.map(d=>d.animal))].sort((a,b)=>+a.slice(2)-+b.slice(2));
el("animal").innerHTML = animals.map(a=>`<option>${a}</option>`).join("");
el("slider").max = PLATES.length-1;
el("marker").innerHTML =
  MARKERS.map(m=>`<option value="${m.id}">${m.label} - ${m.n}</option>`).join("")
  + (MARKERS.length>1 ? `<option value="both">both channels - ${DATA.length}</option>` : "");
el("marker").value = DEFAULT_MARKER;
const D_BY = Object.fromEntries(DATA.map(d=>[d.uid,d]));
// Which channel is on screen. `both` is a real option - useful for reading
// progress across the pair - but the two are still independent sections; nothing
// about one section's decision reaches the other.
function scopeLabel(){
  const v=el("marker").value, m=MARKERS.find(x=>x.id===v);
  el("scope").innerHTML = m
    ? `<b>${m.label}</b>` + (m.sub==="all" ? "" : ` &middot; <b>${m.sub.replace(/_/g," ")}</b>`)
    : `<b>both channels</b>`;
}
function onMarker(){ pending=null; scopeLabel(); render(); }
const inScope = () => DATA.filter(d=>d.animal===el("animal").value
  && (el("marker").value==="both" || d.m===el("marker").value));
// The filters narrow the strip, so `rows` - which also drives the arrow keys and
// the counts - honours them. Hiding the excluded is a VIEW, not a deletion: the
// sections keep their flag, still appear in the excluded count, and are still
// written to roi_plates.csv with excluded=1.
const rows = () => inScope()
  .filter(d => !el("favOnly").checked || S[d.uid]?.fav)
  .filter(d => !el("hideExcl").checked || !isExcl(d.uid))
  .sort((a,b)=>a.order-b.order);
// `assigned` is set only by a real slider move or an explicit button, never by
// merely selecting a section - otherwise clicking through the strip would record
// a plate_001 assignment for everything it touched.
const st = uid => S[uid] || (S[uid] = {plate: 0, pairs: [], assigned: false,
                                       noroi: false, fav: false, rot: 0,
                                       excl: false});

const secImg = new Image();
secImg.onload = ()=>{ markerCache=null; drawSec(); };   // cache belongs to one section

// All 101 plates preloaded - 7.4 MB total, median 71 KB. Setting plImg.src on
// every slider step made each step wait on a disk read and a JPEG decode, which
// is what made scrubbing feel heavy. Held as decoded Image objects instead, so
// changing plate is just a canvas draw.
const PLIMG = PLATES.map(p => { const im = new Image(); im.src = p.img; return im; });
const plateImg = () => PLIMG[st(active).plate];

// ---- affine from >=3 correspondences, least squares ------------------------
// A thin-plate spline would fit the clicked points exactly and invent
// deformation between them that nothing measured. With 3-6 landmarks an affine
// is the honest transform, and it is the class SHARCQ uses from the same input.
function solve3(A, b){
  const M = A.map((r,i)=>[...r, b[i]]);
  for(let c=0;c<3;c++){
    let p=c; for(let r=c+1;r<3;r++) if(Math.abs(M[r][c])>Math.abs(M[p][c])) p=r;
    if(Math.abs(M[p][c])<1e-12) return null;
    [M[c],M[p]]=[M[p],M[c]];
    for(let r=0;r<3;r++){ if(r===c) continue;
      const f=M[r][c]/M[c][c]; for(let k=c;k<4;k++) M[r][k]-=f*M[c][k]; }
  }
  const out = [M[0][3]/M[0][0], M[1][3]/M[1][1], M[2][3]/M[2][2]];
  // A pivot can clear the test above and still leave a non-finite result on a
  // badly conditioned system. Returning null says "no fit", which every caller
  // already handles; returning an array of NaNs says "a fit", and is truthy, so
  // it would be treated as one - and reach mean_residual_px as the string NaN.
  //
  // The pivot floor above is deliberately left as it was. Making it relative to
  // the matrix looked like the tidier fix, but measured across the 23 seeded
  // plates it rejected the first-three-seed fit at 0.83 and 1.02 degrees off
  // collinear while accepting one at 1.07 - a threshold that does not track the
  // degeneracy it is supposed to catch. This guard only removes results that
  // are already not numbers.
  return out.every(Number.isFinite) ? out : null;
}
function affine(pairs){          // plate (px,py) -> section (sx,sy)
  if(pairs.length < 3) return null;
  const N=[[0,0,0],[0,0,0],[0,0,0]], bx=[0,0,0], by=[0,0,0];
  for(const [sx,sy,px,py] of pairs){
    const v=[px,py,1];
    for(let i=0;i<3;i++){ for(let j=0;j<3;j++) N[i][j]+=v[i]*v[j];
      bx[i]+=v[i]*sx; by[i]+=v[i]*sy; }
  }
  const a=solve3(N.map(r=>[...r]),bx), d=solve3(N.map(r=>[...r]),by);
  return (a&&d) ? {kind:"affine", a, d} : null;
}

// ---- thin-plate spline, used from TPS_MIN pairs upward ----------------------
// An affine cannot follow the local distortion that sectioning and mounting put
// into a slice; a TPS can, and it is what BigWarp and VisuAlign use for exactly
// this job. The reason it is gated rather than always on: a TPS interpolates the
// landmarks EXACTLY, so with 3-4 points it fits them perfectly and invents
// deformation everywhere else from almost no evidence. From six well-spread
// points the interpolation is constrained by enough real correspondences to be
// worth having.
const TPS_MIN = 6;
function solveN(A, b){                       // Gaussian elimination with pivoting
  const n=A.length, M=A.map((r,i)=>[...r,b[i]]);
  for(let c=0;c<n;c++){
    let p=c; for(let r=c+1;r<n;r++) if(Math.abs(M[r][c])>Math.abs(M[p][c])) p=r;
    if(Math.abs(M[p][c])<1e-10) return null;
    [M[c],M[p]]=[M[p],M[c]];
    for(let r=0;r<n;r++){ if(r===c) continue;
      const f=M[r][c]/M[c][c]; for(let k=c;k<=n;k++) M[r][k]-=f*M[c][k]; }
  }
  return M.map((r,i)=>r[n]/r[i]);
}
const U = r2 => r2 < 1e-12 ? 0 : r2 * Math.log(r2);   // r^2 log r^2, the 2-D TPS kernel
function tps(pairs){
  const n=pairs.length; if(n < TPS_MIN) return null;
  const P=pairs.map(p=>[p[2],p[3]]), S=pairs.map(p=>[p[0],p[1]]);
  const m=n+3, A=Array.from({length:m},()=>new Array(m).fill(0));
  for(let i=0;i<n;i++){
    for(let j=0;j<n;j++){
      const dx=P[i][0]-P[j][0], dy=P[i][1]-P[j][1];
      A[i][j]=U(dx*dx+dy*dy);
    }
    A[i][n]=1; A[i][n+1]=P[i][0]; A[i][n+2]=P[i][1];
    A[n][i]=1; A[n+1][i]=P[i][0]; A[n+2][i]=P[i][1];
  }
  const bx=new Array(m).fill(0), by=new Array(m).fill(0);
  for(let i=0;i<n;i++){ bx[i]=S[i][0]; by[i]=S[i][1]; }
  const wx=solveN(A.map(r=>[...r]),bx), wy=solveN(A.map(r=>[...r]),by);
  return (wx&&wy) ? {kind:"tps", P, wx, wy, n} : null;
}
function tpsApply(T,px,py){
  let X=T.wx[T.n]+T.wx[T.n+1]*px+T.wx[T.n+2]*py;
  let Y=T.wy[T.n]+T.wy[T.n+1]*px+T.wy[T.n+2]*py;
  for(let i=0;i<T.n;i++){
    const dx=px-T.P[i][0], dy=py-T.P[i][1], u=U(dx*dx+dy*dy);
    X+=T.wx[i]*u; Y+=T.wy[i]*u;
  }
  return [X,Y];
}

// The transform actually used: TPS once there are enough points, affine below.
function transform(pairs){
  // A background disc is a position on the SECTION with no counterpart on the
  // plate, so it must never enter the fit - its (0,0) plate coordinate would
  // drag the whole spline to the corner. Filtered here rather than at each call
  // site, so a new caller cannot forget: there is no way to ask for a transform
  // that includes them.
  const p = pairs.filter(q => q[6] !== "bg");
  return tps(p) || affine(p);
}
function apply(T,px,py){
  return T.kind==="tps" ? tpsApply(T,px,py)
                        : [T.a[0]*px+T.a[1]*py+T.a[2], T.d[0]*px+T.d[1]*py+T.d[2]];
}

// ---- drawing ---------------------------------------------------------------
function fit(c, img){ c.width=img.naturalWidth||600; c.height=img.naturalHeight||600; }
// ---- rotation, as a VIEWING aid only ---------------------------------------
// Every stored coordinate - landmarks, pending points, warped seeds - stays in
// the UNROTATED reformatted frame. Only the drawing and the click mapping know
// the angle. That is the whole point: the transform, the residuals and all
// three exports are byte-identical whether the operator rotated or not, so
// turning the section to see it better can never move a landmark.
//
// The canvas is the DIAGONAL of the image, not the image, so a rotated section
// never has its corners clipped.
function secGeom(){
  const w=secImg.naturalWidth||256, h=secImg.naturalHeight||256;
  const a=effRot()*Math.PI/180;
  return {w, h, D:Math.ceil(Math.hypot(w,h)), a, cos:Math.cos(a), sin:Math.sin(a)};
}
const img2can = (x,y,g) => { const dx=x-g.w/2, dy=y-g.h/2;
  return [g.D/2 + dx*g.cos - dy*g.sin, g.D/2 + dx*g.sin + dy*g.cos]; };
const can2img = (X,Y,g) => { const dx=X-g.D/2, dy=Y-g.D/2;
  return [g.w/2 + dx*g.cos + dy*g.sin, g.h/2 - dx*g.sin + dy*g.cos]; };

// DAPI is the blue channel of the composite, so it is already underneath the
// marker in the one image - showing it is the default and hiding it means
// removing blue, not drawing a second layer.
//
// Done by compositing, NOT by reading pixels. An earlier version split the
// channels with getImageData, which throws a SecurityError the moment the page
// is opened from disk: a file:// image taints the canvas, and the throw killed
// the whole onload handler, so the section never drew at all. Nothing here reads
// the bitmap back.
let dapiOn = true;
const hasRgb = uid => !!D_BY[uid]?.rgb;
function toggleDapi(){
  if(!hasRgb(active)) return;
  dapiOn = !dapiOn;
  dapiBtnState();
  drawSec();
}
// Whether a section HAS a DAPI channel to hide is a fact about that section -
// only sections 04o has built a composite for do - so the button reports the
// section on screen rather than a decision made once for the whole page.
function dapiBtnState(){
  const rgb = hasRgb(active), on = rgb && dapiOn;
  el("dapiBtn").disabled = !rgb;
  el("dapiBtn").classList.toggle("mode-on", on);
  el("dapiBtn").textContent = on ? "DAPI ✓" : "DAPI";
  el("dapiBtn").title = rgb ? ""
    : "no colour composite for this section - run 04o_section_rgb.py --all";
}

// The blue-stripped copy, built on a canvas exactly the size of the image.
//
// The multiply CANNOT be done on the visible canvas. That one is a square of
// side hypot(w,h) so the section can rotate inside it without clipping, which
// leaves transparent margins around the image - and canvas "multiply" over a
// transparent backdrop has nothing to multiply against, so it paints the source
// straight on. The margins came out solid yellow. Here every pixel is covered by
// the opaque image, so the blend does what it says, and the rotated edge keeps
// its antialiasing instead of picking up a yellow fringe.
//
// Rebuilt only when the section changes, not on every redraw.
let markerCache = null;
function markerOnly(){
  if(markerCache) return markerCache;
  const w=secImg.naturalWidth, h=secImg.naturalHeight;
  if(!w) return secImg;
  const c=document.createElement("canvas"); c.width=w; c.height=h;
  const x=c.getContext("2d");
  x.drawImage(secImg,0,0);
  x.globalCompositeOperation="multiply";
  x.fillStyle="#ffff00";          // keep red and green, zero blue
  x.fillRect(0,0,w,h);
  markerCache=c;
  return c;
}

function drawSec(){
  const c=el("cSec"), x=c.getContext("2d"); if(!secImg.naturalWidth) return;
  const g=secGeom();
  c.width=g.D; c.height=g.D;
  x.clearRect(0,0,g.D,g.D);
  x.save(); x.translate(g.D/2,g.D/2); x.rotate(g.a);
  // Hiding DAPI means drawing the blue-stripped copy instead - see markerOnly().
  x.drawImage((hasRgb(active) && !dapiOn) ? markerOnly() : secImg, -g.w/2, -g.h/2);
  x.restore();
  const s=st(active), T=transform(s.pairs), u=uiScale(c);
  const ns=numScale(PLATES[s.plate], c, u), NP=NUM_PX*ns;
  // ROIs are the ones that were placed. Nothing is positioned by the transform.
  //
  // This used to warp every seed on the plate through the fit and draw them all,
  // so ten placed ROIs produced thirty on screen and twenty-seven in the export.
  // The seventeen nobody touched were extrapolation - a thin-plate spline is
  // exact at its own landmarks and speculative everywhere else, most of all past
  // the edge of them, which is precisely where the untouched seeds were. They
  // looked like measurements.
  //
  // The label is still the seed's number and region, because a placed ROI knows
  // which seed it answers.
  {
    const P = PLATES[s.plate];
    for(const pr of s.pairs){
      const sd = pr[4] ? P.seeds[pr[4] - 1] : null;
      if(!sd) continue;                       // a free pair names no region
      const [X,Y] = img2can(pr[0], pr[1], g);
      // The name only. mark() puts the number in its badge, and printing it
      // here too meant twenty numbers on ten overlapping ROIs.
      const nm = (sd.amb || sd.region) + (sd.unk ? "?" : "");
      const rad = pairR(pr);
      x.save();
      x.textBaseline = "middle";
      x.font = "bold " + (NP*0.6*u) + "px system-ui";
      const wr = x.measureText(nm).width;
      // Clear of the ROI's own circle, and flipped rather than run off the edge.
      const off = rad + 6*u;
      const flip = (X + off + wr) > g.D;
      const lx = flip ? X - off - wr : X + off;
      x.lineWidth = 3.5*u; x.strokeStyle = "#000"; x.lineJoin = "round";
      x.strokeText(nm, lx, Y);
      x.fillStyle = sd.amb ? "#e3b341" : "#fff";
      x.fillText(nm, lx, Y);
      x.restore();
    }
  }
  // Two independent numberings. The index into s.pairs used to serve as the
  // free-mode label, but background discs are interleaved with landmarks, so an
  // index would number the landmarks 1,3,4 the moment one was placed between
  // them. Each kind counts its own.
  let nRoi=0, nBg=0;
  s.pairs.forEach(p=>{
    const [X,Y]=img2can(p[0],p[1],g);
    if(isBg(p)) mark(x,X,Y,"B"+(++nBg),BG_COL,u,pairR(p),ns);
    else        mark(x,X,Y,p[4]||(++nRoi),"#4da3ff",u,pairR(p),ns);
  });
  const nextLabel = bgMode ? "B"+(bgPairs(s).length+1)
                  : guided ? gTarget : roiPairs(s).length+1;
  const nextCol = bgMode ? BG_COL : "#d29922";
  if(pending){ const [X,Y]=img2can(pending[0],pending[1],g);
               mark(x,X,Y,nextLabel,nextCol,u,pending[2]||defaultR(),ns); }
  if(ptDrag){ const [X,Y]=img2can(ptDrag.ix,ptDrag.iy,g);
              mark(x,X,Y,nextLabel,nextCol,u,ptDrag.r,ns); }
}
function drawPl(){
  const c=el("cPl"), x=c.getContext("2d");
  if(!active) return;
  const img=plateImg();
  if(!img.naturalWidth){ img.addEventListener("load", drawPl, {once:true}); return; }
  fit(c,img); x.drawImage(img,0,0);
  const s=st(active), P=PLATES[s.plate], u=uiScale(c), done=usedSeeds(s);
  const ns=numScale(P, c, u);
  // Every seed carries its number, because the number IS the click-through
  // order - without it the list exists only in the code. Done seeds go hollow
  // and the current one gets a bright ring, so progress down the plate is
  // visible without reading anything.
  P.seeds.forEach((sd,i)=>{
    const N=i+1, X=sd.xf*c.width, Y=sd.yf*c.height;
    const isDone=done.has(N), isTgt=guided && N===gTarget;
    x.beginPath(); x.arc(X,Y,(isTgt?8:5)*u,0,6.284);
    x.fillStyle=sd.hex||"#4da3ff"; x.globalAlpha=isDone?.25:.85; x.fill();
    x.globalAlpha=1; x.lineWidth=(isTgt?3:1.2)*u;
    x.strokeStyle=isTgt?"#3fb950":"#000"; x.stroke();
    x.save();
    const fs=(isTgt?NUM_PX:NUM_PX_SEED)*ns;
    x.font="bold "+(fs*u)+"px system-ui";
    x.textAlign="center"; x.textBaseline="middle";
    x.lineWidth=4*u; x.strokeStyle="#04121f"; x.lineJoin="round";
    const off=fs*0.55*u;
    const lx=X+off, ly=Y-off;
    x.strokeText(N, lx, ly);
    x.fillStyle = isTgt ? "#7ee787" : isDone ? "#6e7681" : "#fff";
    x.fillText(N, lx, ly);
    x.restore();
  });
  s.pairs.forEach((p,i)=>mark(x,p[2],p[3],p[4]||i+1,"#4da3ff",u,null,ns));
}
// Both canvases are drawn at their bitmap's own resolution and then fitted into
// the pane by CSS, so a size in CANVAS pixels is not a size on SCREEN: a 1427 px
// plate in a 493 px pane shrinks everything by 2.9x. That is what made the
// landmark numbers 5 px tall - drawn all along, and effectively invisible.
// Every annotation is therefore given in screen pixels and divided back through.
function uiScale(c){
  const b=c.getBoundingClientRect();
  const k=Math.min(b.width/c.width, b.height/c.height);
  return k>0 ? 1/k : 1;
}
// A landmark is its ring plus its NUMBER, and the number is the half that says
// which point on the plate answers which point on the section. It gets a filled
// badge because it sits over whatever the atlas or the tissue happens to be
// there, and plain text was unreadable against the pale plates.
// One knob for how large every annotation number is drawn, in SCREEN pixels
// before uiScale divides it back through. The numbers carry the click-through
// order, so they are the part that has to be readable at a glance rather than
// squinted at; the dots they label stay small so the tissue underneath is not
// covered up.
const NUM_PX = 36;                      // landmark badge and seed number
const NUM_PX_SEED = 30;                 // plate seeds, of which there can be 30
// ...but only where they fit. A plate carrying 30 seeds gives each one about
// 35 screen pixels of clear space and a full "10 Dm" label wants around 55, so
// on the dense plates the labels ran into each other. P.nn is that plate's
// median nearest-neighbour distance as a fraction of its diagonal, measured in
// 04l's plate build; converting it against the CURRENT canvas means the numbers
// re-scale when the window changes instead of being sized once for a pane that
// no longer exists. Floored at half, so dense plates still read at roughly twice
// the size they were before any of this.
const NUM_TARGET = 55;
function numScale(P, c, u){
  if(!P || !P.nn) return 1;
  const nnScreen = P.nn * Math.hypot(c.width, c.height) / u;
  return Math.max(0.5, Math.min(1, nnScreen / NUM_TARGET));
}
// A landmark now has a RADIUS as well as a position - see secDown(). It is drawn
// as the circle, and the ring is what the number is anchored to.
function mark(x,X,Y,n,col,u,rad,ns){
  u = u || 1; const NP = NUM_PX * (ns || 1);
  const R = rad || 8*u;
  x.beginPath(); x.arc(X,Y,R,0,6.284); x.lineWidth=2.5*u; x.strokeStyle=col; x.stroke();
  x.beginPath(); x.arc(X,Y,1.5*u,0,6.284); x.fillStyle=col; x.fill();   // the point itself
  const br=NP*0.62*u, off=(R+br*0.85)*0.72;
  const bx=X+off, by=Y-off;
  x.beginPath(); x.arc(bx,by,br,0,6.284);
  x.fillStyle=col; x.fill(); x.lineWidth=1.5*u; x.strokeStyle="#04121f"; x.stroke();
  x.save();
  x.fillStyle="#04121f"; x.font="bold "+(NP*u)+"px system-ui";
  x.textAlign="center"; x.textBaseline="middle";
  x.fillText(n, bx, by);
  x.restore();
}
// `object-fit:contain` fits the bitmap inside the element and centres it, so the
// element box is NOT the drawn area - there is a letterbox on two sides whose
// size depends on the aspect ratios. Scaling by width alone, as this used to,
// would put every landmark off-target by the size of that band. Undo the fit.
const canvasXY = (c,e) => {
  const r=c.getBoundingClientRect(), k=Math.min(r.width/c.width, r.height/c.height);
  const ox=r.left+(r.width-c.width*k)/2, oy=r.top+(r.height-c.height*k)/2;
  return [(e.clientX-ox)/k, (e.clientY-oy)/k];
};

// Rotating and placing a landmark are separated by the MODE, not by watching how
// far the mouse moved. An earlier version guessed from the drag distance and
// suppressed the click that followed; once `secDown` also had to return early
// when the tool was closed, that flag could be left set from the last rotation
// and would silently swallow the next genuine click. The mode makes it
// unnecessary, so it is gone: `live` below is local to one drag and never
// consulted by the click handler.
let rotDrag=null, rotMode=false, draftRot=null;
const DEG_PER_PX = 0.4, DEG_PER_PX_FINE = 0.05;
// The angle actually drawn: the live draft mid-drag, otherwise what is saved for
// this section - and since the drag commits on release those are the same value
// a moment later. The draft exists only so the section can follow the mouse.
const effRot = () => (rotMode && draftRot!==null) ? draftRot : (st(active).rot||0);

// Rotate is a MODE, so dragging cannot be mistaken for placing a landmark and
// vice versa. While it is on, clicks on the section do not place points.
function toggleRotMode(){
  if(!active) return;
  rotMode = !rotMode;
  draftRot = null;            // nothing is ever left uncommitted; this is belt and braces
  el("cSec").classList.toggle("rotmode", rotMode);
  drawSec(); status();
}
// "Original" is the orientation 04a_reformat produced - the frame every stored
// coordinate already lives in - so restoring it is exactly rot = 0. It commits
// immediately, and discards any draft, because there is nothing to preview.
function restoreTilt(){
  if(!active) return;
  draftRot = null; st(active).rot = 0; save(); drawSec(); status(); paintCell(active);
}
function secDown(e){
  if(!active || e.button!==0) return;
  // preventDefault below stops the browser moving focus here, so take it
  // explicitly - otherwise focus stays on whatever was clicked last and the
  // arrow keys keep going to that instead of the plate.
  el("cSec").focus();
  if(rotMode){                               // the rotate tool owns the mouse
    rotDrag={x:e.clientX, rot:effRot(), live:false}; e.preventDefault();
    return;
  }
  const [ix,iy] = can2img(...canvasXY(el("cSec"), e), secGeom());
  ptDrag = {ix, iy, r: defaultR()};
  e.preventDefault(); drawSec(); status();
}
addEventListener("mousemove", e=>{
  if(ptDrag){
    // radius = how far the mouse has travelled from the point, in image pixels,
    // so the circle follows the cursor and what you see is what is stored
    const [mx,my] = can2img(...canvasXY(el("cSec"), e), secGeom());
    const d = Math.hypot(mx-ptDrag.ix, my-ptDrag.iy);
    ptDrag.r = Math.max(2*imgK(), d);
    drawSec(); status();
    return;
  }
  if(!rotDrag) return;
  const dx=e.clientX-rotDrag.x;
  if(!rotDrag.live && Math.abs(dx)<=3) return;   // ignore the jitter of a plain press
  rotDrag.live = true;
  el("cSec").classList.add("rotating");
  const per = e.shiftKey ? DEG_PER_PX_FINE : DEG_PER_PX;   // shift = fine
  draftRot = ((rotDrag.rot + dx*per) % 360 + 360) % 360;
  drawSec(); status();
  paintCellRot(active, draftRot);       // the strip follows the drag, not the release
});
// The tilt commits itself on release. An angle the operator has to remember to
// press a button for is an angle that gets lost - and losing it was silent,
// because the section simply sprang back and looked like it had never been
// turned. It is stored per section like every other decision, so returning to a
// section shows it at the angle it was left at.
addEventListener("mouseup", ()=>{
  if(ptDrag){
    const {ix, iy, r} = ptDrag;
    ptDrag = null;
    commitPoint(ix, iy, r);
    return;
  }
  if(!rotDrag) return;
  const committed = rotDrag.live && active && draftRot!==null;
  rotDrag = null;
  el("cSec").classList.remove("rotating");
  if(committed){ st(active).rot = draftRot; draftRot = null; save(); paintCell(active); }
  drawSec(); status();
});

// ---- guided mode: the plate's own seeds as a numbered click-through list ----
//
// Free correspondence takes two clicks and the operator has to find the SAME
// anatomical point twice, once on each picture. Guided mode replaces the plate
// half with the seed itself: the list is walked in its fixed order, and one
// click on the section says "seed N is here". Half the clicks, and the plate
// point is exact rather than eyeballed.
//
// What it changes about the RESULT, and this is worth being plain about: a
// landmark placed this way is the operator asserting where a region is, so the
// warp reproduces that assertion at that point exactly - a thin-plate spline
// interpolates its landmarks with zero residual by construction. Seeds that were
// NOT clicked are still atlas-derived, interpolated from the ones that were, and
// those are the rows the atlas is actually doing work for. The residual stops
// being an independent check on a guided pair, so every landmark records the
// seed it came from (or blank for a free click) and the exports carry it. Which
// method produced a number stays recoverable instead of being lost in the mean.
// ON by default, because this IS the curation process rather than an
// alternative to it: the plate's ROIs are numbered, one click places the next
// one on the section at the size you drag, and z steps back. Free
// correspondence is still there behind the button for the cases where the
// useful matching feature is not a region centre, but it is no longer what you
// get by accident on first load.
let guided=true, gTarget=0;
const seedsOf   = s => PLATES[s.plate].seeds;
const usedSeeds = s => new Set(s.pairs.map(p=>p[4]).filter(n=>n));
// Resume where the section was left: the pairs record which seeds are done, so
// the cursor is derived from them rather than kept as a separate fact that could
// disagree with them.
function firstUnusedSeed(s){
  const u=usedSeeds(s), n=seedsOf(s).length;
  for(let i=1;i<=n;i++) if(!u.has(i)) return i;
  return 0;                                  // 0 = nothing left on this plate
}
function gSync(){ gTarget = active ? firstUnusedSeed(st(active)) : 0; }
function gAdvance(){
  const s=st(active), n=seedsOf(s).length, u=usedSeeds(s);
  let t=gTarget+1; while(t<=n && u.has(t)) t++;
  gTarget = t<=n ? t : 0;
}
function toggleGuided(){
  guided=!guided;
  pending=null;            // a half-made free pair is not a guided one
  if(guided) gSync();
  drawSec(); drawPl(); status();
}
// A seed that is not on this section is skipped, not clicked somewhere vague.
function skipSeed(){ if(!guided || !active || !gTarget) return;
  gAdvance(); drawPl(); status(); }

// ---- placing a landmark: press, size it, release --------------------------
//
// A landmark is a position AND a radius. The radius is set in the same gesture
// that places it: press where the point is, drag out to the size you want, let
// go. A plain click without moving keeps the default, so nothing is slower than
// it was. Sizing afterwards would mean selecting the landmark again and
// remembering which one it was - the size is known at the moment of placing, so
// that is when it is asked for.
//
// This is why the canvas has no onclick any more: a click handler would fire
// after mouseup and place the point a second time.
// Default radius for a new ROI, in canonical grid px. Set once and reused, so
// placing twenty ROIs of the same size is twenty clicks rather than twenty
// drags; dragging still overrides it for the one being placed. Kept in the same
// store as everything else, so it survives a reload like every other decision.
const PT_R_KEY = "ls_roi_curator_v1_size";
let PT_R_CANON = 8;
try { const v = parseFloat(localStorage.getItem(PT_R_KEY)); if(v > 0) PT_R_CANON = v; }
catch(e){}
function onRoiSize(v){
  PT_R_CANON = Math.max(1, +v || 1);
  try { localStorage.setItem(PT_R_KEY, String(PT_R_CANON)); } catch(e){}
  el("roiSizeVal").textContent = PT_R_CANON;
  drawSec();
}
const imgK = () => (secImg.naturalWidth || SEC_GRID) / SEC_GRID;
const defaultR = () => PT_R_CANON * imgK();
const pairR = p => p[5] || defaultR();      // 4- and 5-element pairs predate this
let ptDrag = null;                          // {ix, iy, r} while the button is down

// ---- background discs -----------------------------------------------------
//
// A second kind of disc, marking tissue the operator judges to carry no real
// signal. Everything downstream measures it with the SAME detector as a real
// ROI - that identity is the whole point, because "how many cells does the
// detector find where there are none" is a false-positive rate, and it is
// measured per section rather than assumed.
//
// It is not a negative control. The primary antibody is still on that tissue,
// so this is non-specific binding plus autofluorescence, not zero. It sharpens
// relative comparisons; it does not license absolute positivity.
//
// Stored as a 7th element on an ordinary pair. Pairs are 5 or 6 long already,
// so this is additive and every existing saved section loads unchanged - the
// same reason `companion` extends reformat()'s return rather than altering it.
const BG_MARK = "bg";
const isBg      = p => p[6] === BG_MARK;
const roiPairs  = s => s.pairs.filter(p => !isBg(p));
const bgPairs   = s => s.pairs.filter(isBg);
// Distinct from ROI blue, pending amber, ambiguous gold and guided green, and
// still legible on dark tissue.
const BG_COL = "#f778ba";
let bgMode = false;

// A mode rather than a modifier key, matching Rotate: two or three go down in a
// row, and a held key that slips would silently file a background disc as a
// region - the error that costs most and shows least.
function toggleBgMode(){
  if(!active) return;
  bgMode = !bgMode;
  if(bgMode) rotMode = false;          // two modes owning the mouse is one too many
  el("cSec").classList.toggle("bgmode", bgMode);
  el("cSec").classList.toggle("rotmode", rotMode);
  drawSec(); status();
}

function commitPoint(ix, iy, r){
  const s=st(active);
  if(bgMode){
    // No plate coordinate, and deliberately no seed number: the guided cursor
    // must not advance, or placing a background disc would silently consume the
    // next region and desync the click-through order for the rest of the plate.
    s.pairs.push([ix, iy, 0, 0, 0, r, BG_MARK]);
    save(); drawSec(); drawPl(); status(); paintCell(active);
    return;
  }
  if(guided){
    const sd=seedsOf(s)[gTarget-1];
    if(!sd) return;                          // list finished - nothing to pair
    const P=PLATES[s.plate];
    s.pairs.push([ix, iy, sd.xf*P.w, sd.yf*P.h, gTarget, r]);
    gAdvance(); save(); drawSec(); drawPl(); status(); paintCell(active);
    return;
  }
  pending = [ix, iy, r];                     // free mode still waits for the plate
  drawSec(); status();
}
function clickPl(e){
  if(!active) return;
  const [px,py]=canvasXY(el("cPl"), e);
  if(guided){
    // The plate point comes from the seed here, so a click RE-AIMS the list at
    // the nearest one instead of placing anything - that is how you go back to a
    // seed you skipped, or jump ahead to one you can clearly see.
    const s=st(active), P=PLATES[s.plate], c=el("cPl");
    let best=0, bd=Infinity;
    P.seeds.forEach((sd,i)=>{
      const d=Math.hypot(sd.xf*c.width-px, sd.yf*c.height-py);
      if(d<bd){ bd=d; best=i+1; }
    });
    if(best){ gTarget=best; drawPl(); status(); }
    return;
  }
  if(!pending) return;
  st(active).pairs.push([pending[0],pending[1],px,py,0,pending[2]||defaultR()]);
  pending=null;
  save(); drawSec(); drawPl(); status(); paintCell(active);
}
function undoPt(){
  if(!active) return;
  if(pending){ pending=null; } else st(active).pairs.pop();
  gSync();                       // the cursor follows the pairs, both ways
  save(); drawSec(); drawPl(); status(); paintCell(active);
}
function clearPts(){ if(!active) return; st(active).pairs=[]; pending=null; save();
  gSync(); drawSec(); drawPl(); status(); paintCell(active); }

function status(){
  const s=st(active), T=transform(s.pairs);
  const nRoi = roiPairs(s).length, nBg = bgPairs(s).length;
  el("npair").textContent = nRoi;
  el("bgBtn").textContent = bgMode ? "Background \u2713" : "Background";
  el("bgBtn").classList.toggle("bg-on", bgMode);
  el("bgBtn").title = "mark tissue with no real signal - this measures the"
                    + " false-positive rate of the detector on this section";
  // Landmarks are numbered in the order they are placed, so the pair being built
  // right now has a number before it exists. Both panes say which one, and which
  // half of it is outstanding - counting rings to work out "am I on 4 or 5?" is
  // exactly the bookkeeping the numbers are there to remove.
  const nextN = nRoi + 1;
  const seeds = seedsOf(s), tgt = gTarget ? seeds[gTarget-1] : null;

  el("guideBtn").textContent = guided ? "Guided ✓" : "Guided";
  el("guideBtn").classList.toggle("guide-on", guided);
  el("guideBtn").disabled = !seeds.length;
  el("guideBtn").title = seeds.length ? ""
    : "this plate carries no region seeds, so there is no list to walk";
  el("skipBtn").disabled = !(guided && gTarget);
  if(guided){
    const nameOf = sd => sd ? (sd.amb || sd.region) : "";
    el("secTitle").textContent = tgt
      ? "SECTION - click where seed " + gTarget + " (" + nameOf(tgt) + ") is"
      : "SECTION - every seed on this plate is placed";
    el("plTitle").textContent = tgt
      ? "ATLAS PLATE - seed " + gTarget + " of " + seeds.length + " is the target"
      : "ATLAS PLATE - list finished; click a seed to go back to it";
    el("lmHint").innerHTML = tgt
      ? `seed <b>${gTarget}</b> of ${seeds.length} &middot; <b>${nameOf(tgt)}</b>`
        + ` &middot; ${usedSeeds(s).size} placed`
        + `<br><span style="color:#9aa0a8">click the section to place it &middot; `
        + `Skip if it is not on this section &middot; click a plate seed to re-aim</span>`
      : `all ${seeds.length} seeds placed - click one on the plate to redo it`;
  } else {
    el("secTitle").textContent = pending
      ? "SECTION - landmark " + nextN + " placed"
      : "SECTION - click to place landmark " + nextN;
    el("plTitle").textContent = pending
      ? "ATLAS PLATE - click the matching point for landmark " + nextN
      : "ATLAS PLATE - place the section point first";
    el("lmHint").innerHTML = pending
      ? `now click the matching point on the plate for <b>landmark ${nextN}</b>`
      : `click section, then plate - next is <b>landmark ${nextN}</b>`;
  }
  // Sizing owns the hint line while the button is down, but only the hint - the
  // rest of the panel keeps updating underneath.
  if(bgMode){
    el("secTitle").textContent = "SECTION - click tissue with NO signal (background "
                              + (nBg + 1) + ")";
    el("lmHint").innerHTML =
      `<b style="color:${BG_COL}">background mode</b> &middot; ${nBg} placed`
      + `<br><span style="color:#9aa0a8">click tissue you judge to carry no real`
      + ` signal &middot; 2-3 per section &middot; b to leave</span>`;
  }
  if(ptDrag){
    el("lmHint").innerHTML =
      `radius <b>${(ptDrag.r/imgK()).toFixed(1)} px</b> `
      + `<span style="color:#9aa0a8">drag out to size &middot; release to place</span>`;
  }
  // Residual per landmark: a mis-clicked pair shows as a large error instead of
  // quietly dragging the whole fit.
  let html="";
  if(T){
    let tot=0;
    roiPairs(s).forEach(([sx,sy,px,py],i)=>{
      const [X,Y]=apply(T,px,py), r=Math.hypot(X-sx,Y-sy); tot+=r;
      html += `<div class="${r>25?"bad":""}"><span>#${i+1}</span><span>${r.toFixed(1)} px</span></div>`;
    });
    // Both counts are LANDMARKS. `tot` is summed over roiPairs, so dividing by
    // s.pairs.length would have shrunk the mean residual by however many
    // background discs the section carried - a fit quietly reported as better
    // than it is, and better the more background was marked.
    el("fit").innerHTML = T.kind==="tps"
      ? `<b style="color:#7c5cff">thin-plate spline</b> on ${nRoi} points `
        + `&middot; residual is 0 by construction`
      : `<b>affine</b> &middot; mean residual <b>${(tot/nRoi).toFixed(1)} px</b>`
        + ` &middot; ${TPS_MIN - nRoi} more point${TPS_MIN-nRoi===1?"":"s"} for a spline`;
    const P=PLATES[s.plate];
    // Ambiguous regions are listed as their group and flagged, so the summary
    // never reads as a firmer claim than the section supports.
    // The names were printed in one flat colour under a legend reading
    // "gold = not separable", so the legend pointed at nothing and the caveat
    // read as covering the whole list. It covers exactly one entry. Dl, Dm and
    // the rest are distinct locations and are not qualified by anything -
    // colouring the ambiguous entry is what makes that visible.
    const names = [...new Set(P.seeds.map(x => x.amb || x.region))];
    const gold = new Set(P.seeds.filter(x => x.amb).map(x => x.amb));
    const shown = names.map(n => gold.has(n)
      ? `<span style="color:#e3b341">${n}</span>` : n).join(", ");
    el("regInfo").innerHTML = P.seeds.length
      ? `<b>${usedSeeds(s).size}</b> of <b>${P.seeds.length}</b> placed: ${shown}`
        + bgLine(s)
        + (gold.size ? `<div style="color:#9aa0a8;margin-top:4px">`
                  + `<span style="color:#e3b341">gold</span> is ONE group whose members`
                  + ` cannot be told apart without the rostrocaudal level.`
                  + ` Every other region listed is a distinct place.</div>` : "")
      : "<span class='unlab'>this plate has no region seeds</span>";
  } else {
    el("fit").textContent = "";
    el("regInfo").innerHTML = `needs 3 pairs for an affine, ${TPS_MIN} for a spline `
      + `(have ${nRoi})`
      + bgLine(s);
    roiPairs(s).forEach((_,i)=>html+=`<div><span>#${i+1}</span><span>-</span></div>`);
  }
  el("lmlist").innerHTML = html;
  const sa = st(active);
  el("noroiBtn").textContent = sa.noroi ? "No ROI here ✓" : "No ROI here";
  el("noroiBtn").style.borderColor = sa.noroi ? "#3fb950" : "";
  el("favBtn").textContent = sa.fav ? "Favourite ★" : "Favourite";
  el("favBtn").classList.toggle("fav-on", !!sa.fav);
  el("exclBtn").textContent = sa.excl ? "Excluded ✕" : "Exclude";
  el("exclBtn").classList.toggle("kill-on", !!sa.excl);
  // Two facts now, not three: is the tool open, and what is drawn. There is no
  // uncommitted state left to report, because the drag commits itself.
  const saved = sa.rot||0;
  // Outside the transform branch on purpose: the colour key is a fact about
  // the plate on screen, and it is most wanted before three landmarks exist,
  // not after.
  regionKey(PLATES[st(active).plate]);
  navState();
  dapiBtnState();
  el("rotBtn").textContent = rotMode ? "Rotate ✓" : "Rotate";
  el("rotBtn").classList.toggle("mode-on", rotMode);
  el("rotReset").disabled = !(saved || draftRot);
  const dim = t => `<span style="color:#9aa0a8">${t}</span>`;
  el("rotInfo").innerHTML =
      rotDrag ? `tilt <b>${effRot().toFixed(1)}&deg;</b> ` + dim("release to keep")
    : rotMode ? `tilt <b>${saved.toFixed(1)}&deg;</b> ` + dim("drag left/right &middot; shift = fine &middot; kept on release")
    : saved   ? `tilted <b>${saved.toFixed(1)}&deg;</b> ` + dim("view only, landmarks unaffected")
    : dim("press Rotate to tilt the view");
}

// Called by the slider's oninput, which fires ONLY on user interaction -
// setting .value from script does not dispatch it. That is what makes the
// distinction between "the operator chose this plate" and "this section has
// never been looked at" reliable.
function onSlideUser(v){
  const s=st(active); s.assigned=true; save(); onSlide(v); paintCell(active);
}
function markAssigned(){ if(active){ st(active).assigned=true; save(); paintCell(active); status(); } }
// Favourite marks the subset chosen for actual quantification. It is ORTHOGONAL
// to the plate assignment - a section can be worth quantifying before anyone has
// landmarked it - so it sets no other flag and the export carries it on its own.
function toggleFav(){
  if(!active) return;
  const s=st(active); s.fav=!s.fav; save(); paintCell(active); status();
}
function toggleNoRoi(){
  if(!active) return;
  const s=st(active); s.noroi=!s.noroi; if(s.noroi) s.assigned=true;
  save(); paintCell(active); status();
}

// EXCLUDE is not "no ROI here". No-ROI says the section is fine and simply has
// nothing to measure at this level; exclude says the section itself should not
// be used. They are recorded separately because they mean different things to
// whoever reads the export.
function toggleExcl(){
  if(!active) return;
  const s=st(active);
  s.excl = !s.excl;
  save(); paintCell(active); status();
}

// The buttons and the arrow keys are the same two moves, so they are the same
// two functions. Wiring the buttons to their own copy would let the pair drift -
// and it is the kind of drift nobody notices, because both still appear to work.
function stepPlate(d){
  if(!active) return;
  const v = Math.min(PLATES.length - 1, Math.max(0, +el("slider").value + d));
  el("slider").value = v;
  onSlide(v);
  navState();
}
function stepSection(d){
  if(!active) return;
  const list = rows(), i = list.findIndex(x => x.uid === active);
  const j = i + d;
  if(i < 0 || j < 0 || j >= list.length) return;
  select(list[j].uid);            // the plate stays put, as with the arrow keys
}
// Grey a button out at the ends rather than have it silently do nothing - the
// strip already shows where you are, and this says where you can still go.
function navState(){
  const list = rows(), i = list.findIndex(x => x.uid === active);
  const v = +el("slider").value;
  el("secPrev").disabled = !(i > 0);
  el("secNext").disabled = !(i >= 0 && i < list.length - 1);
  el("plPrev").disabled = !active || v <= 0;
  el("plNext").disabled = !active || v >= PLATES.length - 1;
}

function onSlide(v){
  const s=st(active); s.plate=+v; save();
  gSync();                     // a different plate is a different seed list
  const P=PLATES[+v];
  el("plName").textContent = P.id;
  el("plLab").innerHTML = P.labelled
    ? `<span class="lab">${P.seeds.length} region seeds: ${[...new Set(P.seeds.map(x=>x.region))].join(", ")}</span>`
    : `<span class="unlab">no region labels on this plate</span>`;
  drawPl(); status();
  // NO render() here. render -> select -> onSlide -> render was a cycle: on load
  // it recursed until the stack blew, leaving the page half-built with dead
  // handlers - which looks exactly like "the buttons do nothing".
}

function select(uid, keep){
  active = uid; pending = null; gSync();
  const list=rows(), i=list.findIndex(d=>d.uid===uid), d=list[i], s=st(uid);
  el("secInfo").innerHTML = `<b>${d.uid}</b><br>section ${d.order} &middot; ${i+1} of ${list.length}`;
  // The plate slider does NOT follow the section. Serial sections sit at
  // neighbouring atlas levels, so the plate just scrubbed to is nearly always
  // still the right one; reloading each section's stored plate meant every z/x
  // snapped the slider back and the level had to be found again by hand.
  // The one exception is a section carrying a real decision - assigned, or
  // landmarked - where the stored plate IS the thing worth seeing.
  draftRot = null;            // a tilt drafted on one section is not another's
  // Landmarks, not all pairs: a background disc says where there is no signal,
  // which is no evidence at all about which plate this section is - snapping
  // the slider on one would jump to the default plate and look like a decision.
  const decided = s.assigned || roiPairs(s).length > 0;
  const p = decided ? s.plate : Math.min(PLATES.length - 1, +el("slider").value || 0);
  el("slider").value = p;
  secImg.src = d.img;
  onSlide(p);
  document.querySelectorAll(".cell").forEach(c=>c.classList.toggle("active", c.dataset.uid===uid));
  if(!keep) document.querySelector(`[data-uid="${CSS.escape(uid)}"]`)
    ?.scrollIntoView({inline:"center", block:"nearest"});
}
const isDone   = uid => (S[uid]?.pairs?.length || 0) >= 3;
const isNoRoi  = uid => !!S[uid]?.noroi;
const isExcl   = uid => !!S[uid]?.excl;
// Plate chosen deliberately but not landmarked - a real decision, and one the
// export used to discard.
const isPlateOnly = uid => !!S[uid]?.assigned && !isDone(uid) && !isNoRoi(uid);

// One source of truth for a cell's appearance, so the full build and the
// single-cell update cannot drift apart.
function cellClass(uid){
  // Exclusion wins the cell's appearance - it is the fact that decides whether
  // anything else about the section matters.
  const base = isExcl(uid) ? "excl"
             : isDone(uid) ? "done" : isNoRoi(uid) ? "noroi"
             : isPlateOnly(uid) ? "plateonly" : "";
  return S[uid]?.fav ? base + " fav" : base;
}
function cellTag(uid){
  const s=S[uid], n=s?.pairs?.length||0;
  if(isExcl(uid)) return "excluded";
  return isNoRoi(uid) ? "no ROI" : n ? n+" pts"
       : isPlateOnly(uid) ? PLATES[s.plate].id.replace("plate_","pl ") : "";
}
function counts(){
  const list=rows();
  el("nsec").textContent    = list.length;
  el("ndone").textContent   = list.filter(d=>isDone(d.uid)).length;
  el("nassign").textContent = list.filter(d=>isPlateOnly(d.uid)).length;
  el("nnoroi").textContent  = list.filter(d=>isNoRoi(d.uid)).length;
  // counted over the animal, not the filtered view, so it does not collapse to
  // the list length the moment "favourites only" is ticked
  el("nfav").textContent    = inScope().filter(d=>S[d.uid]?.fav).length;
  el("nexcl").textContent   = inScope().filter(d=>isExcl(d.uid)).length;
}
// Update ONE strip cell. Every interaction used to rebuild all 87 cells and
// reload their images, which is why it felt slow even when it was not recursing.
// The strip preview turns with the section. A tilt set in the big view but not
// reflected in the strip leaves the two disagreeing about what a section looks
// like, and the strip is the thing being scanned when hunting for one.
//
// Read S directly rather than through st(): this runs for every visible cell on
// every render, and st() would create a state entry for each one, turning "shown
// in the strip" into "has a record".
// Which colour means which region, taken from the seeds themselves so it can
// never drift from what is drawn. Counted per region, because "Dl" appearing
// fourteen times on a plate is worth knowing when reading the overlay - and the
// numbers those seeds carry are the order they are placed in.
function bgLine(s){
  const n = bgPairs(s).length;
  if(n >= 2) return `<div style="margin-top:4px;color:${BG_COL}">`
                  + `<b>${n}</b> background discs</div>`;
  // Only nag where it matters. A section nobody has decided to measure does not
  // need a background level yet, so the prompt waits for the favourite.
  const want = s.fav ? `<div style="margin-top:4px;color:#d29922">`
                     + `<b>${n}</b> background ${n === 1 ? "disc" : "discs"} - `
                     + `2-3 give this section a reference level and a `
                     + `false-positive rate (press b)</div>`
             : `<div style="margin-top:4px;color:#9aa0a8">${n} background discs</div>`;
  return want;
}

function regionKey(P){
  const box = el("regKey");
  if(!box) return;
  if(!P || !P.seeds.length){ box.innerHTML = ""; return; }
  // Keyed on the atlas's OWN region, not on the ambiguity group. Grouping
  // Vd, Vv and POA into one row gave them one swatch, and they are drawn in
  // three different colours - a key that shows red for a grey dot is worse than
  // no key. The group membership is still flagged, on each member.
  const by = new Map();
  for(const sd of P.seeds){
    const name = sd.region;
    const e = by.get(name) || {n: 0, hex: sd.hex || "#4da3ff", amb: sd.amb || "",
                               unk: false, seeds: []};
    e.n++;
    e.unk = e.unk || !!sd.unk;
    e.seeds.push(sd.n);
    by.set(name, e);
  }
  box.innerHTML = [...by.entries()]
    .sort((a, b) => b[1].n - a[1].n)
    .map(([name, e]) => {
      const nums = e.seeds.sort((x, y) => x - y).join(", ");
      const tip = `ROI ${nums}` + (e.amb ? `  -  one of ${e.amb}, which cannot be`
                                         + ` told apart without the rostrocaudal level` : "");
      return `<div title="${tip}"><i style="background:${e.hex}"></i>`
           + `<b style="${e.amb ? "color:#e3b341" : ""}">${name}${e.unk ? "?" : ""}</b>`
           + `<span>&times;${e.n}</span>`
           + (e.amb ? `<span style="color:#e3b341">&#9670;</span>` : "")
           + `</div>`;
    }).join("")
    // Background is not a region on the plate, so it has no seed to read a
    // colour off - but it IS drawn on the section, and a key showing every
    // colour except the pink one would be a key with a hole in it.
    + `<div title="tissue marked as carrying no real signal - measured by the`
    + ` same detector, so it reports a false-positive rate">`
    + `<i style="background:${BG_COL}"></i><b>background</b>`
    + `<span>B1, B2, ...</span></div>`;
}

function rotOf(uid){ return (S[uid] || {}).rot || 0; }

// A square rotated inside a square box overflows it by (|cos|+|sin|), so scale
// by the inverse to keep the whole section visible. Same reasoning as the main
// canvas being the diagonal of the image - nothing gets cropped by turning it -
// applied to the box the strip already has.
function rotCss(deg){
  if(!deg) return "";
  const a = deg * Math.PI / 180;
  const k = 1 / (Math.abs(Math.cos(a)) + Math.abs(Math.sin(a)));
  return `rotate(${deg}deg) scale(${k.toFixed(4)})`;
}

// Just the transform, for the live update during a drag - paintCell() also
// rewrites classes and recounts, which is far too much to do per mousemove.
function paintCellRot(uid, deg){
  const img = document.querySelector(`[data-uid="${CSS.escape(uid)}"] img`);
  if(img) img.style.transform = rotCss(deg === undefined ? rotOf(uid) : deg);
}

function paintCell(uid){
  const c=document.querySelector(`[data-uid="${CSS.escape(uid)}"]`);
  if(!c) return;
  c.className = "cell " + cellClass(uid) + (active===uid ? " active" : "");
  const cap=c.querySelector(".cap");
  if(cap) cap.innerHTML = `${DATA.find(d=>d.uid===uid).order}<br>${cellTag(uid)}`;
  paintCellRot(uid);
  counts();
}
// Full rebuild. Only on load and on animal change - not on interaction.
function render(){
  const list=rows();
  counts();
  el("strip").innerHTML = list.map(d=>
    `<div class="cell ${cellClass(d.uid)} ${active===d.uid?"active":""}"
      data-uid="${d.uid}" onclick="select('${d.uid}')">
      <img src="${d.img}" loading="lazy" alt="" style="transform:${rotCss(rotOf(d.uid))}">
      <div class="cap">${d.order}<br>${cellTag(d.uid)}</div></div>`).join("");
  if(active && !list.some(d=>d.uid===active)) active=null;
  if(list.length) select(active && list.some(d=>d.uid===active) ? active : list[0].uid, true);
}

addEventListener("keydown", e=>{
  // A focused control eats its own keys - but only the ones it actually uses.
  //
  // This used to bail on ANY input, which killed the arrows for good: tick
  // "hide excluded" once and focus sits on that checkbox, and clicking the
  // section cannot take it back because a canvas is not focusable and secDown
  // calls preventDefault. Left and right then did nothing for the rest of the
  // session, with nothing on screen to explain why.
  //
  // Only two controls genuinely need protecting: the plate slider steps itself
  // on the arrows (so letting them through moves two plates per press), and the
  // animal select does type-ahead that would swallow the letter shortcuts.
  const t = e.target, tag = t && t.tagName;
  if(tag==="TEXTAREA" || tag==="SELECT") return;
  if(tag==="INPUT"){
    if(t.type==="range" && e.key.startsWith("Arrow")) return;
    if(t.type==="text" || t.type==="search" || t.type==="number") return;
  }
  if(!active) return;
  const list=rows(), i=list.findIndex(d=>d.uid===active);
  if(e.key==="ArrowRight"){ stepPlate(1); e.preventDefault(); }
  else if(e.key==="ArrowLeft"){ stepPlate(-1); e.preventDefault(); }
  // Arrows move, letters act. x used to be "next section", paired with z; the
  // up/down arrows do that now, so the pair is retired rather than left half
  // bound - leaving z on prev while x excluded would make the muscle memory of
  // one a trap for the other.
  else if(e.key==="ArrowDown"){ stepSection(1); e.preventDefault(); }
  else if(e.key==="ArrowUp"){ stepSection(-1); e.preventDefault(); }
  else if(e.key==="a" || e.key==="A"){ markAssigned(); }
  else if(e.key==="f" || e.key==="F"){ toggleFav(); }
  else if(e.key==="x" || e.key==="X"){ toggleExcl(); }
  else if(e.key==="z" || e.key==="Z"){ undoPt(); }
  else if(e.key==="r" || e.key==="R"){ restoreTilt(); }
  else if(e.key==="b" || e.key==="B"){ toggleBgMode(); }
  else if(e.key==="g" || e.key==="G"){ toggleGuided(); }
  else if(e.key==="s" || e.key==="S"){ skipSeed(); }
  else if(e.key==="[" || e.key==="]"){
    const step = e.key === "]" ? 1 : -1;
    const v = Math.min(60, Math.max(1, PT_R_CANON + step));
    el("roiSize").value = v; onRoiSize(v); e.preventDefault();
  }
});

function exportCsv(){
  // THREE files, because there are three different decisions and collapsing them
  // loses one. A plate assignment is a judgement in its own right - "this section
  // is plate_020" - and it used to be discarded whenever it carried fewer than
  // three landmarks, which is exactly the case where the operator has decided the
  // section is not worth landmarking.
  const pl=[["scene_uid","animal","marker","subset","section_order","plate_set","plate_id","plate_index",
             "plate_has_seeds","n_landmarks","n_background","transform","status",
             "favorite","view_rotation_deg",
             "excluded"]];
  // seed_n / seed_region say whether a landmark was placed against a numbered
  // atlas seed (guided) or free-clicked, and which one. A guided pair is the
  // operator asserting a region position, so the spline reproduces it exactly
  // and its residual is not an independent check - the analysis has to be able
  // to tell the two apart, and blank means free.
  const lm=[["scene_uid","animal","marker","section_order","plate_set","plate_id","pair",
             "sec_x","sec_y","sec_r","plate_x","plate_y","residual_px",
             "seed_n","seed_region"]];
  // sec_r is the radius the ROI was placed with - the area to quantify - and
  // seed_n says which numbered atlas ROI it answers.
  //
  // roi_kind separates the two kinds of disc, and it is the ONLY thing that
  // separates them: identical columns, identical units, identical meaning of
  // sec_x/sec_y/sec_r. Everything downstream measures both the same way, which
  // is what makes the background rows a false-positive rate rather than a
  // different quantity that happens to live nearby.
  const rg=[["scene_uid","animal","marker","plate_set","plate_id","roi_kind","region",
             "region_ambiguous","ambiguity_group","region_uncertain_in_atlas",
             "sec_x","sec_y","sec_r","seed_n","n_landmarks","transform",
             "mean_residual_px"]];

  for(const d of DATA){
    const s=S[d.uid];
    // A favourite is a decision too, so it is reported even with no plate yet.
    // An exclusion is a judgement in its own right, exactly like a favourite or
    // a bare plate assignment, so it is reported even when nothing else was done
    // to the section.
    // Background discs are work too, so a section carrying only those is
    // reported rather than dropped for having made no other decision.
    if(!s || !(s.assigned || s.fav || s.excl || s.pairs.length)) continue;
    const P=PLATES[s.plate], n=roiPairs(s).length, nBg=bgPairs(s).length;
    const T=transform(s.pairs);
    const chosen = s.assigned || n>0;   // is the plate a decision, or still the default?
    const status = s.excl ? "excluded"
                 : s.noroi ? "no_roi" : n>=3 ? "registered"
                 : chosen ? "plate_only" : "favourite_only";
    // Blank rather than plate_001 when no plate was ever chosen - otherwise a
    // favourite with no assignment reads as a deliberate call on plate_001.
    pl.push([d.uid,d.animal,d.m,d.sub,d.order,PLATE_SET, chosen?P.id:"", chosen?s.plate:"",
             chosen?(P.labelled?1:0):"", n, nBg, T?T.kind:"", status,
             s.fav?1:0, (s.rot||0).toFixed(1),
             s.excl?1:0]);
    // Gate on the landmarks themselves, NOT on status - a section that was
    // landmarked and then excluded still has that work, and keying this on
    // status would silently drop it from both files the moment the exclude
    // button was pressed. The exclusion is recorded in roi_plates.csv; dropping
    // a section is a filter on that, not a hole in this one.
    // Coordinates are captured in the pixels of whatever image is on screen, and
    // 04o can render that at a multiple of the canonical grid. Divide by the
    // multiple on the way out so sec_x/sec_y always mean canonical-frame pixels -
    // the same frame the masks and every other reformatted product live in.
    // Residuals are a length in the same space, so they scale too.
    const K = (secImg.naturalWidth || SEC_GRID) / SEC_GRID;

    // Background discs need neither a transform nor three landmarks: they are
    // positions on the section, full stop. Emitting them ABOVE the gate means a
    // section the operator landmarked lightly still contributes its background
    // measurement - and that measurement is per section, so losing it would
    // leave the section's own ROIs with no reference level of their own.
    for(const pr of bgPairs(s)){
      rg.push([d.uid,d.animal,d.m,PLATE_SET, chosen?P.id:"", "background","__background__",
               0,"",0,
               (pr[0]/K).toFixed(2),(pr[1]/K).toFixed(2),(pairR(pr)/K).toFixed(2),
               "", n, "", ""]);
    }

    if(!n) continue;                    // nothing placed - nothing to say

    // The residual needs a transform; the POSITION does not. This used to be
    // gated as `n < 3 || !T`, which made a fit the price of admission for both
    // files - so a section with two landmarks, or three collinear ones, exported
    // nothing at all and looked exactly like a section nobody had touched.
    //
    // Since the automatic placement was removed, a landmark and an ROI are both
    // just things the operator put somewhere. They are recorded whether or not a
    // transform happens to exist, and the residual columns go blank when it does
    // not, which is the honest way to say "not measurable" rather than "zero".
    let tot=0;
    roiPairs(s).forEach((pr,i)=>{
      const [sx,sy,px,py,sn]=pr;
      let r=null;
      if(T){ const [X,Y]=apply(T,px,py); r=Math.hypot(X-sx,Y-sy); tot+=r; }
      const sd = sn ? P.seeds[sn-1] : null;
      lm.push([d.uid,d.animal,d.m,d.order,PLATE_SET,P.id,i+1,
               (sx/K).toFixed(2),(sy/K).toFixed(2),(pairR(pr)/K).toFixed(2),
               px.toFixed(2),py.toFixed(2), r===null ? "" : (r/K).toFixed(2),
               sn||"", sd ? ((sd.amb || sd.region) + (sd.unk ? "?" : "")) : ""]);
    });
    const mr = T ? (tot/n/K).toFixed(2) : "";
    // One row per ROI actually placed, at the position and radius it was placed
    // with. Nothing here is derived from the transform, so every row is a
    // measurement rather than a guess about where a region probably is.
    for(const pr of roiPairs(s)){
      const sd = pr[4] ? P.seeds[pr[4] - 1] : null;
      if(!sd) continue;
      rg.push([d.uid,d.animal,d.m,PLATE_SET,P.id,"roi",sd.region,
               sd.amb?1:0, sd.amb||"", sd.unk?1:0,
               (pr[0]/K).toFixed(2),(pr[1]/K).toFixed(2),(pairR(pr)/K).toFixed(2),
               sd.n, n, T?T.kind:"", mr]);
    }
  }
  dl(pl,"roi_plates.csv");
  dl(lm,"roi_landmarks.csv");
  dl(rg,"roi_regions.csv");
}
function dl(rowsArr,name){
  const b=new Blob([rowsArr.map(r=>r.join(",")).join("\\n")],{type:"text/csv"});
  const a=document.createElement("a"); a.href=URL.createObjectURL(b); a.download=name; a.click();
}
// Write the seed through on first load, so this browser holds it like any other
// decision rather than depending on the page it came from.
try { if(!localStorage.getItem(KEY) && Object.keys(S).length) save(); } catch(e){}

// When this browser already holds something, it wins - but silence is wrong when
// what it holds is one stale section and the page is carrying 257. Neither
// answer should be automatic: overwriting loses work, ignoring loses the point
// of seeding. So the page says what it has and makes taking it one click.
(function(){
  const seedN = Object.keys(SEED_STATE || {}).length;
  if(!seedN) return;
  const missing = Object.keys(SEED_STATE).filter(u => !S[u]).length;
  if(!missing) return;
  const el2 = el("seedOffer");
  el2.style.display = "";
  el2.innerHTML = `<span style="color:#d29922">this page carries `
    + `<b>${seedN}</b> curated sections, ${missing} not in this browser</span> `
    + `<button class="btn-plate" style="padding:2px 8px;font-size:12px" `
    + `onclick="adoptSeed()">Load them</button>`;
})();

// Merge, not replace: anything decided in this browser stays, and the seed fills
// what it does not have. Replacing would make the button a way to lose work.
function adoptSeed(){
  const before = Object.keys(S).length;
  for(const [uid, v] of Object.entries(SEED_STATE || {})) if(!S[uid]) S[uid] = v;
  save();
  el("seedOffer").style.display = "none";
  render(); status();
  console.log(`adopted seed: ${before} -> ${Object.keys(S).length} sections`);
}
el("roiSize").value = PT_R_CANON;
el("roiSizeVal").textContent = PT_R_CANON;
scopeLabel();
render();
</script>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--animal", default=None)
    ap.add_argument("--marker", choices=("AF488", "AF568"), default="AF568",
                    help="which channel the page OPENS on. Both are always loaded - "
                         "the selector next to the sample selector switches - so this "
                         "chooses the starting view, not what is in the page. "
                         "AF568 = pERK (the channel that gets quantified), AF488 = PCNA")
    ap.add_argument("--analysis-set", action="store_true",
                    help="narrow the pERK side to perk_analysis_set.csv. A pERK "
                         "subset only; PCNA keeps its full set")
    ap.add_argument("--worklist", nargs="?", const=WORKLIST_CSV, default=None,
                    metavar="CSV",
                    help="order the pERK side by 04n_roi_worklist.py, so stopping "
                         "part way still leaves every animal and every level covered. "
                         "Keyed on pERK uids, so PCNA keeps its full set")
    ap.add_argument("--tier", default=None,
                    help="with --worklist: only this tier (e.g. core)")
    ap.add_argument("--no-seed", action="store_true",
                    help="do not carry the app's curation into the page. The "
                         "page normally embeds whatever is in "
                         "out_root/curation so a browser copy opens with the "
                         "same work; this leaves it empty instead")
    ap.add_argument("--rgb", action="store_true",
                    help="show the two-colour composites from 04o_section_rgb.py "
                         "(DAPI blue + marker) instead of the greyscale DAPI the "
                         "geometry was computed on. Same frame either way.")
    args = ap.parse_args()

    # Both channels go into one page. They are separate physical sections and
    # stay independently curated - this shares the TOOL, not the decisions - so
    # each channel is assembled on its own terms and tagged with its own subset.
    def build(marker):
        index_csv, img_dir = marker_paths(marker)
        rgb_dir = img_dir + "_rgb"
        with open(index_csv, newline="", encoding="utf-8") as fh:
            rows = [r for r in csv.DictReader(fh) if r["kind"] == "section"]
        before, subset = len(rows), "all"

        if args.analysis_set and marker == "AF568":
            keep, _n_perk, _unpaired = analysis_uids(marker)
            rows = [r for r in rows if r["id"] in keep]
            subset = "perk_analysis_set"

        # The worklist is keyed on pERK uids, because that is the channel being
        # quantified. Reaching the PCNA side means following the pairing, which
        # the 30 unpaired sections do not survive and which would make one
        # channel's job depend on the other's. So it narrows pERK only; PCNA is
        # curated on its own full set, by the same logic in the same tool.
        rank = None
        if args.worklist and marker == "AF568":
            with open(args.worklist, newline="", encoding="utf-8") as fh:
                wl = [r for r in csv.DictReader(fh)
                      if not args.tier or r["tier"] == args.tier]
            rank = {r["scene_uid"]: int(r["rank"]) for r in wl}
            rows = [r for r in rows if r["id"] in rank]
            subset = "roi_worklist" + (":" + args.tier if args.tier else "")

        if args.animal:
            rows = [r for r in rows if r["animal"] == args.animal]
        rows.sort(key=lambda r: (rank[r["id"]],) if rank
                  else (r["animal"], int(r["section_order"] or 0)))

        # Per section, not per run: a channel can be part-built, and a page that
        # claimed a composite it does not have would show a broken image and
        # offer a DAPI toggle that does nothing. Whatever is missing falls back
        # to the greyscale the geometry was computed on.
        out = []
        for r in rows:
            has = args.rgb and os.path.exists(
                os.path.join(REFORMAT_DIR, rgb_dir, r["id"] + ".png"))
            out.append({"uid": r["id"], "animal": r["animal"], "m": marker,
                        "sub": subset, "rgb": bool(has),
                        "order": int(r["section_order"] or 0),
                        "img": (rgb_dir if has else img_dir) + "/" + r["id"] + ".png"})
        return out, subset, before

    per_marker, markers = {}, []
    for mk in ("AF568", "AF488"):
        got, subset, before = build(mk)
        per_marker[mk] = (got, subset, before)
        markers.append({"id": mk, "label": "pERK" if mk == "AF568" else "PCNA",
                        "n": len(got), "sub": subset})
    data = per_marker["AF568"][0] + per_marker["AF488"][0]

    with open(os.path.join(PLATE_DIR, "plates.csv"), newline="", encoding="utf-8") as fh:
        plates = list(csv.DictReader(fh))
    seeds = {}
    with open(os.path.join(PLATE_DIR, "seeds.csv"), newline="", encoding="utf-8") as fh:
        for s in csv.DictReader(fh):
            seeds.setdefault(s["plate_id"], []).append(
                # TWO different uncertainties, and they are not the same thing.
                # `amb` is ours: Vd/Vv/POA cannot be told apart without knowing
                # the section's rostrocaudal level, so the group is shown instead
                # of a name the data cannot support. `unk` is the ATLAS's own -
                # eight seeds are labelled "Rm (Raphe) ??" in the source, and
                # dropping that flag here made the tool report them as settled.
                {"region": s["region"], "amb": REGION_GROUP.get(s["region"], ""),
                 "unk": 1 if s.get("is_unknown") == "1" else 0,
                 "xf": float(s["x_frac"]), "yf": float(s["y_frac"]),
                 "hex": s.get("colour_hex") or "#4da3ff"})

    # A FIXED click-through order, decided here rather than in the page, so that
    # "seed 4" is the same seed in the tool, in every export and in a re-run.
    # seeds.csv is in extraction order, which is arbitrary and puts bilateral
    # partners far apart. Reading order - down the plate, left to right within a
    # row - can be followed by eye.
    #
    # The rows have to be FOUND, not rounded to a grid. Seeds on one visual row
    # sit at y values ~0.001 apart (0.2329, 0.2338, 0.2347 on plate_013) while
    # real rows are ~0.02 apart, so any fixed rounding either splits a row or
    # merges two. Splitting a row is the damaging one: the x tiebreak never
    # fires, and the order zigzags across the midline - 0.39, 0.05, 0.60, 0.94 -
    # which is exactly the thing a fixed order is supposed to stop. So rows are
    # grown greedily by gap, at a threshold between the two scales.
    #
    # Left to right every row, not serpentine. Serpentine is 14% less travel and
    # costs more than it saves: these regions are bilateral, and alternating the
    # direction flips which hemisphere the next seed is in on every row.
    # COLUMNS, top to bottom, starting from the left. Not rows: these seeds run
    # in vertical strips - a lateral arc down each side and a medial strip either
    # side of the midline - and reading across rows cut every strip into
    # fragments, so consecutive numbers landed on opposite sides of the brain.
    # Down a column the next number is the next seed in the same structure.
    #
    # COL_BAND has to be wide enough to hold a strip that drifts sideways as it
    # descends: the left lateral arc on plate_013 runs x = 0.05, 0.04, 0.07, 0.13
    # while y goes 0.23 -> 0.50. At 0.02 that arc fragments into four one-seed
    # "columns" (74% of all columns were single); at 0.08 plate_013 resolves into
    # the six strips actually present and 22% are single.
    #
    # COL_SPAN caps a column's total width as well as the step between
    # neighbours, so a strip drifting steadily sideways cannot chain across the
    # midline and swallow its bilateral partner.
    COL_BAND, COL_SPAN = 0.08, 0.12
    for _lst in seeds.values():
        _lst.sort(key=lambda s: (s["xf"], s["yf"]))
        _cols, _cur = [], [_lst[0]]
        for _s in _lst[1:]:
            if (_s["xf"] - _cur[-1]["xf"] > COL_BAND
                    or _s["xf"] - _cur[0]["xf"] > COL_SPAN):
                _cols.append(_cur); _cur = [_s]
            else:
                _cur.append(_s)
        _cols.append(_cur)
        _lst[:] = [_s for _col in _cols for _s in sorted(_col, key=lambda s: s["yf"])]
        for _i, _s in enumerate(_lst, 1):
            _s["n"] = _i

    pl = []
    for p in sorted(plates, key=lambda p: p["plate_id"]):
        img = os.path.join(PLATE_DIR, p["image_file"])
        if not os.path.exists(img):
            continue
        sd = seeds.get(p["plate_id"], [])
        # How much room a label actually has on THIS plate: the median distance
        # from a seed to its nearest neighbour, as a fraction of the plate
        # diagonal. A fraction rather than pixels because the page has to turn it
        # into screen pixels against whatever size the pane currently is - bake
        # in pixels and the scaling goes stale the moment the window changes.
        nn = 0.0
        if len(sd) > 1:
            pw, ph = int(p["px_w"]), int(p["px_h"])
            pts = [(x["xf"] * pw, x["yf"] * ph) for x in sd]
            diag = math.hypot(pw, ph)
            near = sorted(min(math.dist(a, b) for j, b in enumerate(pts) if j != i)
                          for i, a in enumerate(pts))
            nn = near[len(near) // 2] / diag
        pl.append({"id": p["plate_id"], "nn": round(nn, 5),
                   # Original plate, NOT reformatted: the seeds are fractions of
                   # this image, so no transform chain is needed.
                   "img": f"../atlas/{PLATE_SET}/{p['image_file']}",
                   "w": int(p["px_w"]), "h": int(p["px_h"]),
                   "labelled": int(bool(sd)), "seeds": sd})

    # The curation the app has on file, carried into the page so a browser copy
    # opens with the same work rather than empty. --no-seed leaves it out, which
    # is what you want when handing the file to someone who should start clean.
    seed = {}
    if not args.no_seed:
        seed_path = os.path.join(OUT_ROOT, "curation", "ls_roi_curator_v1.json")
        try:
            with open(seed_path, encoding="utf-8") as fh:
                seed = json.load(fh)
        except (OSError, ValueError):
            seed = {}

    page = (PAGE.replace("__SEED__", json.dumps(seed))
                .replace("__DATA__", json.dumps(data))
                .replace("__PLATES__", json.dumps(pl))
                .replace("__PLATESET__", json.dumps(PLATE_SET))
                .replace("__MARKERS__", json.dumps(markers))
                .replace("__MARKER__", json.dumps(args.marker))
                .replace("__SECGRID__", json.dumps(SEC_GRID)))
    with open(CURATOR_HTML, "w", encoding="utf-8") as fh:
        fh.write(page)

    lab = [p for p in pl if p["labelled"]]
    print(f"wrote {CURATOR_HTML}")
    if seed:
        print(f"  carrying {len(seed)} curated sections into the page")
    for m in markers:
        got, _sub, before = per_marker[m["id"]]
        nrgb = sum(1 for d in got if d["rgb"])
        note = "" if m["sub"] == "all" else f"  [{m['sub']}]"
        print(f"  {m['label']:5} {m['n']:4} of {before} sections{note}"
              f"   {nrgb} with a colour composite")
    print(f"  {len(data)} sections in the page, {len(pl)} plates, "
          f"{sum(len(p['seeds']) for p in pl)} region seeds")
    print(f"  {len(lab)} plates carry seeds: {lab[0]['id']} .. {lab[-1]['id']}")
    print()
    print("Scrub the plate slider until it matches, then click matching points -")
    print("section first, then plate. From three pairs the atlas regions are warped")
    print("live onto the section in their atlas colours; that overlay is the check")
    print("that matters, not the residual number.")
    print()
    print("Only the plates listed above have regions to give. A section assigned")
    print("elsewhere gets no ROIs, so there is no reason to place landmarks on it -")
    print("the working subset selects itself.")
    print()
    print("Export writes roi_landmarks.csv (every pair, with its residual) and")
    print("roi_regions.csv (one row per ROI placed, at the radius it was placed")
    print("at - nothing positioned by the transform). Background discs share that")
    print("file and are told apart by roi_kind, because they are measured the")
    print("same way: what the detector finds in them is its false-positive rate.")


if __name__ == "__main__":
    main()
