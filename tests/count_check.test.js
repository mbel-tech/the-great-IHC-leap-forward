// 05e count check page: points, removal, undo, progress and the export.

const { env, load, chk, note, done } = require("./harness");
const { store, blobs } = env;

const X = load(`{KEY, STUDY, DATA, newState, addPoint, removeNear, undo, progress, toCsv,
  exportName, openStore, setDone}`, "count_check");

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

done();
