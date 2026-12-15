"""05e  Count check: draw a blind sample of crops and build the page to count them.

Runs after 05c. Per marker it draws `count_check.crops_per_marker` ROI crops
and `count_check.background_crops` background-disc crops, cuts each one out of
the plane 05c segments for that marker at NATIVE pixels, and writes a page on
which a person clicks the centre of every nucleus. 06m later scores the saved
detections against those clicks.

WHAT IS SAMPLED. Boxes from 05a's `roi_boxes_<marker>.csv` that 05c saved
outlines for (a `roi<NN>` key in `detection_outlines/<marker>/<uid>.npz`
whose origin is still the box's), on stained sections only: a reagent control
is left out, as 05b leaves it out (ls_reagent_controls.reagent_order). The
draw is a seeded round-robin over animals first, then over (region,
detected-density tertile) within each animal, for ROI boxes, and over animals
for background discs (ls_count_check.stratified_sample), so a sample smaller
than the number of strata still spans every animal. The
density comes from 05c's roi_nuclei.csv and only stratifies: it is never on
the page. The group key is never read.

THE CROP. A square of `count_check.crop_um` at native pixels, kept one
nucleus diameter from the box edge where the box allows and with its centre
inside the ROI shape (ls_count_check.place_window); a box smaller than that is
cropped to the box. Its 8-bit PNG is the window's own 1-99.8 percentile
stretch (ls_overlay.stretch), 1:1, never resampled.

ONE SAMPLE PER STUDY. `results/qc/count_check_sample.csv` is written once, with
the acceptance criteria and the time in `count_check_sample.json`; a re-run
keeps it (and only cuts crops that are missing) unless --new-sample is given,
and --new-sample refuses while a points export exists unless --force is too.

THE PAGE (`count_check/count_check.html`) carries the crop list and nothing
else about a crop: no detections, no section, no group. Its export is
count_check_points_<annotator>_<DD.MM.YYYY_HH.MM>.csv with the columns
annotator, crop_id, x_px, y_px, crop_done. The clicks are kept in the browser
per study, per sample and per annotator name: a second person who types their
name starts empty, and the export carries only the name in the box.

    python scripts/05e_count_check.py                  # draw (once), crops, page
    python scripts/05e_count_check.py --new-sample     # draw again
    python scripts/05e_count_check.py --page-only      # rebuild the page only
"""

import argparse
import csv
import datetime
import glob
import importlib.util
import json
import os
import random
import sys

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
_spec = importlib.util.spec_from_file_location(
    "_d5", os.path.join(_HERE, "05c_detect_rois.py"))
D5 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(D5)

import ls_config as LC  # noqa: E402
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402,F401
import czi_read as CR  # noqa: E402
import ls_count_check as CC  # noqa: E402
import ls_curation as CU  # noqa: E402
import ls_io as IO  # noqa: E402
import ls_jsonio  # noqa: E402
import ls_naming as NM  # noqa: E402
import ls_overlay as LO  # noqa: E402
import ls_reagent_controls as RC  # noqa: E402
import ls_icons as ICONS  # noqa: E402

G5 = D5.G5
OUT_ROOT = D5.OUT_ROOT
QC_DIR = os.path.join(OUT_ROOT, "results", "qc")
SAMPLE_CSV = os.path.join(QC_DIR, "count_check_sample.csv")
SAMPLE_JSON = os.path.join(QC_DIR, "count_check_sample.json")
CC_DIR = os.path.join(OUT_ROOT, "count_check")
CROP_DIR = os.path.join(CC_DIR, "crops")
PAGE_HTML = os.path.join(CC_DIR, "count_check.html")
EXPORT_DIR = LC.export_dir(CONFIG)
BACKUP_DIR = LC.backup_dir(CONFIG)
POINTS_GLOB = "count_check_points_*.csv"

COLUMNS = ["crop_id", "marker", "scene_uid", "animal", "region", "roi_kind",
           "roi_index", "x0", "y0", "w", "h", "um_per_px", "segmented_on",
           "density_tertile"]

_CC = CONFIG.get("count_check") or {}
CROPS_PER_MARKER = int(_CC.get("crops_per_marker", 36))
BACKGROUND_CROPS = int(_CC.get("background_crops", 4))
CROP_UM = float(_CC.get("crop_um", 120.0))
SEED = int(_CC.get("seed", 1))
_ACCEPT = _CC.get("accept") or {}
CRITERIA = {"recall_min": float(_ACCEPT.get("recall_min", 0.85)),
            "precision_min": float(_ACCEPT.get("precision_min", 0.85)),
            "abs_log_bias_max": float(_ACCEPT.get("abs_log_bias_max", 0.10)),
            # The density slope is reported, not a pass condition (spec).
            "density_slope_ci_excludes_zero": False}
NUC_UM = float(D5.NUC_UM)
STUDY_ID = CU.study_id(OUT_ROOT)


# ---- the sample -------------------------------------------------------------

def nucleus_counts(path=None):
    """{(scene_uid, marker, roi_index): n} from 05c's roi_nuclei.csv; {} without it."""
    path = path or D5.NUCLEI_CSV
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.reader(fh)
        head = next(rd, None) or []
        try:
            iu, im, ir = (head.index(c) for c in ("scene_uid", "marker", "roi_index"))
        except ValueError:
            return out
        for row in rd:
            if len(row) > max(iu, im, ir):
                k = (row[iu], row[im], row[ir])
                out[k] = out.get(k, 0) + 1
    return {(u, m, int(i)): n for (u, m, i), n in out.items() if i.isdigit()}


def outlined(marker, uid):
    """{roi_index: (x0, y0)} for the boxes 05c saved outlines for."""
    path = D5.outline_path(marker, uid)
    if not os.path.exists(path):
        return {}
    out = {}
    with np.load(path) as z:
        for k in z.files:
            if k.startswith("roi") and k.endswith("_origin"):
                bi = k[3:-len("_origin")]
                if bi.isdigit() and f"roi{bi}" in z.files:
                    o = z[k]
                    out[int(bi)] = (int(o[0]), int(o[1]))
    return out


def box_area_um2(b, um_px):
    try:
        a = float(b.get("area_um2") or 0)
    except ValueError:
        a = 0.0
    return a if a > 0 else int(b["czi_w"]) * int(b["czi_h"]) * um_px ** 2


def candidates(marker, counts):
    """([roi candidates], [background candidates]) for one marker, in a fixed
    order; None when the marker has no boxes yet.

    A candidate is a box with saved outlines (origin unchanged) on a stained
    section with geometry. roi_index is 05c's: 1-based over the section's rows
    in file order, background discs included.
    """
    G5.use_marker(marker)
    if not os.path.exists(G5.BOX_CSV):
        print(f"{marker}: no {G5.BOX_CSV} - run 05a_roi_geometry.py first; skipped")
        return None
    geom = {g["scene_uid"]: g for g in G5.load_csv(G5.GEOM_CSV)}
    by_sec = {}
    for b in G5.load_csv(G5.BOX_CSV):
        by_sec.setdefault(b["scene_uid"], []).append(b)
    _controls, stained = RC.reagent_order([u for u in by_sec if u in geom],
                                          D5.reagent_lookup(), marker)
    rois, bgs = [], []
    for uid in sorted(stained, key=NM.natural_key):
        saved = outlined(marker, uid)
        g = geom[uid]
        for bi, b in enumerate(by_sec[uid], 1):
            if b.get("marker", marker) != marker:
                continue
            x0, y0 = int(b["czi_x0"]), int(b["czi_y0"])
            if saved.get(bi) != (x0, y0) or int(b["czi_w"]) < 8 or int(b["czi_h"]) < 8:
                continue
            um_px = float(g.get("native_um_px") or D5.BASE_PX_UM)
            kind = (b.get("roi_kind") or "roi")
            c = {"marker": marker, "scene_uid": uid,
                 "animal": b.get("animal") or NM.subject_of(uid),
                 "region": b.get("region", ""), "roi_kind": kind, "roi_index": bi,
                 "box": b, "geom": g, "um_px": um_px,
                 "density": counts.get((uid, marker, bi), 0) / box_area_um2(b, um_px)}
            (bgs if kind == "background" else rois).append(c)
    tert = CC.density_tertile([c["density"] for c in rois]) if rois else []
    for c, t in zip(rois, tert):
        c["tertile"] = t
    for c in bgs:
        c["tertile"] = ""
    return rois, bgs


def window_for(c):
    """(x0, y0, w, h): the crop window of candidate `c`, in CZI px."""
    g, b, um_px = c["geom"], c["box"], c["um_px"]
    M = np.array([[float(g["m00"]), float(g["m01"]), float(g["m02"])],
                  [float(g["m10"]), float(g["m11"]), float(g["m12"])]])
    Minv = G5.invert_affine(M)
    inside = D5.roi_inside(b)

    def in_roi(x, y):
        gx, gy = G5.apply_affine(Minv, x, y)
        return bool(inside(float(gx), float(gy)))

    side = int(round(CROP_UM / um_px))
    margin = int(round(NUC_UM / um_px))
    return CC.place_window(b, side, margin, in_roi)


def draw(markers, counts):
    """The sample rows, every marker, crop ids numbered per marker."""
    rows = []
    for m in markers:
        got = candidates(m, counts)
        if got is None:
            continue
        rois, bgs = got
        picks = (CC.stratified_sample(rois, CROPS_PER_MARKER,
                                      ("animal", "region", "tertile"), SEED)
                 + CC.stratified_sample(bgs, BACKGROUND_CROPS, ("animal",), SEED))
        seg_on = D5.segment_plane_for(m)
        for n, c in enumerate(picks, 1):
            x0, y0, w, h = window_for(c)
            rows.append({"crop_id": f"cc_{m}_{n:03d}", "marker": m,
                         "scene_uid": c["scene_uid"], "animal": c["animal"],
                         "region": c["region"], "roi_kind": c["roi_kind"],
                         "roi_index": c["roi_index"], "x0": x0, "y0": y0, "w": w, "h": h,
                         "um_per_px": c["um_px"], "segmented_on": seg_on,
                         "density_tertile": c["tertile"]})
        print(f"{m}: {sum(1 for c in picks if c['roi_kind'] != 'background')} ROI crops "
              f"of {len(rois)} boxes with outlines, "
              f"{sum(1 for c in picks if c['roi_kind'] == 'background')} background "
              f"crops of {len(bgs)}")
    return rows


def read_sample():
    if not os.path.exists(SAMPLE_CSV):
        return []
    with open(SAMPLE_CSV, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def read_meta():
    try:
        with open(SAMPLE_JSON, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def annotation_files():
    """Every points export on disk: beside the page, in the export folder (flat
    and one stamped folder deep) and in the backup folder."""
    found = []
    for root in (CC_DIR, EXPORT_DIR, BACKUP_DIR):
        if root:
            found += (glob.glob(os.path.join(root, POINTS_GLOB))
                      + glob.glob(os.path.join(root, "*", POINTS_GLOB)))
    return sorted(set(found))


# ---- crops -----------------------------------------------------------------

def plane_for(marker):
    return D5.plane_index_for(marker) if D5._segments_own(marker) else D5.NUCLEAR_C


def to_uint8(raw):
    """The window's own 1-99.8 percentile stretch, 1:1 pixels."""
    lo, hi = LO.stretch(raw)
    return LO.grey(raw, lo, hi)


def read_windows(rows, on_missing_geom):
    """Yield (label, unit) per (marker, section) of `rows`; `unit()` opens the CZI
    once and returns [(crop_id, float32 window)] off the plane 05c segments for the
    marker. The caller runs it under D5.per_section and decides what to do with the
    arrays. A section with no geometry any more goes to
    `on_missing_geom(uid, marker, rows_of_that_section)` and is skipped."""
    from pylibCZIrw import czi as pyczi
    by_sec, geoms = {}, {}
    for r in rows:
        by_sec.setdefault((r["marker"], r["scene_uid"]), []).append(r)
    for (marker, uid), rs in sorted(by_sec.items()):
        if marker not in geoms:
            G5.use_marker(marker)
            geoms[marker] = ({g["scene_uid"]: g for g in G5.load_csv(G5.GEOM_CSV)}
                             if os.path.exists(G5.GEOM_CSV) else {})
        g = geoms[marker].get(uid)
        if g is None:
            on_missing_geom(uid, marker, rs)
            continue
        path = os.path.join(CONFIG["source_dir"], g["czi_file"])
        plane = plane_for(marker)

        def unit(rs=rs, g=g, path=path, plane=plane):
            got = []
            with CR.open_czi(path, int(float(g.get("scene_w") or 0)) or None,
                             pyczi=pyczi) as doc:
                for r in rs:
                    x0, y0, w, h = (int(r[k]) for k in ("x0", "y0", "w", "h"))
                    raw = CR.read_plane(doc, D5._Rect(x0, y0, w, h), plane,
                                        scene=int(g["scene_index"])).astype(np.float32)
                    if raw.shape != (h, w):
                        raise CR.ReadError(f"{r['crop_id']}: read {raw.shape}, "
                                           f"expected {(h, w)}")
                    got.append((r["crop_id"], raw))
            return got

        yield f"{uid} ({g['czi_file']})", unit


def write_crops(rows, redo=False):
    """Cut the PNG of every sample row that has none (all of them with `redo`)."""
    os.makedirs(CROP_DIR, exist_ok=True)
    todo = [r for r in rows
            if redo or not os.path.exists(os.path.join(CROP_DIR, r["crop_id"] + ".png"))]
    missing = set()

    def gone(uid, marker, rs):
        missing.update(r["crop_id"] for r in rs)
        print(f"!! {uid} ({marker}) has no geometry any more (05a re-run?); "
              f"{len(rs)} crop(s) not cut: " + ", ".join(r["crop_id"] for r in rs))

    for label, unit in read_windows(todo, gone):
        for crop_id, raw in D5.per_section(unit, label=label):
            IO.save_image(to_uint8(raw), os.path.join(CROP_DIR, crop_id + ".png"),
                          format="PNG")
    return len([r for r in todo if r["crop_id"] not in missing])


# ---- the page ----------------------------------------------------------------

def page_data(rows):
    """What the page may know about a crop: its id, marker, size and scale.
    Shuffled by the seed, so the background crops are not the last few."""
    data = [{"id": r["crop_id"], "marker": r["marker"], "w": int(r["w"]), "h": int(r["h"]),
             "um": float(r["um_per_px"]), "img": "crops/" + r["crop_id"] + ".png"}
            for r in rows]
    random.Random(SEED).shuffle(data)
    return data


def write_page(rows, out, created):
    page = IO.fill(PAGE, {"__DATA__": page_data(rows), "__STUDY__": STUDY_ID,
                          "__TOKEN__": CU.study_token(OUT_ROOT, create=True),
                          "__SAMPLE__": created or ""})
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(ICONS.inject_before_style_end(page))


PAGE = """<!doctype html>
<meta charset="utf-8"><title>Count check</title>
<style>
:root{--bg:#14161a;--fg:#e8e8ea;--dim:#9aa0a8;--line:#2a2f37;--accent:#4da3ff;
      --ok:#3fb950;--warn:#d29922;--pt:#ff4fd8}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 system-ui,sans-serif}
header{position:sticky;top:0;z-index:9;background:var(--bg);border-bottom:1px solid var(--line);
       padding:10px 16px;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
h1{font-size:15px;margin:0;font-weight:600}.grow{flex:1}
button,input,select{background:#1c2027;color:var(--fg);border:1px solid var(--line);
       border-radius:7px;padding:6px 10px;font:inherit}
button{cursor:pointer}button:hover{border-color:var(--accent)}
button.primary{background:var(--accent);border-color:var(--accent);color:#04121f;font-weight:600}
label{color:var(--dim)}
#rule{padding:8px 16px;color:var(--dim);border-bottom:1px solid var(--line)}
#rule b{color:var(--fg)}
#need{display:none;color:var(--warn);font-weight:600}
#view{padding:14px;overflow:auto;max-height:calc(100vh - 150px)}
/* outline, not border: a border inside box-sizing:border-box shrinks the
   bitmap and shifts every click by its width */
#crop{image-rendering:pixelated;image-rendering:crisp-edges;cursor:crosshair;
      border:0;outline:1px solid var(--line);background:#000}
#info{color:var(--dim)}
#prog b{color:var(--ok)}
footer{padding:8px 16px;color:var(--dim);font-size:12px}
kbd{border:1px solid var(--line);border-radius:4px;padding:0 4px}
</style>
<header>
  <h1>Count check</h1>
  <label>Your name <input id="annotator" size="12" placeholder="required"></label>
  <span id="need">Enter your name before clicking.</span>
  <button id="prev" data-ic="chevron_left">Previous</button>
  <span id="info"></span>
  <button id="next" data-ic="chevron_right">Next</button>
  <label><input type="checkbox" id="done"> done</label>
  <label>Zoom <input type="range" id="zoom" min="1" max="8" step="1" value="4"></label>
  <label>Brightness <input type="range" id="bright" min="0.2" max="3" step="0.05" value="1"></label>
  <label>Contrast <input type="range" id="contrast" min="0.2" max="3" step="0.05" value="1"></label>
  <span class="grow"></span>
  <span id="prog"></span>
  <button id="export" class="primary" data-ic="download">Export</button>
</header>
<div id="rule"><b>Click the centre of every nucleus whose centre lies inside the frame.
Include dim nuclei. Skip debris.</b> Click a point again to remove it.</div>
<div id="view"><canvas id="crop" width="1" height="1"></canvas></div>
<footer>
  <kbd>&larr;</kbd> <kbd>&rarr;</kbd> previous / next crop &middot; <kbd>z</kbd> undo &middot;
  <kbd>d</kbd> done &middot; brightness and contrast change the display only &middot;
  your clicks save as you go; Export hands them on
</footer>
<script>
const DATA = __DATA__;      // [{id, marker, w, h, um, img}]
const KEY = "ls_count_check_v1";
// Filed per study inside the one key the app mirrors (app/state.py KEYS), and
// per sample inside that: a new sample reuses crop ids, and clicks made on the
// old crops must not land on the new ones. TOKEN is the study's own mark,
// which moves with its folder (scripts/ls_curation.py), so a moved study finds
// its clicks under the old folder.
const STUDY = __STUDY__;
const TOKEN = __TOKEN__;
const SAMPLE = __SAMPLE__;
const el = id => document.getElementById(id);

const newState = () => ({annotator: "", points: {}, done: {}, history: [], by: {}});
const nameKey = n => String(n || "").trim();
const hasWork = w => !!w && (Object.keys(w.points || {}).some(k => (w.points[k] || []).length)
                             || Object.keys(w.done || {}).some(k => w.done[k]));

// Each annotator's points and done marks are filed under their own name. A
// new name starts empty; going back to a name restores that person's work;
// nothing moves from one name to another.
function useAnnotator(st, name){
  st.by = st.by || {};
  const was = nameKey(st.annotator);
  if(was) st.by[was] = {points: st.points, done: st.done};
  st.annotator = name;
  const k = nameKey(name);
  const mine = (k && st.by[k]) || {points: {}, done: {}};
  st.points = mine.points || {};
  st.done = mine.done || {};
  st.history = [];
  return st;
}

// The name box was committed (Enter, or the box lost focus): switch to the
// trimmed name. Case still counts. Not called per keystroke, so half a name
// never opens an entry of its own.
function commitAnnotator(st, raw){
  const name = nameKey(raw);
  if(name !== nameKey(st.annotator) || name !== st.annotator) useAnnotator(st, name);
  return st;
}

// What is stored for this study and sample: the name in the box, and each
// annotator's own work (empty entries left out).
function toStored(st){
  const by = {};
  for(const [k, w] of Object.entries(st.by || {})) if(hasWork(w)) by[k] = w;
  const k = nameKey(st.annotator);
  if(k && hasWork({points: st.points, done: st.done})) by[k] = {points: st.points, done: st.done};
  else if(k) delete by[k];
  return {annotator: st.annotator, by};
}

// The state a stored entry opens as. An entry saved before per-annotator
// filing ({annotator, points, done}) is that annotator's work.
function fromStored(entry){
  const st = newState();
  if(!entry) return st;
  const by = {};
  for(const [k, w] of Object.entries(entry.by || {}))
    by[k] = {points: (w && w.points) || {}, done: (w && w.done) || {}};
  if(!entry.by && (entry.points || entry.done)){
    const k = nameKey(entry.annotator);
    if(k) by[k] = {points: entry.points || {}, done: entry.done || {}};
  }
  st.by = by;
  return useAnnotator(st, entry.annotator || "");
}

// Crop pixel under a click: the offset into the canvas's content box (its
// clientLeft/clientTop, a border if one is ever set, taken off) over the zoom.
function clickToCrop(clientX, clientY, rect, clientLeft, clientTop, zoom){
  return {x: (clientX - rect.left - (clientLeft || 0)) / zoom,
          y: (clientY - rect.top - (clientTop || 0)) / zoom};
}

function addPoint(st, id, x, y){
  (st.points[id] = st.points[id] || []).push([x, y]);
  st.history.push({op: "add", id});
}

// The point nearest (x, y) within r crop pixels goes; false when there is none.
function removeNear(st, id, x, y, r){
  const pts = st.points[id] || [];
  let best = -1, bd = r * r;
  pts.forEach((p, i) => {
    const d = (p[0] - x) ** 2 + (p[1] - y) ** 2;
    if(d <= bd){ bd = d; best = i; }
  });
  if(best < 0) return false;
  const p = pts.splice(best, 1)[0];
  st.history.push({op: "remove", id, p, i: best});
  return true;
}

function setDone(st, id, v){
  st.history.push({op: "done", id, was: !!st.done[id]});
  if(v) st.done[id] = true; else delete st.done[id];
}

function undo(st){
  const h = st.history.pop();
  if(!h) return false;
  if(h.op === "add") (st.points[h.id] || []).pop();
  else if(h.op === "remove") (st.points[h.id] = st.points[h.id] || []).splice(h.i, 0, h.p);
  else if(h.op === "done"){ if(h.was) st.done[h.id] = true; else delete st.done[h.id]; }
  return true;
}

function progress(st){
  const done = Object.keys(st.done).filter(k => st.done[k]).length;
  return {done, total: DATA.length, text: `${done} / ${DATA.length} crops done`};
}

const csvCell = v => {
  const s = String(v == null ? "" : v);
  return /[",\\n\\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
};
const num = v => String(Math.round(v * 100) / 100);

// One row per point; a crop marked done with no points writes one row with
// empty x and y, so "counted, nothing there" is not lost.
function toCsv(st){
  const order = Object.fromEntries(DATA.map((d, i) => [d.id, i]));
  const ids = [...new Set([...Object.keys(st.points).filter(k => (st.points[k] || []).length),
                           ...Object.keys(st.done).filter(k => st.done[k])])];
  ids.sort((a, b) => ((a in order ? order[a] : 1e9) - (b in order ? order[b] : 1e9))
                     || (a < b ? -1 : a > b ? 1 : 0));
  const out = [["annotator", "crop_id", "x_px", "y_px", "crop_done"].join(",")];
  const who = csvCell(st.annotator);
  for(const id of ids){
    const done = st.done[id] ? 1 : 0;
    const pts = st.points[id] || [];
    if(!pts.length) out.push([who, csvCell(id), "", "", done].join(","));
    for(const p of pts) out.push([who, csvCell(id), num(p[0]), num(p[1]), done].join(","));
  }
  return out.join("\\n") + "\\n";
}

const pad = n => String(n).padStart(2, "0");
function exportName(st){
  const d = new Date();
  const stamp = `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}_`
              + `${pad(d.getHours())}.${pad(d.getMinutes())}`;
  const who = String(st.annotator || "").trim().replace(/[^A-Za-z0-9-]+/g, "-")
              .replace(/^-+|-+$/g, "") || "anon";
  return `count_check_points_${who}_${stamp}.csv`;
}

// {store, mine}: the whole value of KEY, and this study's state for this sample
// (null when it has none). Another study's entries are carried through
// untouched. A value that does not parse stops the page rather than being
// read as empty and saved over.
function openStore(raw){
  const v = JSON.parse(raw || "{}") || {};
  const store = {_studies: (v._studies && typeof v._studies === "object") ? v._studies : {},
                 _tokens: (v._tokens && typeof v._tokens === "object") ? v._tokens : {}};
  let mine = (store._studies[STUDY] || {})[SAMPLE] || null;
  if(!mine && !(STUDY in store._studies)){
    const marked = Object.keys(store._studies).filter(k => k !== STUDY
      && store._tokens[k] === TOKEN && (store._studies[k] || {})[SAMPLE]);
    if(marked.length === 1) mine = JSON.parse(JSON.stringify(store._studies[marked[0]][SAMPLE]));
  }
  return {store, mine};
}

const OPENED = openStore(localStorage.getItem(KEY));
const state = fromStored(OPENED.mine);
let cur = 0, zoom = 4, img = null;

function save(){
  const now = openStore(localStorage.getItem(KEY)).store;
  const mine = now._studies[STUDY] = now._studies[STUDY] || {};
  mine[SAMPLE] = toStored(state);
  now._tokens[STUDY] = TOKEN;
  localStorage.setItem(KEY, JSON.stringify(now));
}

function scaleBarUm(um){
  for(const s of [5, 10, 20, 50, 100]) if(s / um * zoom >= 60) return s;
  return 100;
}

function draw(){
  const c = DATA[cur];
  const cv = el("crop");
  if(!c){ el("info").textContent = "No crops in this sample"; return; }
  cv.width = c.w * zoom; cv.height = c.h * zoom;
  cv.style.width = cv.width + "px"; cv.style.height = cv.height + "px";
  const ctx = cv.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  if(img && img._for === c.id){
    ctx.filter = `brightness(${el("bright").value}) contrast(${el("contrast").value})`;
    ctx.drawImage(img, 0, 0, cv.width, cv.height);
    ctx.filter = "none";
  }
  ctx.lineWidth = 2;
  for(const p of state.points[c.id] || []){
    ctx.strokeStyle = "#ff4fd8";
    ctx.beginPath(); ctx.arc(p[0] * zoom, p[1] * zoom, 4, 0, 2 * Math.PI); ctx.stroke();
  }
  const bar = scaleBarUm(c.um), len = bar / c.um * zoom;
  ctx.fillStyle = "#000"; ctx.fillRect(8, cv.height - 22, len + 4, 10);
  ctx.fillStyle = "#fff"; ctx.fillRect(10, cv.height - 20, len, 6);
  ctx.font = "12px system-ui"; ctx.fillText(`${bar} \\u00b5m`, 10, cv.height - 26);
}

function render(){
  const c = DATA[cur];
  el("annotator").value = state.annotator;
  el("zoom").value = zoom;
  el("info").textContent = c ? `Crop ${cur + 1} of ${DATA.length} (${c.marker})` : "No crops";
  el("done").checked = !!(c && state.done[c.id]);
  el("prog").innerHTML = `<b>${progress(state).text}</b>`;
  if(c && (!img || img._for !== c.id)){
    img = new Image();
    img._for = c.id;
    img.onload = draw;
    img.src = c.img;
  }
  draw();
}

const go = d => { if(!DATA.length) return; cur = (cur + d + DATA.length) % DATA.length; render(); };
const needName = () => {
  const ok = !!String(state.annotator || "").trim();
  el("need").style.display = ok ? "none" : "inline";
  if(!ok) el("annotator").focus();
  return ok;
};

el("annotator").addEventListener("change", e => {
  commitAnnotator(state, e.target.value); needName(); save(); render();
});
el("prev").addEventListener("click", () => go(-1));
el("next").addEventListener("click", () => go(1));
el("zoom").addEventListener("input", e => { zoom = +e.target.value || 1; render(); });
el("bright").addEventListener("input", draw);
el("contrast").addEventListener("input", draw);
el("done").addEventListener("change", e => {
  const c = DATA[cur]; if(!c) return;
  if(!needName()){ e.target.checked = false; return; }
  setDone(state, c.id, e.target.checked); save(); render();
});
el("crop").addEventListener("click", e => {
  const c = DATA[cur]; if(!c || !needName()) return;
  const cv = el("crop");
  const {x, y} = clickToCrop(e.clientX, e.clientY, cv.getBoundingClientRect(),
                             cv.clientLeft, cv.clientTop, zoom);
  if(x < 0 || y < 0 || x >= c.w || y >= c.h) return;
  if(!removeNear(state, c.id, x, y, Math.max(1.5, 6 / zoom))) addPoint(state, c.id, x, y);
  save(); render();
});
el("export").addEventListener("click", () => {
  if(!needName()) return;
  const b = new Blob([toCsv(state)], {type: "text/csv"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(b); a.download = exportName(state); a.click();
});
addEventListener("keydown", e => {
  const t = e.target && e.target.tagName;
  if(t === "INPUT" || t === "SELECT" || t === "TEXTAREA" || e.ctrlKey || e.metaKey || e.altKey)
    return;
  if(e.key === "ArrowLeft"){ go(-1); e.preventDefault && e.preventDefault(); }
  else if(e.key === "ArrowRight"){ go(1); e.preventDefault && e.preventDefault(); }
  else if(e.key === "z" || e.key === "Z"){ if(undo(state)){ save(); render(); } }
  else if(e.key === "d" || e.key === "D"){
    const c = DATA[cur]; if(c && needName()){ setDone(state, c.id, !state.done[c.id]); save(); render(); }
  }
});
render();
</script>
"""


# ---- main ------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--new-sample", action="store_true",
                    help="draw the sample again (refused while a points export exists)")
    ap.add_argument("--force", action="store_true",
                    help="with --new-sample: draw again even though points were exported")
    ap.add_argument("--page-only", action="store_true",
                    help="rebuild the page from the sample on disk; read no slide")
    ap.add_argument("--out", default=PAGE_HTML, metavar="HTML",
                    help="where to write the page (default: count_check/count_check.html "
                         "under out_root). tests/run.sh points this at tests/build/")
    args = ap.parse_args()

    if args.page_only:
        rows = read_sample()
        write_page(rows, args.out, read_meta().get("created", ""))
        print(f"wrote {args.out} ({len(rows)} crops)")
        return 0

    have = os.path.exists(SAMPLE_CSV)
    if have and args.new_sample:
        found = annotation_files()
        if found and not args.force:
            print("!! not drawing a new sample: points have already been exported for "
                  "this one, and a new sample reuses its crop ids:")
            for p in found:
                print("   " + p)
            print("   Score them first (06m), or pass --force to draw again anyway.")
            return 2

    redo = False
    if not have or args.new_sample:
        markers = list(G5.MARKERS)
        rows = draw(markers, nucleus_counts())
        if not rows:
            print("nothing to sample: no box with saved outlines on a stained section "
                  "(run 05c first)")
            return 1
        os.makedirs(QC_DIR, exist_ok=True)
        IO.atomic_write_csv(SAMPLE_CSV, rows, COLUMNS)
        created = datetime.datetime.now().isoformat(timespec="seconds")
        ls_jsonio.write_json_atomic(SAMPLE_JSON, {
            "created": created, "criteria": CRITERIA, "seed": SEED,
            "crop_um": CROP_UM, "nucleus_diameter_um": NUC_UM})
        for p in glob.glob(os.path.join(CROP_DIR, "cc_*.png")):
            os.remove(p)
        redo = True
        print(f"wrote {SAMPLE_CSV} ({len(rows)} crops)")
    else:
        rows = read_sample()
        print(f"keeping the sample in {SAMPLE_CSV} ({len(rows)} crops); "
              f"--new-sample draws again")

    n = write_crops(rows, redo=redo)
    print(f"cut {n} crop(s) into {CROP_DIR}")
    write_page(rows, args.out, read_meta().get("created", ""))
    print(f"wrote {args.out}")
    print("Open it in Curate > Count check, enter your name, and click the centre of "
          "every nucleus in each crop. Export when done; 06m scores the detections "
          "against your points.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
