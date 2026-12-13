// 05e count check page: points, removal, undo, progress and the export.

const { env, load, chk, note, done } = require("./harness");
const { store, blobs } = env;

const X = load(`{KEY, STUDY, DATA, newState, addPoint, removeNear, undo, progress, toCsv,
  exportName, openStore, setDone, useAnnotator, commitAnnotator, fromStored, toStored, clickToCrop}`,
  "count_check");

chk("the storage key is the one the app mirrors", X.KEY, "ls_count_check_v1");
chk("the crop list is an array", Array.isArray(X.DATA), true);

const s = X.newState();
s.annotator = "ann";
X.addPoint(s, "cc_M_001", 10.5, 20.25);
X.addPoint(s, "cc_M_001", 40, 40);
X.addPoint(s, "cc_M_002", 5, 5);
chk("points are kept per crop", s.points["cc_M_001"].length, 2);
chk("...in crop pixels", s.points["cc_M_001"][0].join(","), "10.5,20.25");

note("");
chk("removeNear misses a point further than r", X.removeNear(s, "cc_M_001", 50, 50, 3), false);
chk("...and leaves it", s.points["cc_M_001"].length, 2);
chk("removeNear takes the point within r", X.removeNear(s, "cc_M_001", 41, 41, 3), true);
chk("...and only that one", s.points["cc_M_001"].map(p => p.join(",")).join(";"), "10.5,20.25");

note("");
X.undo(s);
chk("undo puts a removed point back", s.points["cc_M_001"].length, 2);
X.undo(s);
chk("undo takes the last added point away again", s.points["cc_M_002"].length, 0);
X.addPoint(s, "cc_M_002", 5, 5);
chk("undo with an empty history does nothing", (() => {
  const t = X.newState(); X.undo(t); return Object.keys(t.points).length; })(), 0);

note("");
X.setDone(s, "cc_M_003", true);     // a genuinely empty crop
X.setDone(s, "cc_M_001", true);
const p = X.progress(s);
chk("progress counts crops marked done", p.done, 2);
chk("...against the page's crop list", p.total, X.DATA.length);
chk("...and says it in words", p.text, `2 / ${X.DATA.length} crops done`);

note("");
const lines = X.toCsv(s).trim().split("\n");
chk("export header", lines[0], "annotator,crop_id,x_px,y_px,crop_done");
chk("a done crop with no points writes one row with empty x/y",
    lines.includes("ann,cc_M_003,,,1"), true);
chk("a done crop writes its points as done", lines.includes("ann,cc_M_001,10.5,20.25,1"), true);
chk("a crop not done writes its points as not done", lines.includes("ann,cc_M_002,5,5,0"), true);
chk("one row per point, plus the empty done crop", lines.length - 1, 4);

const t = X.newState();
t.annotator = 'a,"b"';
X.setDone(t, "cc_M_009", true);
chk("an annotator name with a comma or quote is quoted",
    X.toCsv(t).trim().split("\n")[1], '"a,""b""",cc_M_009,,,1');
chk("a crop neither done nor clicked writes nothing", X.toCsv(X.newState()).trim(),
    "annotator,crop_id,x_px,y_px,crop_done");

note("");
chk("the export name carries the annotator and the stamp",
    /^count_check_points_ann_\d\d\.\d\d\.\d{4}_\d\d\.\d\d\.csv$/.test(X.exportName(s)), true);
const u = X.newState(); u.annotator = "J. Doe/x";
chk("...with the name made safe for a file",
    /^count_check_points_J-Doe-x_/.test(X.exportName(u)), true);

note("");
// The store is filed per study inside the one key, and another study's entry
// is carried through a save untouched.
const other = {_studies: {"/elsewhere": {"x": {annotator: "z", points: {}, done: {}}}}, _tokens: {}};
const o = X.openStore(JSON.stringify(other));
chk("another study's entry is not opened as this one's", o.mine === null, true);
chk("...and is kept", "/elsewhere" in o.store._studies, true);

note("");
// Each annotator's clicks are filed under their own name: a second person
// starts empty, never inherits or relabels the first one's work, and the
// export carries only the person whose name is in the box.
const w = X.newState();
X.useAnnotator(w, "ann");
X.addPoint(w, "cc_M_001", 1, 1);
X.setDone(w, "cc_M_001", true);
X.useAnnotator(w, "bob");
chk("a new name starts with no points", Object.keys(w.points).length, 0);
chk("...and nothing marked done", Object.keys(w.done).length, 0);
chk("...and no undo history from the other person", X.undo(w), false);
X.addPoint(w, "cc_M_002", 7, 7);
const bobCsv = X.toCsv(w).trim().split("\n");
chk("the export carries only the current annotator",
    bobCsv.slice(1).every(l => l.startsWith("bob,")) && bobCsv.length === 2, true);
X.useAnnotator(w, "ann");
chk("switching back restores that annotator's own points",
    JSON.stringify(w.points), JSON.stringify({cc_M_001: [[1, 1]]}));
chk("...and own done marks", !!w.done["cc_M_001"], true);
chk("...without the other person's clicks", "cc_M_002" in w.points, false);
const stored = JSON.parse(JSON.stringify(X.toStored(w)));
chk("the stored entry files work per annotator",
    Object.keys(stored.by).sort().join(","), "ann,bob");
const back = X.fromStored(stored);
chk("...and opens as the last annotator with their work",
    [back.annotator, (back.points.cc_M_001 || []).length], ["ann", 1]);
X.useAnnotator(back, "bob");
chk("...and the other annotator's work is still there",
    (back.points.cc_M_002 || []).length, 1);
const typed = X.newState();
for (const n of ["c", "ca", "cat"]) X.useAnnotator(typed, n);
chk("names passed while typing leave no empty entries",
    Object.keys(X.toStored(typed).by).length, 0);
const old = X.fromStored({annotator: "ann", points: {cc_M_001: [[3, 4]]},
                          done: {cc_M_001: true}});
chk("a store saved before per-annotator filing opens as that annotator's",
    [old.annotator, old.points.cc_M_001.length, !!old.done.cc_M_001], ["ann", 1, true]);
X.useAnnotator(old, "bob");
chk("...and a new name does not inherit it", Object.keys(old.points).length, 0);

note("");
// The name box switches the annotator when the box is committed (Enter or
// leaving it: the "change" event), not on each keystroke; the name is trimmed
// (case still counts).
const cm = X.newState();
X.commitAnnotator(cm, "  ann ");
chk("a committed name is trimmed", cm.annotator, "ann");
X.addPoint(cm, "cc_M_001", 1, 1);
X.commitAnnotator(cm, "ann");
chk("committing the same name again changes nothing", (cm.points.cc_M_001 || []).length, 1);
X.commitAnnotator(cm, "ann  ");
chk("...also with stray spaces", (cm.points.cc_M_001 || []).length, 1);
X.commitAnnotator(cm, "Ann");
chk("names are case-sensitive: Ann is not ann", Object.keys(cm.points).length, 0);
X.commitAnnotator(cm, " ann");
chk("...and going back restores ann's work", (cm.points.cc_M_001 || []).length, 1);
X.commitAnnotator(cm, "   ");
chk("a blank name is no name", cm.annotator, "");
const pageSrc = require("fs").readFileSync(
  require("path").join(__dirname, "build", "count_check.js"), "utf8");
chk("the page commits the name on change, not on input",
    /el\("annotator"\)\.addEventListener\("change"/.test(pageSrc)
    && !/el\("annotator"\)\.addEventListener\("input"/.test(pageSrc), true);

note("");
// The click lands on the crop pixel under the pointer: the canvas has no
// border, and whatever clientLeft/clientTop it has is taken off.
const rect = {left: 10, top: 20, width: 400, height: 300};
chk("click at the canvas origin is crop (0, 0)",
    JSON.stringify(X.clickToCrop(10, 20, rect, 0, 0, 4)), JSON.stringify({x: 0, y: 0}));
chk("click maps by zoom", JSON.stringify(X.clickToCrop(50, 60, rect, 0, 0, 4)),
    JSON.stringify({x: 10, y: 10}));
chk("a border width is taken off", JSON.stringify(X.clickToCrop(51, 61, rect, 1, 1, 4)),
    JSON.stringify({x: 10, y: 10}));

done();
