// "Keep left and right separate" at export: one side of a bilateral region.
//
// The region column of roi_regions.csv is never changed - the curation has to
// find its atlas outline again when it is imported back - so what is checked
// here is the two appended columns: `side` (left/right as the plate is shown,
// blank wherever a side would be a guess) and `split_sides` (the tick box).
// 05a turns those into Dl_left / Dl_right; tests/test_roi_sides.py checks that.

const { env, load, chk, done } = require("./harness");
const { els, blobs } = env;

const X = load(`{PLATES, st, rows, select, onSlideUser, exportCsv, drawSec, polysOf,
  sideOf, sidesSet, set active(v){active=v}}`);

// ---- the rule, on a plate made up for it ------------------------------------
const box = (x0, x1) => [[x0, 0.4], [x1, 0.4], [x1, 0.6], [x0, 0.6]];
const FAKE = {hulls: [
  {region: "Dl", part: 1, n_parts: 2, v: box(0.20, 0.30)},
  {region: "Dl", part: 2, n_parts: 2, v: box(0.70, 0.80)},
  // Two lobes on the SAME side: no side can be told, so none is given.
  {region: "Vs", part: 1, n_parts: 2, v: box(0.10, 0.15)},
  {region: "Vs", part: 2, n_parts: 2, v: box(0.30, 0.35)},
  {region: "POA", part: 1, n_parts: 1, v: box(0.45, 0.55)},
  // Polygon atlases number parts in reading order: part 1 may be the RIGHT one.
  {region: "TeO", part: 1, n_parts: 2, v: box(0.75, 0.90)},
  {region: "TeO", part: 2, n_parts: 2, v: box(0.10, 0.25)},
]};
chk("the hull further left is left", X.sideOf(FAKE, {region: "Dl", part: 1}), "left");
chk("...the other is right", X.sideOf(FAKE, {region: "Dl", part: 2}), "right");
chk("read off positions, not the part number", X.sideOf(FAKE, {region: "TeO", part: 1}),
    "right");
chk("two lobes on one side: no side", X.sideOf(FAKE, {region: "Vs", part: 1}), "");
chk("a midline region: no side", X.sideOf(FAKE, {region: "POA", part: 1}), "");
chk("a region the plate does not have: no side", X.sideOf(FAKE, {region: "XX", part: 1}),
    "");
chk("no plate: no side", X.sideOf(null, {region: "Dl", part: 1}), "");

// ---- what reaches the export ------------------------------------------------
const pi = X.PLATES.findIndex(P => (P.hulls || []).some(h =>
  h.n_parts === 2 && X.sideOf(P, h) === "left"));
chk("the atlas has a plate with a two-sided region", pi >= 0, true);
const P = X.PLATES[pi];
const left = P.hulls.find(h => h.n_parts === 2 && X.sideOf(P, h) === "left");
const right = P.hulls.find(h => h.region === left.region && h !== left);
els["animal"].value = "LS105";
const uid = X.rows()[0].uid;
X.select(uid, true); X.active = uid;
X.onSlideUser(pi);
X.drawSec();
const s = X.st(uid);
const tri = [100, 100, 220, 100, 160, 200];
X.polysOf(s).push({v: tri.slice(), roi: 1, region: left.region, part: left.part, n: 3});
X.polysOf(s).push({v: tri.map(v => v + 300), roi: 2, region: right.region,
                   part: right.part, n: 3});

const exportRows = () => {
  blobs.length = 0; X.exportCsv();
  const lines = blobs[2].split("\n").filter(Boolean), h = lines[0].split(",");
  const body = lines.slice(1).map(l => l.split(","))
    .filter(r => r[h.indexOf("scene_uid")] === uid && r[h.indexOf("roi_shape")] === "polygon");
  return {h, body, col: (r, n) => r[h.indexOf(n)]};
};

X.sidesSet(false);
let e = exportRows();
chk("side and split_sides are appended at the end",
    e.h.slice(-2).join(), "side,split_sides");
chk("both sides exported", e.body.length, 2);
chk("...the region left exactly as on the atlas",
    e.body.map(r => e.col(r, "region")).join(), [left.region, left.region].join());
chk("...each with its side", e.body.map(r => e.col(r, "side")).sort().join(), "left,right");
chk("unticked: split_sides 0, so 05a pools them",
    e.body.map(r => e.col(r, "split_sides")).join(), "0,0");

X.sidesSet(true);
e = exportRows();
chk("ticked: split_sides 1", e.body.map(r => e.col(r, "split_sides")).join(), "1,1");
chk("...and the box remembers it", env.store.ls_roi_curator_v1_split_sides, "1");

done();
