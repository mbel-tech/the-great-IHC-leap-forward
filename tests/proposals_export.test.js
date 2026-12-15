// Where an ROI came from, in roi_regions.csv: roi_source, roi_source_score and
// roi_source_iou, appended last and only when some ROI was an accepted atlas
// proposal. A study that never accepts one exports exactly the columns it did.

const { env, load, chk, note, done } = require("./harness");
const { els, blobs } = env;

const X = load(`{S, st, rows, select, exportCsv, PLATES, polyIou,
  set active(v){active=v}, get active(){return active}}`);
const parse = t => t.split("\n").filter(Boolean).map(l => l.split(","));
const regions = () => { blobs.length = 0; X.exportCsv(); return parse(blobs[2]); };

els["animal"].value = "AN207";
const U = X.rows().map(d => d.uid);
const pi = X.PLATES.findIndex(P => (P.hulls || []).length);
const P = X.PLATES[pi];
const SQ = [100, 100, 300, 100, 300, 300, 100, 300];
const base = uid => { X.S[uid] = {plate: pi, plate_id: P.id, assigned: true, frame: 768,
                                  pairs: [], polys: []}; return X.S[uid]; };

note("\npolyIou\n");
chk("a shape against itself is 1", X.polyIou(SQ, SQ), 1);
chk("against one half its size, about 0.5",
    Math.abs(X.polyIou(SQ, [100, 100, 200, 100, 200, 300, 100, 300]) - 0.5) < 0.02, true);
chk("apart, 0", X.polyIou(SQ, [400, 400, 500, 400, 500, 500, 400, 500]), 0);

note("\nno proposals accepted: the header is as before\n");
base(U[0]).polys.push({v: SQ.slice(), roi: 1, region: "Rx", part: 1, n: 0, pl: P.id});
const plain = regions()[0];
chk("no source columns", plain.some(c => c.startsWith("roi_source")), false);

note("\none accepted untouched, one moved, one by hand\n");
const s = base(U[1]);
s.polys.push({v: SQ.slice(), roi: 1, region: "Rx", part: 1, n: 0, pl: P.id,
              src: "atlas_fit", src_score: 0.8312, src_v: SQ.slice()});
const moved = SQ.slice(); moved[4] += 40; moved[5] += 40;   // one corner 20% out
s.polys.push({v: moved, roi: 2, region: "Ry", part: 1, n: 0, pl: P.id,
              src: "landmarks", src_score: null, src_v: SQ.slice()});
s.polys.push({v: SQ.slice(), roi: 3, region: "Rz", part: 1, n: 0, pl: P.id});
// Imported from an export: the shape as accepted is gone, the number stays.
s.polys.push({v: SQ.slice(), roi: 4, region: "Rw", part: 1, n: 0, pl: P.id,
              src: "atlas_fit", src_score: 0.7, src_iou: 0.9});
const rg = regions(), H = rg[0];
chk("the header is the old one plus three, last",
    JSON.stringify(H), JSON.stringify(plain.concat(["roi_source", "roi_source_score", "roi_source_iou"])));
const c = n => H.indexOf(n);
const row = reg => rg.find(r => r[0] === U[1] && r[c("region")] === reg) || [];
chk("untouched: source and score", [row("Rx")[c("roi_source")], row("Rx")[c("roi_source_score")]],
    ["atlas_fit", "0.8312"]);
chk("...overlap 1", row("Rx")[c("roi_source_iou")], "1");
chk("moved: landmarks, no score", [row("Ry")[c("roi_source")], row("Ry")[c("roi_source_score")]],
    ["landmarks", ""]);
chk("...overlap below 1", +row("Ry")[c("roi_source_iou")] < 1 && +row("Ry")[c("roi_source_iou")] > 0.5, true);
chk("by hand: blank", [row("Rz")[c("roi_source")], row("Rz")[c("roi_source_iou")]], ["", ""]);
chk("imported: the overlap it came with", row("Rw")[c("roi_source_iou")], "0.9");
chk("other sections' rows get blanks", (rg.find(r => r[0] === U[0]) || []).length, H.length);

done();
