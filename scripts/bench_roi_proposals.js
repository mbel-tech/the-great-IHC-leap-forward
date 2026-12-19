#!/usr/bin/env node
// How close are the curator's atlas proposals to the regions a person drew?
//
// A local check, not a stage and not run by CI: it needs a real study with
// hand-drawn regions and tissue outlines (Prepare's Tissue outlines step).
// For every section with drawn regions it takes the study's own curator page
// (reformatted/roi_curator.html, so the plates and silhouettes are the study's),
// computes the proposals that section would get with its drawn regions taken
// away, and scores each against the drawn region with the same name and part:
// overlap = intersection over union (1 = the same shape).
//
// Usage: node scripts/bench_roi_proposals.js <out_root> [--limit N] [--study KEY]
//
// The page is run under the test suites' stub DOM (tests/harness.js); nothing
// is written anywhere.

const fs = require("fs");
const path = require("path");

const args = process.argv.slice(2);
const root = args.find(a => !a.startsWith("--"));
const opt = k => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : null; };
if(!root){
  console.error("usage: node scripts/bench_roi_proposals.js <out_root> [--limit N] [--study KEY]");
  process.exit(2);
}
const limit = +(opt("--limit") || 0) || Infinity;
const pagePath = path.join(root, "reformatted", "roi_curator.html");
const curPath = path.join(root, "curation", "ls_roi_curator_v1.json");
const outDir = path.join(root, "outlines", "auto");
for(const p of [pagePath, curPath]) if(!fs.existsSync(p)){ console.error("missing " + p); process.exit(2); }

const { env } = require(path.join(__dirname, "..", "tests", "harness.js"));
const html = fs.readFileSync(pagePath, "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
let js = scripts.reduce((a, b) => (b.length > a.length ? b : a), "");
js = js.replace(/\nrender\(\);\s*$/, "\n");
js += `\nglobalThis._B={S, PLATES, select, proposalsFor, polyIou, outlineSetAuto, AUTO_OUTLINE,
  set SEL(v){SEL=v}, set proposalsOn(v){proposalsOn=v}, set active(v){active=v}};`;
(0, eval)(js);
const X = globalThis._B;

const cur = JSON.parse(fs.readFileSync(curPath, "utf8"));
const studies = cur._studies || {};
const key = opt("--study") || Object.keys(studies)[0];
const S = (key && studies[key]) || cur;
X.SEL = null;
X.proposalsOn = true;

const rows = [];
let nSec = 0, noOutline = 0, noProposal = 0;
for(const [uid, rec] of Object.entries(S)){
  if(nSec >= limit) break;
  if(!rec || !Array.isArray(rec.polys) || !rec.polys.length) continue;
  const f = path.join(outDir, uid + ".json");
  if(!fs.existsSync(f)){ noOutline++; continue; }
  nSec++;
  const frame = rec.frame || 768;
  env.imgSize = () => frame;
  const hand = rec.polys;
  X.S[uid] = Object.assign(JSON.parse(JSON.stringify(rec)), {polys: []});
  X.select(uid, true); X.active = uid;
  X.outlineSetAuto(uid, JSON.parse(fs.readFileSync(f, "utf8")));
  const L = X.proposalsFor(uid);
  if(!L.length) noProposal++;
  for(const p of L){
    const h = hand.find(q => q.region === p.region && (q.part || 1) === (p.part || 1));
    if(!h) continue;
    rows.push({uid, region: p.region, src: p.src, score: p.score, iou: X.polyIou(p.v, h.v)});
  }
}

const by = {};
for(const r of rows) (by[r.region] = by[r.region] || []).push(r.iou);
const med = a => { const b = a.slice().sort((x, y) => x - y), m = b.length >> 1;
                   return b.length % 2 ? b[m] : (b[m - 1] + b[m]) / 2; };
const mean = a => a.reduce((x, y) => x + y, 0) / a.length;
console.log("region".padEnd(16) + "n".padStart(5) + "mean".padStart(8) + "median".padStart(8));
for(const [r, a] of Object.entries(by).sort())
  console.log(r.padEnd(16) + String(a.length).padStart(5) + mean(a).toFixed(2).padStart(8) + med(a).toFixed(2).padStart(8));
if(rows.length){
  const all = rows.map(r => r.iou);
  console.log("all".padEnd(16) + String(all.length).padStart(5) + mean(all).toFixed(2).padStart(8) + med(all).toFixed(2).padStart(8));
}
console.log(`${nSec} section(s) scored, ${noOutline} with regions but no tissue outline,`
          + ` ${noProposal} with no proposal`);
process.exit(0);
