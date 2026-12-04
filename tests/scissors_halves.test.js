// Scissors, after the cut: the two halves of a section on the curator page.
//
// The page is the one tests/run.sh built, with two halves of a cut scene added
// to its sections and the study's cut record (04l's SPLITS) saying so - the
// same two things 04l embeds for a study that has cut a scene.

const fs = require("fs");
const path = require("path");
const { env, load, chk, note, done } = require("./harness");
const { store, els, blobs } = env;

const CUTS = "ls_roi_curator_v1_cuts", BACKUPS = "ls_roi_curator_v1_cut_backups";
const PARENT = "AN207_s01a_sc20", H1 = PARENT + "-1", H2 = PARENT + "-2";
const JOINED = "AN207_s01a_sc03";      // a scene joined back since the page was last built

let js = fs.readFileSync(path.join(__dirname, "build", "curator.js"), "utf8");
const STUDY = JSON.parse(js.match(/const STUDY = ("[^"]*");/)[1]);
const half = (uid, part, partnerUncut) => ({
  uid, animal: "AN207", m: "AF568", sub: "roi_worklist", rgb: true, order: 50,
  reagent_control: "", img: "sections_AF568_rgb/" + uid + ".png",
  sp: {of: PARENT, part, line: [[0, 128], [256, 128]], partner_uncut: partnerUncut}});
// -2 first, so the order on the strip is the page's doing, not this list's.
const patched = js
  .replace("const DATA = [", "const DATA = [" + JSON.stringify(half(H2, 2, false)) + ","
           + JSON.stringify(half(H1, 1, true)) + ",")
  .replace(/const SPLITS = [^;]*;/, "const SPLITS = " + JSON.stringify(
    {has: true, cuts: {[PARENT]: [H1, H2]}, refused: {}}) + ";");
chk("the page was patched", patched.includes(H1) && patched.includes('"has":true'), true);
fs.writeFileSync(path.join(__dirname, "build", "curator_halves.js"), patched);

// The join of JOINED was applied by 04y; its curation is still in the backup.
const filedVal = v => JSON.stringify({_studies: {[STUDY]: v}, _tokens: {}});
store[CUTS] = filedVal({[JOINED]: {ask: "join"}});
store[BACKUPS] = filedVal({[JOINED]: {plate: 0, pairs: [], fav: true}});
// ...and its halves were curated while it was cut.
store["ls_roi_curator_v1"] = filedVal({[JOINED + "-1"]: {plate: 0, pairs: [], fav: true}});

// The order set by hand before the cut: the parent swapped with sc13.
store["ls_roi_curator_v1_order"] = filedVal({[PARENT]: 14, AN207_s01a_sc13: 50});

const X = load(`{KEY, S, DATA, get ORDER_NOTE(){return ORDER_NOTE}, st, rows, select, save, exportCsv, status, cutJoin,
  toggleCutMode, HAS_SPLITS, get cutMode(){return cutMode},
  set active(v){active=v}, get active(){return active}}`, "curator_halves");
const filed = k => ((JSON.parse(store[k] || "{}")._studies || {})[STUDY]);

note("--- a scene joined back gets its curation back ---");
chk("its curation is restored", X.S[JOINED] && X.S[JOINED].fav, true);
chk("...saved", filed(X.KEY)[JOINED].fav, true);
chk("...and out of the backup", filed(BACKUPS)[JOINED], undefined);
chk("the join is no longer asked for", filed(CUTS)[JOINED], undefined);
chk("the halves' curation is set aside, not left for a later cut",
    [filed(X.KEY)[JOINED + "-1"], filed(BACKUPS)[JOINED + "-1"] && filed(BACKUPS)[JOINED + "-1"].fav].join(),
    ",true");

note("--- section order set by hand before the cut ---");
const byU = u => X.DATA.find(d => d.uid === u);
chk("the halves take the parent's place", [byU(H1).order, byU(H2).order].join(), "14,14");
chk("...the other section keeps its own", byU("AN207_s01a_sc13").order, 50);
chk("...and the order is not thrown away", X.ORDER_NOTE, "");

note("--- the strip ---");
const order = X.rows().map(r => r.uid);
chk("half 1 comes before half 2", order.indexOf(H1) + 1, order.indexOf(H2));

note("--- a half ---");
X.select(H1, true); X.status();
chk("says where it was cut from", /cut from sc20/.test(els.secInfo.innerHTML), true);
chk("says its partner scan is not cut yet",
    /partner scan not cut yet/.test(els.cutInfo.innerHTML), true);
chk("offers Join back", els.cutJoin.style.display, "");
X.toggleCutMode();
chk("a half cannot be cut again", X.cutMode, false);
X.select(H2, true); X.status();
chk("half 2's partner is cut", /partner scan not cut yet/.test(els.cutInfo.innerHTML), false);

note("--- a region across the cut line ---");
// 768 frame: canonical v = px / 3, the line at v = 128 is px 384.
Object.assign(X.st(H1), {frame: 768, polys: [
  {v: [300, 300, 450, 300, 450, 450, 300, 450], region: "Dm", roi: 1, part: 1},
  {v: [300, 90, 450, 90, 450, 270, 300, 270], region: "Dl", roi: 2, part: 1}]});
X.select(H1, true); X.status();
chk("is warned about",
    /Region Dm crosses the cut line - it will not be measured/.test(els.cutInfo.innerHTML), true);
chk("one inside its half is not", /Region Dl/.test(els.cutInfo.innerHTML), false);

note("--- Join back ---");
X.cutJoin();
chk("asks for the join under the parent", JSON.stringify(filed(CUTS)[PARENT]),
    JSON.stringify({ask: "join"}));
chk("...and says so", /join pending/.test(els.cutInfo.innerHTML), true);

note("--- exports of a study with a cut ---");
chk("this study has a cut", X.HAS_SPLITS, true);
Object.assign(X.st(H1), {fav: true});
Object.assign(X.st(H2), {fav: true});
X.save();
blobs.length = 0; X.exportCsv();
const pl = blobs[0].split("\n").map(l => l.split(","));
const c = n => pl[0].indexOf(n);
chk("roi_plates ends with the two split columns", pl[0].slice(-2).join(","), "split_of,split_part");
const r1 = pl.find(r => r[0] === H1), rJ = pl.find(r => r[0] === JOINED);
chk("a half names its parent and part", [r1[c("split_of")], r1[c("split_part")]].join(","),
    PARENT + ",1");
chk("an uncut section leaves them blank", [rJ[c("split_of")], rJ[c("split_part")]].join(","), ",");
const rg = blobs[2].split("\n")[0].split(",");
chk("roi_regions carries them too", rg.slice(-2).join(","), "split_of,split_part");

done();
