// The ROI area check, live in the curator: the JS port of ls_area_qc held to
// the same case table as the Python (tests/area_qc_cases.json), and the page
// wiring - a section with no area factor is left alone, a drawn outline far off
// its peers is flagged, and nothing that reaches the export changes.
// Every animal ID here is made up.

const { env, load, chk, done } = require("./harness");
const { blobs } = env;
const CASES = require("./area_qc_cases.json");

const X = load(`{areaQcUnits, areaQcJudge, areaQcSettings, areaQcRows, areaQcFor,
  DATA, S, st, polysOf, exportCsv, SEC_GRID, AREA_QC}`);

// ---- the rule: every case the Python is held to -----------------------------
const r3 = v => v === null || v === undefined ? null : Math.round(v * 1000) / 1000;
for (const c of CASES) {
  const res = X.areaQcJudge(X.areaQcUnits(c.rows), X.areaQcSettings(c.settings));
  for (const [key, want] of Object.entries(c.expect)) {
    const got = res.get(key);
    if (!got) { chk(`${c.name} ${key} present`, false, true); continue; }
    for (const [f, w] of Object.entries(want)) {
      const g = (f === "ratio" || f === "lr_ratio") ? r3(got[f]) : got[f];
      chk(`${c.name} ${key} ${f}`, JSON.stringify(g ?? null), JSON.stringify(w));
    }
  }
}
chk("settings: the study's own (embedded) are complete",
    Object.keys(X.AREA_QC).length >= 12, true);

// ---- the page ---------------------------------------------------------------
// Five made-up animals on one plate, one region; F01's outline far too big.
const sq = (x, y, w) => [x, y, x + w, y, x + w, y + w, x, y + w];
const mk = X.DATA.length ? X.DATA[0].m : "Mk";
const mine = [];
["F01", "F02", "F03", "F04", "F05", "F06"].forEach((a, i) => {
  const uid = `${a}_9z-s0`;
  X.DATA.push({uid, animal: a, m: mk, order: 1, img: "", aq: 4.0});
  X.S[uid] = {plate_id: "plate_777", assigned: true, frame: X.SEC_GRID,
              polys: [{v: sq(10, 10, i === 0 ? 40 : 20), roi: 1, region: "Rq", part: 1, n: 0}],
              pairs: []};
  mine.push(uid);
});
const v = X.areaQcFor(mine[0]);
const hit = v.find(x => x.region === "Rq");
chk("the oversized outline is flagged", hit && hit.flag, "strong");
chk("...4x the median of 5 other animals", hit && r3(hit.ratio), 4);
chk("a normal outline is not", (X.areaQcFor(mine[1]).find(x => x.region === "Rq") || {}).flag, "");

// No area factor: no unit, no verdict, nothing thrown.
const nf = "F07_9z-s0";
X.DATA.push({uid: nf, animal: "F07", m: mk, order: 1, img: "", aq: null});
X.S[nf] = {plate_id: "plate_777", assigned: true, frame: X.SEC_GRID,
           polys: [{v: sq(10, 10, 90), roi: 1, region: "Rq", part: 1, n: 0}], pairs: []};
let threw = false, nfv = null;
try { nfv = X.areaQcFor(nf); } catch (e) { threw = e.message; }
chk("no_factor_no_tag: nothing thrown", threw, false);
chk("no_factor_no_tag: no verdict", nfv && nfv.length, 0);
chk("...and it is not anyone's peer",
    X.areaQcRows().some(r => r.scene_uid === nf), false);

// An excluded section is nobody's peer either.
X.S[mine[2]].excl = true;
chk("excluded: left out", X.areaQcRows().some(r => r.scene_uid === mine[2]), false);
delete X.S[mine[2]].excl;


// An edited outline is seen at once (no stale cached verdict).
const was = X.S[mine[0]].polys[0].v;
X.S[mine[0]].polys[0].v = sq(10, 10, 20);
chk("an edited outline is judged again", (X.areaQcFor(mine[0]).find(x => x.region === "Rq") || {}).flag, "");
X.S[mine[0]].polys[0].v = was;
chk("...and again after undo", (X.areaQcFor(mine[0]).find(x => x.region === "Rq") || {}).flag, "strong");

// A study-sized page: 1,500 sections x 12 outlines, 40 animals, 30 plates.
// The badge runs on every redraw (mouse moves included), so it must be cheap.
for (let i = 0; i < 1500; i++) {
  const a = "G" + String(i % 40).padStart(2, "0"), uid = `${a}_8z-s${i}`;
  X.DATA.push({uid, animal: a, m: mk, order: i, img: "", aq: 4.0});
  const polys = [];
  for (let r = 0; r < 12; r++)
    polys.push({v: sq(5 + r, 5, 10 + ((i * 7 + r) % 5)), roi: r + 1, region: "R" + r, part: 1, n: 0});
  X.S[uid] = {plate_id: "plate_" + (i % 30), assigned: true, frame: X.SEC_GRID, polys, pairs: []};
}
const big = `G05_8z-s5`;
X.areaQcFor(big);
let t0 = Date.now();
for (let k = 0; k < 10; k++) X.areaQcFor(big);
const per = (Date.now() - t0) / 10;
chk(`a study-sized page judges a section fast (${per.toFixed(1)} ms per redraw)`, per < 20, true);
X.S[big].polys[0].v = sq(5, 5, 60);
t0 = Date.now();
const moved = X.areaQcFor(big).find(x => x.region === "R0");
const per2 = Date.now() - t0;
chk(`...also right after an edit (${per2} ms)`, per2 < 40, true);
chk("...and the edit is flagged", moved && moved.flag !== "", true);

// The export says nothing about the check.
blobs.length = 0; X.exportCsv();
chk("no qc column in any export", blobs.some(b => /qc_|area_qc/.test(b.split("\n")[0])), false);

done();
