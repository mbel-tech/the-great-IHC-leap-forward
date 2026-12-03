// 04k level curator: anchors, the interpolation between them, and the export.

const { env, load, chk, note, done } = require("./harness");
const { els, store, blobs, fire } = env;

const X = load(`{KEY, STUDY, DATA, PLATES, anchors, rows, assign, render, select, setAnchor,
  dropAnchor, showPlate, exportCsv, set active(v){active=v}, get active(){return active}}`,
  "level_curator");

els["animal"].value = X.DATA[0].animal;
const list = X.rows();
chk("the animal has sections", list.length >= 3, true);
chk("plates are loaded", X.PLATES.length >= 2, true);

chk("no anchors -> nothing assigned", X.assign(list).every(a => a.plate === null), true);
X.render();
chk("render selects the first section", X.active, list[0].uid);

X.active = list[0].uid; els["slider"].value = 0; X.setAnchor();
X.active = list[list.length - 1].uid; els["slider"].value = 1; X.setAnchor();
const asg = X.assign(list);
chk("two anchors", asg.filter(a => a.kind === "anchor").length, 2);
chk("everything between is interpolated", asg.slice(1, -1).every(a => a.kind === "interp"), true);
// Filed under this page's study, inside the one key the app mirrors.
chk("anchors persist", Object.keys(JSON.parse(store[X.KEY])._studies[X.STUDY]).length, 2);

blobs.length = 0; X.exportCsv();
const lines = blobs[0].split("\n");
chk("export header", lines[0],
    "scene_uid,animal,section_order,plate_set,plate_id,plate_index,source,regions");
chk("one row per section of the anchored animal", lines.length - 1, list.length);

// ---- escaping and delegated clicks ---------------------------------------
note("");
X.render();
chk("the strip carries no inline handlers", els["strip"].innerHTML.includes("onclick="), false);
chk("...cells are addressed by data-uid", els["strip"].innerHTML.includes(`data-uid="${list[0].uid}"`), true);
X.PLATES[0].regions = "Dm|<b>x</b>";
X.showPlate(0);
chk("region labels are escaped before the pipe becomes a dot",
    els["plateRegions"].innerHTML, "Dm &middot; &lt;b&gt;x&lt;/b&gt;");

// ---- keyboard guards ------------------------------------------------------
note("");
X.active = list[1].uid;
const key = (k, extra) => fire("keydown",
  Object.assign({key: k, target: {tagName: "BODY"}, preventDefault() {}}, extra || {}));
const nBefore = Object.keys(X.anchors).length;
key("a", {ctrlKey: true});
chk("ctrl+a selects text, sets no anchor", Object.keys(X.anchors).length, nBefore);
key("a", {target: {tagName: "SELECT"}});
chk("type-ahead in the animal select sets no anchor", Object.keys(X.anchors).length, nBefore);
els["slider"].value = 0;
key("a");
chk("plain a anchors", X.anchors[list[1].uid].at, 0);
chk("...and the anchor carries the plate id, not just its slot",
    X.anchors[list[1].uid].id, X.PLATES[0].id);
key("d");
chk("plain d drops it", list[1].uid in X.anchors, false);

// ---- a level anchor is a plate id, not an array position -------------------
// 04k stores uid -> plate index too. An anchor that no longer resolves must
// leave the monotonic constraint rather than anchor a whole animal's series to
// the wrong level: everything between two anchors is interpolated from them.
note("");
const L = load(`{migrateAnchors}`, "level_curator");

const FAKE = [{id: "plate_001"}, {id: "plate_002"}, {id: "plate_003"}];

chk("an anchor follows its plate id",
    L.migrateAnchors({ "LS1_s01a": { id: "plate_003", at: 0 } }, FAKE)["LS1_s01a"].at,
    2);
chk("an anchor whose plate is gone is dropped, not moved",
    L.migrateAnchors({ "LS1_s01a": { id: "plate_099", at: 0 } }, FAKE)["LS1_s01a"],
    undefined);
chk("a bare integer anchor from before this change still loads",
    L.migrateAnchors({ "LS1_s01a": 1 }, FAKE)["LS1_s01a"].at, 1);
chk("...and picks up the id that was at that position",
    L.migrateAnchors({ "LS1_s01a": 1 }, FAKE)["LS1_s01a"].id, "plate_002");
// A bare integer past the end of a SHORTER atlas is dropped too, not kept
// with a blank id - kept, it would still hand assign()'s unclamped
// interpolation a real (wrong) number, carrying it into OTHER sections'
// plates. That is exactly "a wrong anchor is worse than a missing one" for a
// legacy record instead of an id-keyed one.
chk("a bare integer past the end of a shorter atlas is dropped, not kept blank",
    L.migrateAnchors({ "LS1_s01a": 99 }, FAKE)["LS1_s01a"], undefined);

// ---- a stale anchor never takes the page down ------------------------------
// migrateAnchors keeps a legacy bare-integer anchor's raw index even when it
// lands past the end of a shorter atlas - there is nothing to check it
// against at migration time, only at READ time - so every place that turns an
// index into a plate has to fail closed (plateAt/BLANK_PLATE) rather than
// throw. Exercised against the live page, not just the pure function.
note("");
X.anchors[list[0].uid] = { id: "", at: 99999 };
let threw = null;
try { X.showPlate(99999); X.select(list[0].uid); X.render(); }
catch (e) { threw = e && e.message; }
chk("a stale out-of-range anchor does not crash render/select/showPlate", threw, null);
delete X.anchors[list[0].uid];

// ---- migration runs at LOAD time, against seeded localStorage -------------
// The two blocks above test migrateAnchors as a pure function and plateAt as
// a read-time guard; neither exercises `let anchors = migrateAnchors(...)`
// itself, the one call every operator's browser actually makes. Seed
// localStorage the way a real upgrade would find it and load the page again.
// The flat {uid: anchor} store from before anchors were filed per study, keyed
// by THIS page's sections: a page takes legacy anchors only for its own uids
// (level_curator_study.test.js covers the rest).
note("");
const [ua, ub, uc] = [list[0].uid, list[1].uid, list[2].uid];
store[X.KEY] = JSON.stringify({
  [ua]: { id: X.PLATES[1].id, at: 0 },   // id-keyed, resolves - follows the id
  [ub]: { id: "plate_does_not_exist_in_this_atlas", at: 0 },   // gone -> dropped
  [uc]: 1,                               // legacy bare index, resolves
});
const M = load(`{anchors, droppedAnchors}`, "level_curator");
chk("an id-keyed anchor survives load-time migration and follows its id",
    M.anchors[ua].at, 1);
chk("a gone id-keyed anchor is absent after load-time migration", ub in M.anchors, false);
chk("...and counted in droppedAnchors", M.droppedAnchors.includes(ub), true);
chk("a legacy bare-integer anchor survives load-time migration",
    M.anchors[uc].at, 1);
chk("...and picks up the id at that position", M.anchors[uc].id, X.PLATES[1].id);
chk("the header notice reports the drop count", els["ndropped"].textContent, "1");
chk("...and the notice row is shown", els["dropRow"].style.display, "");

// ---- the reagent-control badge --------------------------------------------
// 04k carries each section's reagent_control (its kind, from config) into the
// record; the section header shows a badge for it and nothing else changes.
note("");
chk("every record carries reagent_control", X.DATA.every(d => "reagent_control" in d), true);
els["animal"].value = X.DATA[0].animal;
const rcList = X.rows();
const rcWas = rcList[0].reagent_control;
rcList[0].reagent_control = "isotype";
rcList[1].reagent_control = "";
X.select(rcList[0].uid);
chk("a reagent control's header shows the badge",
    /rcbadge[^>]*>negative reagent control</.test(els["secInfo"].innerHTML), true);
chk("...its kind in the tooltip", /title="isotype"/.test(els["secInfo"].innerHTML), true);
X.select(rcList[1].uid);
chk("...a stained section's does not", /reagent control/.test(els["secInfo"].innerHTML), false);
rcList[0].reagent_control = rcWas;

// ---- a reagent control is its own series ------------------------------------
// 00 numbers a control in (animal + "#rc"), so its section_order restarts and
// interleaves with its donor's. Grouped by animal, an unanchored control took
// an interpolated level from the donor's anchors and anchoring it moved the
// donor's interpolation. Grouped by series, neither can happen; the exported
// animal column stays the real animal.
note("");
// A fresh load: the page's function declarations are globals, so after the
// loads above X.exportCsv would call the LAST load's assign(), over its anchors.
const R = load(`{DATA, PLATES, anchors, rows, assign, exportCsv, seriesOf, seriesLabel,
  seriesList}`, "level_curator");
const A = R.DATA[0].animal, RCS = A + "#rc";
els["animal"].value = A;
const donor = R.rows();
chk("every record carries its series", R.DATA.every(d => typeof d.series === "string"), true);
chk("...a stained section's series is its animal", R.seriesOf(donor[0]), A);
for (const d of donor) delete R.anchors[d.uid];
R.anchors[donor[0].uid] = {at: 0, id: R.PLATES[0].id};
R.anchors[donor[donor.length - 1].uid] = {at: 1, id: R.PLATES[1].id};
const before = JSON.stringify(R.assign(donor));
const ctl = {uid: A + "_s09nc_sc01", animal: A, series: RCS, order: donor[1].order,
             img: "sections/x.png", reagent_control: "no_primary"};
R.DATA.push(ctl);
chk("series_own: the donor's rows leave the control out",
    R.rows().map(d => d.uid), donor.map(d => d.uid));
chk("...the control series is listed, after its animal", R.seriesList().indexOf(RCS),
    R.seriesList().indexOf(A) + 1);
chk("...shown as the animal, marked reagent control", R.seriesLabel(RCS), A + " (negative reagent control)");
els["animal"].value = RCS;
chk("...and selecting it lists only the control", R.rows().map(d => d.uid), [ctl.uid]);
chk("an unanchored control gets no level from the donor's anchors",
    R.assign(R.rows())[0].kind, "none");
R.anchors[ctl.uid] = {at: 1, id: R.PLATES[1].id};
els["animal"].value = A;
chk("anchoring the control leaves the donor's interpolation as it was",
    JSON.stringify(R.assign(R.rows())), before);
blobs.length = 0; R.exportCsv();
const out = blobs[0].split("\n").map(l => l.split(","));
const crow = out.find(r => r[0] === ctl.uid);
chk("the export carries the control", crow !== undefined, true);
chk("...under its real animal, not the series key", crow && crow[1], A);
chk("...no exported row names a series key", out.some(r => /#rc/.test(r[1])), false);
R.DATA.pop();
delete R.anchors[ctl.uid];

done();
