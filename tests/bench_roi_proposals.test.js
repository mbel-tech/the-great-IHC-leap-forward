// The local accuracy check (scripts/bench_roi_proposals.js): the sums it does on
// outlines and nuclei, apart from any study. The page it runs is covered by
// repeat_measure.test.js and the proposals suites.
//
// What is pinned here:
//   - which nuclei of a hand-drawn region another outline would keep;
//   - the quantile it summarises with;
//   - the intact / damaged label of a section;
//   - the verdict, fixed before any result is seen: a proposal is within your
//     own spread when its median edge distance is no larger than the 75th
//     percentile of hand-against-hand, and it loses no more nuclei;
//   - reading the nuclei table without mixing sections up.

const fs = require("fs");
const os = require("os");
const path = require("path");
const { chk, note, done } = require("./harness");
const B = require("../scripts/bench_roi_proposals.js");

note("\nwhich nuclei another outline keeps\n");
const sq = (x, y, w) => [x, y, x + w, y, x + w, y + w, x, y + w];
const pts = [[10, 10], [50, 50], [90, 90], [150, 150]];       // the last is outside the hand region
chk("the same outline keeps them all", JSON.stringify(B.nucleiKept(sq(0, 0, 100), sq(0, 0, 100), pts)), '{"n":3,"kept":3}');
chk("an outline moved 20 loses the one near the edge", JSON.stringify(B.nucleiKept(sq(0, 0, 100), sq(20, 20, 100), pts)), '{"n":3,"kept":2}');
chk("nuclei outside the hand region are never counted", B.nucleiKept(sq(0, 0, 100), sq(0, 0, 200), pts).n, 3);
chk("no nuclei in the region: nothing to say", JSON.stringify(B.nucleiKept(sq(0, 0, 5), sq(0, 0, 5), pts)), '{"n":0,"kept":0}');

note("\na nucleus on the curator's picture\n");
// 05c stores a nucleus as a grid index; the curator stores picture pixels whose
// first pixel spans 0..1, so the index sits half a pixel in (05a CURATOR_PX_OFFSET).
chk("a grid index becomes picture pixels of the frame the outline was drawn on",
    B.nucleusToFrame(10, 20, 768, 256).join(), "31.5,61.5");
chk("...and is unchanged but for the half pixel on the grid itself", B.nucleusToFrame(10, 20, 256, 256).join(), "10.5,20.5");

note("\nthe quantile\n");
chk("median of an odd list", B.quantile([3, 1, 2], 0.5), 2);
chk("median of an even list", B.quantile([1, 2, 3, 4], 0.5), 2.5);
chk("75th percentile", B.quantile([1, 2, 3, 4, 5], 0.75), 4);
chk("nothing in, nothing out", B.quantile([], 0.5), null);

note("\nintact or damaged\n");
chk("on the damaged list", B.labelOf("s1", new Set(["s1"]), 1), "damaged");
chk("not on it", B.labelOf("s2", new Set(["s1"]), 3), "intact");
chk("no list: tissue in several pieces", B.labelOf("s2", null, 2), "pieces");
chk("no list: one piece", B.labelOf("s2", null, 1), "one piece");

note("\nthe verdict\n");
const hh = [{edge: 10}, {edge: 20}, {edge: 30}, {edge: 40}, {edge: 50}].map(r => Object.assign({lost: 2}, r));
chk("inside the 75th percentile of your own spread, no more nuclei lost",
    B.verdict([{edge: 35, lost: 1}, {edge: 38, lost: 2}], hh), "within your own spread");
chk("further out than that", B.verdict([{edge: 45, lost: 1}, {edge: 60, lost: 1}], hh), "outside your own spread");
chk("close enough but losing more nuclei", B.verdict([{edge: 20, lost: 9}, {edge: 20, lost: 9}], hh), "outside your own spread");
chk("no repeat drawings of this region", B.verdict([{edge: 20, lost: 1}], []), "no repeat drawings to compare with");
chk("no nuclei known on either side: judged on distance alone",
    B.verdict([{edge: 35, lost: null}], [{edge: 10, lost: null}, {edge: 40, lost: null}, {edge: 40, lost: null}]), "within your own spread");

note("\nreading the nuclei table\n");
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "bench-"));
const f = path.join(tmp, "roi_nuclei.csv");
fs.writeFileSync(f, [
  "scene_uid,animal,marker,roi_kind,region,seed_n,roi_index,nucleus_id,czi_x,czi_y,sec_x,sec_y,area_um2,equiv_diam_um,dapi_mean,marker_mean,marker_median,marker_p90,censored,artifact,off_tissue,segmented_on,backend,nucleus_shaped",
  'AN1_s01,AN1,M1,region,"Dl, dorsal",1,0,1,100,100,10.5,20.25,1,1,1,1,1,1,0,0,0,x,y,1',
  "AN1_s01,AN1,M1,region,Dm,1,1,2,100,100,30,40,1,1,1,1,1,1,0,1,0,x,y,1",
  "AN1_s01,AN1,M1,region,Dm,1,1,3,100,100,31,41,1,1,1,1,1,1,0,0,1,x,y,1",
  "AN1_s01,AN1,M1,background,,1,2,4,100,100,60,60,1,1,1,1,1,1,0,0,0,x,y,1",
  "AN2_s01,AN2,M1,region,Dm,1,0,1,100,100,50,60,1,1,1,1,1,1,0,0,0,x,y,1",
  "AN3_s01,AN3,M1,region,Dm,1,0,1,100,100,70,80,1,1,1,1,1,1,0,0,0,x,y,1", ""].join("\n"));
const N = B.readNuclei(f, new Set(["AN1_s01", "AN2_s01"]));
chk("only the sections asked for", Object.keys(N).sort().join(), "AN1_s01,AN2_s01");
chk("a region name with a comma does not shift the columns", N["AN1_s01"][0].join(), "10.5,20.25");
chk("nuclei on an artifact or off the tissue are left out, as in the counts", N["AN1_s01"].length, 1);
chk("...and so are the background discs' nuclei", N["AN1_s01"].some(p => p[0] === 60), false);
chk("a section keeps its own nuclei", N["AN2_s01"][0].join(), "50,60");
fs.writeFileSync(f, "scene_uid,animal\nAN1_s01,AN1\n");
let why = "";
try { B.readNuclei(f, new Set(["AN1_s01"])); } catch(e){ why = e.message; }
chk("a table without the position columns is refused, not guessed at", /sec_x/.test(why), true);
chk("no table at all reads as none", B.readNuclei(path.join(tmp, "absent.csv"), new Set(["x"])), null);
fs.rmSync(tmp, {recursive: true, force: true});

note("\nthe list files\n");
chk("one section per line; blanks and # notes skipped",
    [...B.parseList("AN1_s01\n\n# torn\r\nAN2_s01  \n")].join(), "AN1_s01,AN2_s01");

done();
