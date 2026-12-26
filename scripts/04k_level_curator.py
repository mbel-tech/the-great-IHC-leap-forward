"""Stage 4k - assign atlas levels by anchoring a few sections and interpolating.

`04c_atlas_match.py` tried to identify each section's level from its silhouette
and does not work: correlation between a section's serial order and its
best-matching plate stayed near zero on every animal tested, and the median IoU
between *adjacent* sections is barely higher than between sections **thirty
apart**. There is no ordering signal in the shape to match on. See the module
docstring of `04c`.

This uses the constraint that is actually strong. The sections were cut serially
at uniform thickness and their order is known, so **level is very nearly a linear
function of section number**. Fixing two points fixes the line. Anchor a handful
of sections by eye and the rest follow - the QUINT/VisuAlign shape of workflow,
and a few minutes per brain rather than an unsolved vision problem.

Interaction:

  **click a section** to make it active, then **drag the plate slider** (or use
  the arrow keys) to scrub through the 101 plates. The plate is drawn behind the
  section in red, so choosing a level is a direct comparison rather than a
  judgement from memory. Releasing sets an **anchor**.

  Everything between two anchors is **interpolated live** as you move - so the
  cost of an anchor is visible immediately across the whole series, which is the
  point. Sections before the first anchor and after the last are extrapolated at
  the same rate and marked separately, because they rest on a weaker assumption.

  **Two anchors per animal is the minimum** and is usually enough. More helps
  only where sectioning was uneven.

  Anchors are forced **monotonic**: an anchor that would place a later section at
  an earlier plate is rejected, because serial sections cannot run backwards.

**Only 24 of the 101 plates carry region labels** (plate_009 to plate_032,
telencephalon and POA). Those are marked in the plate strip. A section assigned
outside that range still gets a level, but no regions can be propagated to it
until the caudal plates are annotated.

Levels are assigned on the **PCNA** sections, which were the fuller set in
the first study, and carried to pERK through the pairing in
`perk_overrides.csv`.

Run:  python 04k_level_curator.py
      python 04k_level_curator.py --animal AN33
"""

import sys
import argparse
import csv
import importlib.util
import json
import os

_lsio = importlib.util.spec_from_file_location(
    "_lsio", os.path.join(os.path.dirname(os.path.abspath(__file__)), "ls_io.py"))
IO = importlib.util.module_from_spec(_lsio)
_lsio.loader.exec_module(IO)

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
# ls_config resolves LS_CONFIG, applies the defaults and validates once for
# the whole process. Imported, not re-implemented: this block used to be four
# lines copy-pasted into every stage.
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402
import ls_atlas as AT  # noqa: E402
# Whose curation a stored value holds, and the mark that follows a study when its
# folder moves - the rule 04l and the importers share.
import ls_curation as CU  # noqa: E402
import ls_channels as CH  # noqa: E402
import ls_reagent_controls as RC  # noqa: E402
import ls_icons as ICONS  # noqa: E402

OUT_ROOT = CONFIG["out_root"]
REFORMAT_DIR = os.path.join(OUT_ROOT, "reformatted")
INDEX_CSV = os.path.join(REFORMAT_DIR, "reformat_index.csv")
# Which plate set, resolved through ls_atlas - the same call 04l_roi_curator.py
# and 04e_register_elastix.py make, rather than each carrying its own copy of
# this lookup. The sets reuse plate_NNN names for different images, so a level
# anchored here against a hard-coded `plates/` while the ROI curator worked on
# `plates_final/` would carry an id that names the wrong picture, and nothing
# would show it.
PLATE_SET = AT.set_name(CONFIG)
PLATE_DIR = AT.plate_dir(CONFIG)
PLATES_CSV = os.path.join(PLATE_DIR, "plates.csv")
CURATOR_HTML = os.path.join(REFORMAT_DIR, "level_curator.html")
# Whose anchors this page holds. localStorage is per ORIGIN, and every page opened
# from file:// in Chrome is one origin - so every study's level_curator.html reads
# and writes the same key, and scene uids are built from subject names a pilot and
# a main study easily share. out_root is what makes a study a study here: it is
# where its sections live. Normalised so the same folder spelled two ways on
# Windows is still one study.
STUDY_ID = CU.study_id(OUT_ROOT)

PAGE = """<!doctype html>
<meta charset="utf-8"><title>Plate matching (older)</title>
<style>
:root{--bg:#14161a;--fg:#e8e8ea;--dim:#9aa0a8;--line:#2a2f37;--accent:#4da3ff;
      --ok:#3fb950;--warn:#d29922;--anchor:#7c5cff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 system-ui,sans-serif}
header{position:sticky;top:0;z-index:9;background:var(--bg);border-bottom:1px solid var(--line);
       padding:10px 16px;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
h1{font-size:15px;margin:0;font-weight:600}.grow{flex:1}
.row{color:var(--dim)}.row b{color:var(--fg)}
button,select{background:#1c2027;color:var(--fg);border:1px solid var(--line);border-radius:7px;
       padding:7px 11px;cursor:pointer;font:inherit}
button:hover{border-color:var(--accent)}
button.primary{background:var(--accent);border-color:var(--accent);color:#04121f;font-weight:600}
#stage{display:grid;grid-template-columns:minmax(340px,1fr) 300px;gap:16px;padding:14px}
#big{position:relative;aspect-ratio:1;background:#0e1014;border:1px solid var(--line);
     border-radius:9px;overflow:hidden;max-height:56vh;margin:auto;width:100%}
#big img{position:absolute;inset:0;margin:auto;max-width:100%;max-height:100%}
/* The plate is the ORIGINAL from the atlas set - Nissl, dark on white - not the
   DAPI-polarity copy 04a writes into reformatted/plates (that copy exists only
   for the old `plates/` set). invert() first puts it into the section's
   polarity; the sepia tint after that reads as before. */
#big .plate{filter:invert(1) sepia(1) saturate(6) hue-rotate(-30deg);opacity:.5}
#side{display:flex;flex-direction:column;gap:10px}
.card{border:1px solid var(--line);border-radius:9px;padding:10px;background:#0e1014}
.card h2{font-size:12px;margin:0 0 6px;color:var(--dim);font-weight:600;letter-spacing:.04em}
input[type=range]{width:100%}
.kv{font-size:12px;color:var(--dim)}.kv b{color:var(--fg)}
.regions{font-size:11px;color:var(--ok);word-break:break-word;min-height:1.2em}
.unlab{color:var(--warn)}
#strip{display:flex;gap:4px;overflow-x:auto;padding:10px 14px;border-top:1px solid var(--line);
       background:#101318}
.cell{flex:0 0 auto;width:84px;border:2px solid var(--line);border-radius:7px;padding:3px;
      background:#0e1014;cursor:pointer;user-select:none}
.cell:hover{border-color:var(--accent)}
.cell.active{border-color:var(--accent);box-shadow:0 0 0 2px rgba(77,163,255,.3)}
.cell.anchor{border-color:var(--anchor);background:#141026}
.cell.extrap{opacity:.62}
.cell img{width:100%;aspect-ratio:1;object-fit:contain;display:block;border-radius:4px}
.cap{font-size:9px;color:var(--dim);text-align:center;margin-top:2px;line-height:1.2}
.cap b{color:var(--fg)}
.cell.anchor .cap b{color:#a48bff}
footer{position:sticky;bottom:0;background:var(--bg);border-top:1px solid var(--line);
       padding:9px 16px;font-size:12px;color:var(--dim)}
kbd{display:inline-block;padding:1px 6px;border:1px solid var(--line);border-radius:4px;
    background:#1c2027;font:600 11px ui-monospace,monospace}
.rcbadge{background:#a05a00;color:#fff;border-radius:3px;padding:0 5px;font-size:11px;font-weight:600}
</style>
<header>
  <h1>Plate matching (older)</h1>
  <select id="animal" onchange="render()"></select>
  <span class="row"><b id="nsec"></b> sections</span>
  <span class="row" style="color:#a48bff"><b id="nanch"></b> anchors</span>
  <span class="row"><b id="ninterp"></b> interpolated</span>
  <span class="row" style="color:#d29922"><b id="nextrap"></b> extrapolated</span>
  <span class="row" id="dropRow" style="color:#d29922;display:none"><b id="ndropped"></b> anchor(s) dropped - plate no longer in this atlas</span>
  <span class="row" id="studyNote" style="color:#d29922;display:none"></span>
  <span class="row" id="live"></span>
  <span class="grow"></span>
  <button onclick="clearAnimal()" data-ic="delete_sweep">Clear this animal</button>
  <button class="primary" onclick="exportCsv()" data-ic="download">Export CSV</button>
</header>
<div id="stage">
  <div id="big">
    <img id="bigPlate" class="plate" alt="">
    <img id="bigSec" alt="">
  </div>
  <div id="side">
    <div class="card">
      <h2>SECTION</h2>
      <div class="kv" id="secInfo">click a section below</div>
    </div>
    <div class="card">
      <h2>PLATE</h2>
      <input type="range" id="slider" min="0" max="0" value="0" oninput="onSlide(this.value)">
      <div class="kv"><b id="plateName">-</b> <span id="plateIdx"></span></div>
      <div class="regions" id="plateRegions"></div>
      <div style="margin-top:8px;display:flex;gap:6px">
        <button onclick="setAnchor()" style="flex:1" data-ic="anchor">Set anchor</button>
        <button onclick="dropAnchor()" style="flex:1" data-ic="remove_circle">Drop anchor</button>
      </div>
    </div>
    <div class="card">
      <h2>HOW THIS WORKS</h2>
      <div class="kv">Sections were cut serially at uniform thickness, so level is
      close to linear in section number. Two anchors fix the line; the rest follow.
      Anchors are forced monotonic.</div>
    </div>
  </div>
</div>
<div id="strip"></div>
<footer>
  <kbd>click</kbd> select a section &middot;
  <kbd>&larr;</kbd><kbd>&rarr;</kbd> change plate &middot;
  <kbd>shift</kbd>+arrows jump 10 &middot;
  <kbd>a</kbd> set anchor &middot; <kbd>d</kbd> drop anchor &middot;
  <span style="color:#7c5cff">purple</span> = anchor,
  faded = extrapolated beyond the outermost anchors &middot; changes autosave
</footer>
<script>
const DATA = __DATA__;      // [{uid, animal, series, order, img, reagent_control}]
const PLATES = __PLATES__;  // [{id, img, regions, missing}]
const KEY = "ls_level_curator_v1";
// The key stays the same - the app mirrors it to the project by name (app/state.py
// KEYS) - and the value is filed per study inside it: {_studies: {STUDY: anchors},
// _legacy: {...}}. Underscore-led because a scene uid cannot start with one, so the
// two shapes cannot be mistaken for each other.
const STUDY = __STUDY__;
// The study's own mark (out_root/curation/study_id.txt), which moves WITH the
// folder when the data goes to another drive - STUDY does not. Every save records
// it in _tokens, so the page rebuilt in the new place can tell its own anchors
// under the old folder from another study's under the same uids. See
// scripts/ls_curation.py, and carriedFrom in 04l_roi_curator.py, the same rule.
const TOKEN = __TOKEN__;

// Never PLATES[i] bare. A migrated bare-integer anchor (see migrateAnchors
// below) keeps whatever index it was stored with even when that index is
// past the end of a shorter atlas - there is nothing to check it against at
// migration time, only an atlas to check it against at READ time - so every
// place this page turns an index into a plate has to fail closed rather than
// throw. Same shape, same reason as 04l_roi_curator.py's plateAt/BLANK_PLATE.
const BLANK_PLATE = {id: "", img: "", regions: "", missing: 1};
const plateAt = i => PLATES[i] || BLANK_PLATE;

// uid -> {id, at}. It was uid -> plate index, which is a claim about an ARRAY:
// swap the plate set and every anchor silently moves a whole animal's series
// to a different level, with the interpolation between anchors carrying the
// error to every section in between. The index is kept as `at` for the
// slider; `id` is what survives a swap.
const PLATE_BY_ID = Object.fromEntries(PLATES.map((p, i) => [p.id, i]));
// plate_020 -> "Plate 20" on screen; the id in the store and the export is unchanged.
const plateLabel = id => String(id || "").replace(/^[A-Za-z]*plate_0*(\\d+)$/, "Plate $1");
// The id -> slot map for whatever array is being migrated against, same
// shape as 04l_roi_curator.py's plateIndex: PLATES is mapped once, a caller
// passing its own array (the test suite's FAKE atlas) gets a map of that
// array instead.
const plateIndex = plates => (!plates || plates === PLATES) ? PLATE_BY_ID
  : Object.fromEntries(plates.map((p, i) => [p.id, i]));

function migrateAnchors(raw, plates){
  const by = plateIndex(plates);
  const out = {};
  Object.entries(raw || {}).forEach(([uid, v]) => {
    if (typeof v === "number") {
      // A legacy bare index past the end of a SHORTER atlas is dropped, not
      // kept with a blank id: kept, it would still carry a real (wrong)
      // number into assign()'s unclamped interpolation between anchors,
      // handing OTHER sections a plate that does not exist for exactly the
      // reason this whole change exists to prevent - a wrong anchor is worse
      // than a missing one.
      const p = (plates||PLATES)[v];
      if (!p) return;
      out[uid] = {id: p.id, at: v};
      return;
    }
    if (!v || !v.id) return;
    const i = by[v.id];
    // An anchor to a plate this atlas does not have is DROPPED from the
    // constraint rather than left pointing at whatever now sits at its index.
    // A wrong anchor is worse than a missing one: everything between two
    // anchors is interpolated from them. Unlike 04l's per-section landmarks,
    // an anchor carries no curated content of its own to protect by keeping
    // it around unverified - it IS the claim "this section is at this plate",
    // nothing else - and this page has no fingerprint table to tell a
    // re-render from a genuine loss, so there is no honest state to mark it
    // WITH beyond "gone". See the commit message for the fuller argument.
    if (i === undefined) return;
    out[uid] = {id: v.id, at: i};
  });
  return out;
}

// A store written before anchors were filed per study is a flat {uid: anchor}
// that cannot say whose it is. This page takes the anchors for ITS sections (its
// own bucket wins where both have one) and leaves the rest under _legacy, for the
// page whose sections they are: one study's page must not show another's anchors,
// and must not delete them either.
//
// A study whose folder moved has no entry under its new one. Its anchors under the
// old folder are carried over - copied in, the old entry left in place - when that
// entry carries this study's mark and is the only one that does. Two marked
// entries are not guessed between, and an unmarked one (saved before marks were
// recorded) may be another study sharing these uids: both are only reported. An
// entry marked as another study's is that study's and is not mentioned at all.
function openStore(raw, uids){
  // Not wrapped in try: a value that does not parse must stop the page, as it
  // always has, rather than read as empty and be saved over on the first click.
  const v = JSON.parse(raw || "{}") || {};
  const store = (v._studies && typeof v._studies === "object")
    ? {_studies: v._studies, _legacy: v._legacy || {},
       _tokens: (v._tokens && typeof v._tokens === "object") ? v._tokens : {}}
    : {_studies: {}, _legacy: v, _tokens: {}};
  let from = null, seen = [];
  if(!(STUDY in store._studies)){
    const others = Object.keys(store._studies).filter(k => k !== STUDY
      && Object.keys(store._studies[k] || {}).some(u => uids.includes(u)));
    const marked = others.filter(k => store._tokens[k] === TOKEN);
    if(marked.length === 1) from = marked[0];
    else seen = marked.length ? marked : others.filter(k => !(k in store._tokens));
  }
  const mine = Object.assign({}, store._studies[from || STUDY] || {});
  for(const u of uids) if(u in store._legacy){
    if(!(u in mine)) mine[u] = store._legacy[u];
    delete store._legacy[u];
  }
  const note = from ? `Anchors from ${from} were carried over`
    : seen.length ? `Anchors from another folder exist (${seen.join(", ")}) and were not`
      + " carried over: it cannot be told whether they are this study's." : "";
  return {store, mine, note};
}
const OPENED = openStore(localStorage.getItem(KEY), DATA.map(d => d.uid));
const STORE = OPENED.store;
const ANCHORS_RAW = OPENED.mine;
let anchors = migrateAnchors(ANCHORS_RAW, PLATES);
// Which uids migrateAnchors dropped, so the notice below can tell the
// operator rather than let a needed re-confirmation look identical to a
// section that was simply never anchored.
const droppedAnchors = Object.keys(ANCHORS_RAW).filter(u => !(u in anchors));
let active = null;

// `el` has to exist before the notice below reaches for it - `const` does not
// hoist, and a plan that put an identity block after its first use already
// took a whole page's suite down once this way (see 04l_roi_curator.py's
// PLATE_BY_ID / plateIndex, declared above initState for the same reason).
const el = id => document.getElementById(id);
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g,
  c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
// A negative reagent control (stained without the primary, with an isotype IgG, or
// unstained) is curated exactly like any other section; the badge only says so.
// The record's reagent_control is the kind, set by the generator from config.
const rcBadge = d => d && d.reagent_control
  ? ` <span class="rcbadge" title="${esc(d.reagent_control)}">negative reagent control</span>` : "";
el("strip").addEventListener("click", e => {
  const c = e.target.closest && e.target.closest(".cell"); if(c) select(c.dataset.uid);
});

if(OPENED.note){
  console.log(OPENED.note);
  const box = el("studyNote");
  if(box){ box.textContent = OPENED.note; box.style.display = ""; }
}
if(droppedAnchors.length){
  const box = el("dropRow"), n = el("ndropped");
  if(box) box.style.display = "";
  if(n) n.textContent = droppedAnchors.length;
}
// THE SERIES, NOT THE ANIMAL, is what a level is interpolated along. A reagent
// control is numbered by 00 in a series of its own (animal + "#rc"): its
// section_order restarts at 1 and would interleave with its donor animal's, so
// grouped by animal an unanchored control took a level interpolated from the
// donor's anchors and anchoring it moved the donor's. The key is internal: the
// select shows "<animal> (negative reagent control)" and the export writes the animal.
const RC_SERIES = "#rc";
const seriesOf = d => d.series || d.animal;
const seriesLabel = s => s.endsWith(RC_SERIES)
  ? s.slice(0, -RC_SERIES.length) + " (negative reagent control)" : s;
const seriesBase = s => s.endsWith(RC_SERIES) ? s.slice(0, -RC_SERIES.length) : s;
const seriesList = () => [...new Set(DATA.map(seriesOf))].sort((a,b) =>
  (+seriesBase(a).slice(2) - +seriesBase(b).slice(2))
  || (seriesBase(a) < seriesBase(b) ? -1 : seriesBase(a) > seriesBase(b) ? 1 : 0)
  || (a.endsWith(RC_SERIES) - b.endsWith(RC_SERIES)));
const animals = seriesList();
el("animal").innerHTML = animals.map(a => `<option value="${esc(a)}">${esc(seriesLabel(a))}</option>`).join("");
el("slider").max = PLATES.length - 1;
// Writes this study's bucket and carries every other one, every mark, and whatever
// of the legacy store is not this page's, through unchanged. The key is read AGAIN
// here rather than taken from STORE: another study's page open in a second tab
// saves into the same key, and writing back what this page saw when it opened
// would undo that tab's work.
const save = () => {
  const cur = openStore(localStorage.getItem(KEY), DATA.map(d => d.uid)).store;
  cur._studies[STUDY] = anchors;
  const out = {_studies: cur._studies,
               _tokens: Object.assign({}, cur._tokens, {[STUDY]: TOKEN})};
  if(Object.keys(cur._legacy).length) out._legacy = cur._legacy;
  localStorage.setItem(KEY, JSON.stringify(out));
};
const rows = () => DATA.filter(d => seriesOf(d) === el("animal").value)
                       .sort((a,b) => a.order - b.order);

// --- the whole method, in one function ---------------------------------------
// Level is linear in section number between anchors. Outside the outermost
// anchors it continues at the same rate, which is a weaker claim, so those are
// marked separately rather than silently blended in.
// Plates may carry a real level (Wullimann section numbers, which are NOT evenly
// spaced). Interpolation then runs on the level and the nearest plate is picked;
// without levels (salmon) lv/at are the identity and nothing changes.
const HAS_LEVEL = PLATES.length > 0 && PLATES.every(p => p.level !== null && p.level !== undefined);
const lv = i => (HAS_LEVEL && PLATES[i]) ? PLATES[i].level : i;
const at = v => {
  if(!HAS_LEVEL) return Math.round(v);
  let best = 0;
  for(let i=1;i<PLATES.length;i++) if(Math.abs(PLATES[i].level - v) < Math.abs(PLATES[best].level - v)) best = i;
  return best;
};
function assign(list){
  const anc = list.map((d,i) => [i, anchors[d.uid] && anchors[d.uid].at])
                  .filter(x => x[1] !== undefined);
  const out = list.map(() => ({plate: null, kind: "none"}));
  if(!anc.length) return out;
  if(anc.length === 1){
    // One anchor fixes an offset but not a rate; hold it flat and say so.
    for(let i=0;i<list.length;i++) out[i] = {plate: anc[0][1], kind: i===anc[0][0] ? "anchor" : "extrap"};
    return out;
  }
  for(const [i,p] of anc) out[i] = {plate: p, kind: "anchor"};
  for(let k=0;k<anc.length-1;k++){
    const [i0,p0] = anc[k], [i1,p1] = anc[k+1];
    for(let i=i0+1;i<i1;i++){
      const t = (list[i].order - list[i0].order) / (list[i1].order - list[i0].order);
      out[i] = {plate: at(lv(p0) + t*(lv(p1)-lv(p0))), kind: "interp"};
    }
  }
  const [f,pf] = anc[0], [l,pl] = anc[anc.length-1];
  const rate = (lv(pl) - lv(pf)) / Math.max(list[l].order - list[f].order, 1);
  for(let i=0;i<f;i++)
    out[i] = {plate: clamp(at(lv(pf) + rate*(list[i].order-list[f].order))), kind:"extrap"};
  for(let i=l+1;i<list.length;i++)
    out[i] = {plate: clamp(at(lv(pl) + rate*(list[i].order-list[l].order))), kind:"extrap"};
  return out;
}
const clamp = v => Math.max(0, Math.min(PLATES.length-1, v));

function render(){
  const list = rows();
  const asg = assign(list);
  el("nsec").textContent = list.length;
  el("nanch").textContent = asg.filter(a=>a.kind==="anchor").length;
  el("ninterp").textContent = asg.filter(a=>a.kind==="interp").length;
  el("nextrap").textContent = asg.filter(a=>a.kind==="extrap").length;
  el("strip").innerHTML = list.map((d,i) => {
    const a = asg[i];
    const lbl = a.plate===null ? "-" : (HAS_LEVEL ? String(plateAt(a.plate).level) : plateLabel(plateAt(a.plate).id));
    return `<div class="cell ${a.kind==="anchor"?"anchor":""} ${a.kind==="extrap"?"extrap":""}
                 ${active===d.uid?"active":""}" data-uid="${esc(d.uid)}">
      <img src="${d.img}" loading="lazy" alt="">
      <div class="cap">${d.order}<br><b>${lbl}</b></div></div>`;
  }).join("");
  if(active && !list.some(d=>d.uid===active)) active = null;
  if(!active && list.length) select(list[0].uid, true);
  else if(active) select(active, true);
}

function select(uid, keep){
  active = uid;
  const list = rows(), i = list.findIndex(d=>d.uid===uid);
  const d = list[i], asg = assign(list)[i];
  el("bigSec").src = d.img;
  el("secInfo").innerHTML = `<b>${d.uid}</b>${rcBadge(d)}<br>section ${d.order} &middot; ${i+1} of ${list.length}`
    + `<br>${asg.kind==="anchor"?"<span style='color:#a48bff'>anchor</span>"
        : asg.kind==="interp"?"interpolated"
        : asg.kind==="extrap"?"<span style='color:#d29922'>extrapolated</span>":"no anchors yet"}`;
  const p = anchors[uid] !== undefined ? anchors[uid].at : (asg.plate === null ? 0 : asg.plate);
  el("slider").value = p;
  showPlate(p);
  document.querySelectorAll(".cell").forEach(c =>
    c.classList.toggle("active", c.dataset.uid === uid));
  if(!keep) document.querySelector(`[data-uid="${CSS.escape(uid)}"]`)
    ?.scrollIntoView({inline:"center", block:"nearest"});
}

function showPlate(i){
  // plateAt, not PLATES[i] bare - i can be a migrated bare-integer anchor
  // past the end of a shorter atlas, and this runs from the keyboard and the
  // slider on every move, not only at load.
  const p = plateAt(i);
  el("bigPlate").src = p.missing ? "" : p.img;
  el("plateName").textContent = plateLabel(p.id) || "-";
  el("plateIdx").textContent = (i>=0 && i<PLATES.length) ? `(${i+1} of ${PLATES.length})` : "";
  el("plateRegions").innerHTML = p.missing
    ? "<span class='unlab'>no readable image on this plate</span>"
    : p.regions
      ? esc(p.regions).replace(/\\|/g, " &middot; ")
      : "<span class='unlab'>no region labels on this plate</span>";
}

function onSlide(v){ showPlate(+v); el("live").textContent = plateLabel(plateAt(+v).id); }

function setAnchor(){
  if(!active) return;
  const list = rows(), i = list.findIndex(d=>d.uid===active);
  const p = +el("slider").value;
  // Monotonic: serial sections cannot run backwards through the atlas.
  for(const [j,d] of list.entries()){
    const q = anchors[d.uid] && anchors[d.uid].at;
    if(q === undefined || d.uid === active) continue;
    if(j < i && q > p){ alert(`Section ${list[j].order} is anchored at ${plateLabel(plateAt(q).id)}, which is `
      + `after ${plateLabel(plateAt(p).id)}. Serial sections cannot run backwards.`); return; }
    if(j > i && q < p){ alert(`Section ${list[j].order} is anchored at ${plateLabel(plateAt(q).id)}, which is `
      + `before ${plateLabel(plateAt(p).id)}. Serial sections cannot run backwards.`); return; }
  }
  anchors[active] = {id: plateAt(p).id, at: p}; save(); render();
}
function dropAnchor(){ if(active){ delete anchors[active]; save(); render(); } }
function clearAnimal(){
  const list = rows();
  const n = list.filter(d=>anchors[d.uid]!==undefined).length;
  if(n && !confirm(`Clear ${n} anchor${n>1?"s":""} for ${seriesLabel(el("animal").value)}?`)) return;
  list.forEach(d => delete anchors[d.uid]); save(); render();
}

addEventListener("keydown", e => {
  if(e.ctrlKey || e.metaKey || e.altKey) return;
  const tag = e.target && e.target.tagName;
  if(tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
  if(!active) return;
  const step = e.shiftKey ? 10 : 1;
  if(e.key==="ArrowRight"){ el("slider").value = clamp(+el("slider").value+step); onSlide(el("slider").value); e.preventDefault(); }
  else if(e.key==="ArrowLeft"){ el("slider").value = clamp(+el("slider").value-step); onSlide(el("slider").value); e.preventDefault(); }
  else if(e.key==="a"){ setAnchor(); }
  else if(e.key==="d"){ dropAnchor(); }
});

// Stamped into every exported row: plate ids collide between sets, so a level
// without its set is not identifiable.
const PLATE_SET = __PLATESET__;
function exportCsv(){
  const out = [["scene_uid","animal","section_order","plate_set","plate_id","plate_index","source","regions"]];
  // Per series, as the page interpolates; the animal column is the real animal.
  for(const a of seriesList()){
    const list = DATA.filter(d=>seriesOf(d)===a).sort((x,y)=>x.order-y.order);
    const asg = assign(list);
    list.forEach((d,i) => {
      if(asg[i].plate === null) return;      // animal not curated yet
      const p = plateAt(asg[i].plate);
      out.push([d.uid, d.animal, d.order, PLATE_SET, p.id, asg[i].plate, asg[i].kind, '"'+(p.regions||"")+'"']);
    });
  }
  const b = new Blob([out.map(r=>r.join(",")).join("\\n")], {type:"text/csv"});
  const u = document.createElement("a");
  u.href = URL.createObjectURL(b); u.download = "atlas_levels.csv"; u.click();
}
render();
</script>
"""


def reagent_kinds(config):
    """{scene_uid: kind} for every section that is a reagent control for any marker."""
    acq = config.get("acquisition") or {}
    markers = (CH.marker_names(config)
               if acq.get("layout", CH.LAYOUT_MULTIPLEX) == CH.LAYOUT_MULTIPLEX else ())
    out = {}
    for (uid, _m), entry in RC.manifest_lookup(config, markers).items():
        out.setdefault(uid, entry.get("kind") or "other")
    return out


def reagent_series(config):
    """The scene uids 00 numbered in a reagent-control series (animal + "#rc").

    00 flags a manifest row from config for that row's own marker and numbers it
    in (animal + "#rc") when flagged (00_manifest._series_key), so this asks the
    same question of the same rows: the manifest lookup with no extra markers.
    reformat_index has no marker column, so ls_reagent_controls.series_animal
    (which reads the row's marker) cannot be used on its rows directly.
    """
    return {uid for uid, _m in RC.manifest_lookup(config)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--animal", default=None)
    ap.add_argument("--out", default=CURATOR_HTML, metavar="HTML",
                    help="where to write the page (default: the live curator under "
                         "out_root). tests/run.sh points this at tests/build/ so a "
                         "test run never rewrites the page being curated in")
    args = ap.parse_args()

    if not os.path.exists(INDEX_CSV):
        raise SystemExit(f"{INDEX_CSV} not found - run 04a_reformat.py first")
    with open(INDEX_CSV, newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if r["kind"] == "section"]
    if args.animal:
        rows = [r for r in rows if r["animal"] == args.animal]
    rows.sort(key=lambda r: (r["animal"], int(r["section_order"] or 0)))

    if not os.path.exists(PLATES_CSV):
        raise SystemExit(f"{PLATES_CSV} not found - check atlas_plate_set.dir in config.json")
    with open(PLATES_CSV, newline="", encoding="utf-8") as fh:
        plates = list(csv.DictReader(fh))

    # The kind of reagent control a section is (any marker), or "": a badge on
    # the page, nothing more. From config, never the manifest's display column.
    rc_kind = reagent_kinds(CONFIG)
    # The series each section's level is interpolated along: its animal, or the
    # animal + "#rc" series 00 numbered a reagent control in.
    rc_series = reagent_series(CONFIG)
    data = [{"uid": r["id"], "animal": r["animal"],
             "series": r["animal"] + (RC.RC_SERIES if r["id"] in rc_series else ""),
             "order": int(r["section_order"] or 0),
             "img": f"sections/{r['id']}.png",
             "reagent_control": rc_kind.get(r["id"], "")} for r in rows]
    # Original plate from the configured set, as 04l does - relative to the
    # page, which lives in reformatted/. Ordered through ls_atlas.plate_order,
    # the same numeric-aware rule 04l's plate_rows() uses, so the two curators
    # cannot disagree about which plate is index 4. A plate whose image cannot
    # currently be read KEEPS its slot and carries missing=1 - dropping it (the
    # old `if os.path.exists(...)` filter) is exactly the bug plate_rows() was
    # written to close: one absent PNG renumbered every later plate. Note
    # p.get("regions", "") - plates_final/plates.csv, the set this study uses,
    # has no regions column, so p["regions"] would raise KeyError.
    pl = [{"id": p["plate_id"], "img": f"../atlas/{PLATE_SET}/{p['image_file']}",
           "regions": p.get("regions", ""),
           "missing": 0 if os.path.exists(os.path.join(PLATE_DIR, p["image_file"])) else 1,
           # Real section number where the atlas has one (Wullimann): its
           # sections are unevenly spaced, so position in the list is no
           # measure of level. Salmon plates carry none.
           "level": int(p["section_level"]) if p.get("section_level") else None}
          for p in AT.plate_order(plates)]

    page = IO.fill(PAGE, {"__DATA__": data, "__PLATES__": pl,
                          "__PLATESET__": PLATE_SET, "__STUDY__": STUDY_ID,
                          # Made here once if the study has none: see TOKEN in the page.
                          "__TOKEN__": CU.study_token(OUT_ROOT, create=True)})
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(ICONS.inject_before_style_end(page))

    labelled = sum(1 for p in pl if p["regions"])
    print(f"wrote {args.out}")
    print(f"  {len(data)} sections, {len({d['animal'] for d in data})} animals, {len(pl)} plates")
    print(f"  {labelled} of {len(pl)} plates carry region labels")
    print()
    print("Click a section, drag the plate slider (or use the arrow keys) until the")
    print("red plate behind it matches, then press 'a' to anchor. Everything between")
    print("two anchors interpolates live by section number.")
    print()
    print("Two anchors per animal is the minimum and usually enough - the sections")
    print("were cut serially at uniform thickness, so level is close to linear in")
    print("section number. Add more only where sectioning was uneven.")
    print()
    print("Sections beyond the outermost anchors are extrapolated and shown faded:")
    print("they rest on a weaker assumption than the interpolated ones.")
    print()
    print(f"Only {labelled} plates carry region labels (telencephalon and POA). A section")
    print("assigned outside that range still gets a level, but no regions can be")
    print("propagated to it until the caudal plates are annotated.")
    print()
    print("Export when done, then levels can be carried to the pERK sections through")
    print("the pairing in perk_overrides.csv.")


if __name__ == "__main__":
    main()
