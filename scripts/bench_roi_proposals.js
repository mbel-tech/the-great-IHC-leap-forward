#!/usr/bin/env node
// How close are the curator's atlas proposals to the regions a person drew -
// and how close is a person to themselves?
//
// A local check, not a stage and not run by CI: it needs a real study with
// hand-drawn regions and tissue outlines (Prepare's Tissue outlines step).
// It reads; it writes nothing but the table asked for with --out.
//
// Two comparisons, scored the same way so they can be set side by side:
//
//   proposal against hand   For every section with drawn regions it takes the
//       study's own curator page (reformatted/roi_curator.html, so the plates
//       and silhouettes are the study's), computes the proposals that section
//       would get with its drawn regions taken away, and scores each against
//       the drawn region with the same name and part.
//   hand against hand       The curator's Repeat check keeps each second
//       drawing with its results (curation/ls_roi_curator_v1_repeat.json).
//       Each is scored against the first drawing, which is the curation.
//
// The scores:
//   dice        overlap, 0 to 1 (1 = the same shape)
//   edge        mean distance between the two edges, and the largest gap; in
//               micrometres when the section's scale is known (05a has run and
//               the page was built since), else in picture pixels
//   area ratio  the other outline's area over the hand outline's
//   nuclei kept of the nuclei counted in the hand region (results/roi_nuclei.csv),
//               the share the other outline also holds. ONE-SIDED: nuclei are
//               only ever detected inside drawn regions, so what the other
//               outline would ADD beyond the hand region is not known.
//
// A drawn region that began as an accepted proposal says nothing about
// proposals against hand work, so it is left out unless --include-accepted.
//
// The verdict per region is fixed here, before any result is seen: proposals
// are "within your own spread" when their median edge distance is no larger
// than the 75th percentile of hand against hand, and they lose no more nuclei
// (median) than a second hand drawing does.
//
// Nothing here reads a treatment group, and no score is split by animal.
//
// Usage: node scripts/bench_roi_proposals.js <out_root>
//          [--study KEY] [--limit N]
//          [--sections FILE]    only these sections (one scene uid per line)
//          [--damaged FILE]     these sections are damaged (one uid per line);
//                               without it sections are split by whether the
//                               tissue outline is in one piece or several
//          [--include-accepted] also score regions that began as a proposal
//          [--out FILE.csv]     write every scored pair as a table
//
// The page is run under the test suites' stub DOM (tests/harness.js).

const fs = require("fs");
const path = require("path");

// ---- the sums, apart from any study (tests/bench_roi_proposals.test.js) -----

/** Is (x, y) inside the flat ring v? Even-odd, the rule 05c counts by. */
function inRing(x, y, v){
  let c = false;
  for(let i = 0, j = v.length - 2; i < v.length; j = i, i += 2){
    const xi = v[i], yi = v[i+1], xj = v[j], yj = v[j+1];
    if((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) c = !c;
  }
  return c;
}
/** Of the points inside `hand`, how many `other` also holds: {n, kept}. */
function nucleiKept(hand, other, pts){
  let n = 0, kept = 0;
  for(const [x, y] of pts || []){
    if(!inRing(x, y, hand)) continue;
    n++;
    if(inRing(x, y, other)) kept++;
  }
  return {n, kept};
}
/** A nucleus as 05c stores it (an index on the section grid) -> picture pixels
 *  of the frame an outline was drawn on. Half a pixel in: the curator's first
 *  pixel spans 0..1 (05a's CURATOR_PX_OFFSET). */
function nucleusToFrame(gx, gy, frame, grid){
  const k = frame / grid;
  return [(gx + 0.5) * k, (gy + 0.5) * k];
}
function quantile(a, q){
  const b = (a || []).filter(Number.isFinite).sort((x, y) => x - y);
  if(!b.length) return null;
  const p = (b.length - 1) * q, lo = Math.floor(p), hi = Math.ceil(p);
  return b[lo] + (b[hi] - b[lo]) * (p - lo);
}
function labelOf(uid, damaged, pieces){
  if(damaged) return damaged.has(uid) ? "damaged" : "intact";
  return pieces > 1 ? "pieces" : "one piece";
}
/** The rule, for one region: rows of {edge, lost} (lost = % of the hand
 *  region's nuclei the other outline misses, null when none are known). */
function verdict(prop, hand){
  const he = hand.map(r => r.edge).filter(Number.isFinite);
  const pe = prop.map(r => r.edge).filter(Number.isFinite);
  if(!he.length || !pe.length) return "no repeat drawings to compare with";
  const edgeOk = quantile(pe, 0.5) <= quantile(he, 0.75);
  const hl = hand.map(r => r.lost).filter(Number.isFinite);
  const pl = prop.map(r => r.lost).filter(Number.isFinite);
  const lostOk = !(hl.length && pl.length) || quantile(pl, 0.5) <= quantile(hl, 0.5);
  return edgeOk && lostOk ? "within your own spread" : "outside your own spread";
}
function parseList(text){
  return new Set(String(text).split(/\r?\n/).map(l => l.trim()).filter(l => l && !l.startsWith("#")));
}
/** One CSV line -> its fields ("" doubles a quote inside a quoted field). */
function csvLine(line){
  const out = [];
  let cur = "", q = false;
  for(let i = 0; i < line.length; i++){
    const ch = line[i];
    if(q){
      if(ch === '"'){ if(line[i+1] === '"'){ cur += '"'; i++; } else q = false; }
      else cur += ch;
    } else if(ch === '"') q = true;
    else if(ch === ","){ out.push(cur); cur = ""; }
    else cur += ch;
  }
  out.push(cur);
  return out;
}
/** results/roi_nuclei.csv -> {scene_uid: [[sec_x, sec_y], ...]} for the wanted
 *  sections: the nuclei that are counted (not on an artifact, not off the
 *  tissue, not a background disc's). Read a block at a time - the table of a
 *  whole study does not fit in one string. null when there is no table. */
function readNuclei(file, want){
  if(!fs.existsSync(file)) return null;
  const fd = fs.openSync(file, "r");
  const buf = Buffer.alloc(1 << 20);
  const out = {};
  let rest = "", col = null, got;
  const take = line => {
    if(!line) return;
    const f = csvLine(line);
    if(!col){
      col = Object.fromEntries(f.map((h, i) => [h.trim(), i]));
      for(const need of ["scene_uid", "sec_x", "sec_y"])
        if(!(need in col)) throw new Error(`${file} has no ${need} column`);
      return;
    }
    const uid = f[col.scene_uid];
    if(!want.has(uid)) return;
    if("roi_kind" in col && f[col.roi_kind] === "background") return;
    if("artifact" in col && +f[col.artifact] === 1) return;
    if("off_tissue" in col && +f[col.off_tissue] === 1) return;
    const x = parseFloat(f[col.sec_x]), y = parseFloat(f[col.sec_y]);
    if(Number.isFinite(x) && Number.isFinite(y)) (out[uid] = out[uid] || []).push([x, y]);
  };
  try {
    while((got = fs.readSync(fd, buf, 0, buf.length, null)) > 0){
      const lines = (rest + buf.toString("utf8", 0, got)).split("\n");
      rest = lines.pop();
      for(const l of lines) take(l.replace(/\r$/, ""));
    }
    take(rest.replace(/\r$/, ""));
  } finally { fs.closeSync(fd); }
  return out;
}

module.exports = {inRing, nucleiKept, nucleusToFrame, quantile, labelOf, verdict,
                  parseList, csvLine, readNuclei};

// ---- the check itself ----------------------------------------------------------

function main(){
  const args = process.argv.slice(2);
  const VALUED = ["--limit", "--study", "--sections", "--damaged", "--out"];
  const opt = k => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : null; };
  const root = args.find((a, i) => !a.startsWith("--") && !VALUED.includes(args[i - 1]));
  const stop = msg => { console.error(msg); process.exit(2); };
  if(!root) stop("usage: node scripts/bench_roi_proposals.js <out_root> [--study KEY] [--limit N]\n"
               + "         [--sections FILE] [--damaged FILE] [--include-accepted] [--out FILE.csv]");
  const limit = +(opt("--limit") || 0) || Infinity;
  const pagePath = path.join(root, "reformatted", "roi_curator.html");
  const curPath = path.join(root, "curation", "ls_roi_curator_v1.json");
  const repPath = path.join(root, "curation", "ls_roi_curator_v1_repeat.json");
  const outDir = path.join(root, "outlines", "auto");
  for(const p of [pagePath, curPath]) if(!fs.existsSync(p)) stop("missing " + p);
  const listFile = k => {
    const f = opt(k);
    if(!f) return null;
    if(!fs.existsSync(f)) stop("missing " + f);
    return parseList(fs.readFileSync(f, "utf8"));
  };
  const only = listFile("--sections"), damaged = listFile("--damaged");
  const withAccepted = args.includes("--include-accepted");

  const { env } = require(path.join(__dirname, "..", "tests", "harness.js"));
  const html = fs.readFileSync(pagePath, "utf8");
  const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
  let js = scripts.reduce((a, b) => (b.length > a.length ? b : a), "");
  if(!/function polyEdgeDist\(/.test(js))
    stop("this study's curator page was built by an older version: press Build page, then run this again");
  js = js.replace(/\nrender\(\);\s*$/, "\n");
  js += `\nglobalThis._B={S, PLATES, D_BY, SEC_GRID, select, proposalsFor, polyIou, polyCompare,
    outlineSetAuto, AUTO_OUTLINE,
    set SEL(v){SEL=v}, set proposalsOn(v){proposalsOn=v}, set propsEnabled(v){propsEnabled=v},
    set active(v){active=v}};`;
  (0, eval)(js);
  const X = globalThis._B;

  const studyOf = (file) => {
    const all = JSON.parse(fs.readFileSync(file, "utf8"));
    const studies = all._studies || {};
    const key = opt("--study") || Object.keys(studies)[0];
    return (key && studies[key]) || all;
  };
  const S = studyOf(curPath);
  X.SEL = null;
  // Switched on here whatever the study's own setting: proposals can be measured
  // before anyone is shown one. Only this run's copy of the page is touched.
  X.propsEnabled = true;
  X.proposalsOn = true;

  // Micrometres per picture pixel of a section, from its own area factor.
  const umOf = (uid, frame) => {
    const d = X.D_BY[uid];
    return d && d.aq > 0 && frame > 0 ? Math.sqrt(d.aq) * X.SEC_GRID / frame : null;
  };
  const dice = (a, b) => { const j = X.polyIou(a, b); return j > 0 ? 2 * j / (1 + j) : 0; };
  const samePart = (q, p) => q.region === p.region && (q.part || 1) === (p.part || 1);

  // ---- gather the pairs: [what, uid, region, part, hand ring, other ring, frame]
  const pairs = [];
  let nSec = 0, noOutline = 0, noProposal = 0, accepted = 0;
  const pieces = {};
  for(const [uid, rec] of Object.entries(S)){
    if(nSec >= limit) break;
    if(uid.startsWith("_") || !rec || !Array.isArray(rec.polys) || !rec.polys.length) continue;
    if(only && !only.has(uid)) continue;
    const f = path.join(outDir, uid + ".json");
    if(!fs.existsSync(f)){ noOutline++; continue; }
    nSec++;
    const frame = rec.frame || 768;
    env.imgSize = () => frame;
    const hand = rec.polys;
    const outline = JSON.parse(fs.readFileSync(f, "utf8"));
    pieces[uid] = (outline.rings || []).filter(r => r && r.length >= 3).length;
    X.S[uid] = Object.assign(JSON.parse(JSON.stringify(rec)), {polys: []});
    X.select(uid, true); X.active = uid;
    X.outlineSetAuto(uid, outline);
    const L = X.proposalsFor(uid);
    if(!L.length) noProposal++;
    for(const p of L){
      const h = hand.find(q => samePart(q, p));
      if(!h) continue;
      if(h.src && !withAccepted){ accepted++; continue; }
      pairs.push({what: "proposal", uid, region: p.region, part: p.part || "", hand: h.v, other: p.v,
                  frame, src: p.src || "", score: p.score});
    }
  }
  let repeats = 0, repeatsOld = 0;
  if(fs.existsSync(repPath)){
    const R = studyOf(repPath);
    for(const run of (R && R.runs) || []) for(const p of run.pairs || []){
      if(!p.uid || !Array.isArray(p.v)){ repeatsOld++; continue; }
      if(only && !only.has(p.uid)) continue;
      const rec = S[p.uid];
      const h = rec && (rec.polys || []).find(q => samePart(q, p));
      // The first drawing must still be on the frame the second was drawn on.
      if(!h || (rec.frame || 768) !== p.frame) continue;
      if(h.src && !withAccepted){ accepted++; continue; }
      repeats++;
      pairs.push({what: "repeat", uid: p.uid, region: p.region, part: p.part || "", hand: h.v, other: p.v,
                  frame: p.frame, src: "", score: ""});
    }
  }

  // ---- score them
  let nuclei = null, nucleiWhy = "";
  try { nuclei = readNuclei(path.join(root, "results", "roi_nuclei.csv"), new Set(pairs.map(p => p.uid))); }
  catch(e){ nucleiWhy = e.message; }
  const rows = pairs.map(p => {
    const c = X.polyCompare(p.hand, p.other), um = umOf(p.uid, p.frame);
    const pts = nuclei && nuclei[p.uid]
      ? nuclei[p.uid].map(([gx, gy]) => nucleusToFrame(gx, gy, p.frame, X.SEC_GRID)) : null;
    const k = pts ? nucleiKept(p.hand, p.other, pts) : {n: 0, kept: 0};
    return {what: p.what, uid: p.uid, region: p.region, part: p.part,
            label: labelOf(p.uid, damaged, pieces[p.uid] || 1), src: p.src, score: p.score,
            dice: dice(p.hand, p.other),
            edge_px: c.dist, edge_max_px: c.dist_max,
            edge_um: um && c.dist !== null ? c.dist * um : null,
            edge_max_um: um && c.dist_max !== null ? c.dist_max * um : null,
            area_ratio: c.area_ratio, nuclei: k.n, kept: k.kept,
            lost: k.n ? 100 * (k.n - k.kept) / k.n : null};
  });
  // One unit for the whole report: micrometres only if every pair has a scale.
  const inUm = rows.length > 0 && rows.every(r => r.edge_um !== null);
  for(const r of rows) r.edge = inUm ? r.edge_um : r.edge_px;
  const unit = inUm ? "um" : "px";

  // ---- say it
  const fx = (v, n) => v === null || v === undefined || !Number.isFinite(v) ? "-" : v.toFixed(n);
  const head = "region".padEnd(16) + "split".padEnd(11) + "n".padStart(4) + "dice".padStart(7)
             + ("edge " + unit).padStart(10) + ("p75 " + unit).padStart(9) + "area".padStart(7) + "lost %".padStart(8);
  const table = (what, title) => {
    const mine = rows.filter(r => r.what === what);
    console.log("\n" + title);
    if(!mine.length){ console.log("  none"); return; }
    console.log(head);
    const groups = new Map();
    for(const r of mine) for(const k of [r.region + "\t" + r.label, r.region + "\tall", "all\t" + r.label, "all\tall"])
      (groups.get(k) || groups.set(k, []).get(k)).push(r);
    for(const [k, a] of [...groups].sort((x, y) => x[0] < y[0] ? -1 : 1)){
      const [region, label] = k.split("\t");
      console.log(region.padEnd(16) + label.padEnd(11) + String(a.length).padStart(4)
        + fx(quantile(a.map(r => r.dice), 0.5), 2).padStart(7)
        + fx(quantile(a.map(r => r.edge), 0.5), 1).padStart(10)
        + fx(quantile(a.map(r => r.edge), 0.75), 1).padStart(9)
        + fx(quantile(a.map(r => r.area_ratio), 0.5), 2).padStart(7)
        + fx(quantile(a.map(r => r.lost), 0.5), 1).padStart(8));
    }
  };
  console.log("Medians per region. edge = mean distance between the two edges; p75 = its 75th percentile;");
  console.log("area = the other outline's area over the hand outline's; lost % = nuclei of the hand region");
  console.log("the other outline misses (one-sided: what it would add is not known).");
  table("repeat", "HAND AGAINST HAND (repeat check)");
  table("proposal", "PROPOSAL AGAINST HAND");
  console.log("\nVERDICT (rule fixed beforehand: median proposal edge <= 75th percentile of hand against hand,");
  console.log("and no more nuclei lost)");
  const regions = [...new Set(rows.filter(r => r.what === "proposal").map(r => r.region))].sort();
  if(!regions.length) console.log("  no proposal could be scored");
  for(const g of regions){
    const of = what => rows.filter(r => r.what === what && r.region === g);
    console.log("  " + g.padEnd(16) + verdict(of("proposal"), of("repeat")));
  }
  console.log(`\n${nSec} section(s) scored, ${noOutline} with regions but no tissue outline,`
            + ` ${noProposal} with no proposal`);
  console.log(`${repeats} repeat drawing(s) used` + (repeatsOld ? `, ${repeatsOld} from before second outlines were kept` : ""));
  if(accepted) console.log(`${accepted} pair(s) left out: the drawn region began as an accepted proposal (--include-accepted to score them)`);
  if(!inUm && rows.length) console.log("distances are in picture pixels: some section has no scale yet (run 05a, then Build page)");
  if(!nuclei) console.log("no nuclei table" + (nucleiWhy ? " (" + nucleiWhy + ")" : "") + ": nuclei lost not scored");
  if(!damaged) console.log("no --damaged list: sections split by tissue outline in one piece / several pieces");

  const out = opt("--out");
  if(out){
    const q = v => { const s = v === null || v === undefined ? "" : String(v);
                     return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
    const cols = ["what", "uid", "region", "part", "label", "src", "score", "dice", "edge_px", "edge_max_px",
                  "edge_um", "edge_max_um", "area_ratio", "nuclei", "kept", "lost"];
    const names = {what: "comparison", uid: "scene_uid", label: "split", src: "proposal_source", score: "proposal_score",
                   edge_px: "edge_mean_px", edge_um: "edge_mean_um", nuclei: "nuclei_in_hand_region",
                   kept: "nuclei_kept", lost: "nuclei_lost_pct"};
    const num = v => typeof v === "number" && Number.isFinite(v) ? +v.toFixed(4) : (v === null || v === undefined ? "" : v);
    const text = [cols.map(c => names[c] || c).join(",")]
      .concat(rows.map(r => cols.map(c => q(num(r[c]))).join(","))).join("\n") + "\n";
    // Whole or not at all: a table cut short by a crash must not look complete.
    const tmp = out + ".tmp-" + process.pid;
    fs.writeFileSync(tmp, text);
    fs.renameSync(tmp, out);
    console.log(`${rows.length} row(s) -> ${out}`);
  }
  process.exit(0);
}

if(require.main === module) main();
