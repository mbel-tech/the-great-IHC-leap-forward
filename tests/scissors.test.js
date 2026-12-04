// Scissors: cut a section that holds two tissue sections into two.
//
// The page only records what the operator asked for - the clicks of the cut
// line, in the canonical frame, under ls_roi_curator_v1_cuts - and sets the
// section's curation aside under ls_roi_curator_v1_cut_backups, because both
// halves start blank (the owner's choice). 04y_split_scenes.py makes the cut
// on disk. A study that never cut anything exports exactly what it did before.

const { env, load, chk, note, done } = require("./harness");
const { store, els, blobs } = env;

const X = load(`{KEY, STUDY, S, st, rows, select, save, exportCsv, secDown,
  toggleCutMode, cutAdd, cutUndo, cutApply, cutCancel, cutValid, undoCut, HAS_SPLITS,
  get cutMode(){return cutMode}, get cutPts(){return cutPts},
  set active(v){active=v}, get active(){return active}}`);

const filed = k => ((JSON.parse(store[k] || "{}")._studies || {})[X.STUDY]);
const CUTS = "ls_roi_curator_v1_cuts", BACKUPS = "ls_roi_curator_v1_cut_backups";
const key = e => env.fire("keydown", Object.assign(
  {preventDefault(){}, target: {tagName: "CANVAS"}}, e));

const uids = X.rows().map(r => r.uid);
const uid = uids[0];
X.select(uid, true);
const W = 768;                        // the stub's picture size: a composite, 3x the grid

note("--- the mode ---");
chk("off at first", X.cutMode, false);
key({key: "c"});
chk("c turns Scissors on", X.cutMode, true);
X.secDown({button: 0, clientX: 100, clientY: 100, preventDefault(){}});
chk("a click on the section adds a point", X.cutPts.length, 1);
key({key: "Backspace"});
chk("Backspace takes the last point back", X.cutPts.length, 0);
key({key: "Escape"});
chk("Escape leaves the mode", X.cutMode, false);
chk("...and drops the line", X.cutPts.length, 0);

note("--- a valid line ---");
X.toggleCutMode();
X.cutAdd(3, 400);                     // within the snap distance of the left edge
chk("a point near the edge snaps onto it", X.cutPts[0][0], 0);
chk("one point is not a cut", X.cutValid(), false);
X.cutAdd(400, 380);
chk("a line that stops inside the picture is not a cut", X.cutValid(), false);
chk("...and Cut in two is off", els.cutApply.disabled, true);
X.cutAdd(W - 2, 390);
chk("edge to edge is a cut", X.cutValid(), true);
chk("...and Cut in two is on", els.cutApply.disabled, false);
X.cutUndo(); X.cutUndo(); X.cutAdd(W, 390);
chk("two clicks edge to edge are a cut too", X.cutValid(), true);
X.cutCancel(); X.toggleCutMode();
for(const [x, y] of [[0, 100], [400, 500], [400, 100], [200, 500], [W, 300]]) X.cutAdd(x, y);
chk("a line that crosses itself is not a cut", X.cutValid(), false);
X.cutCancel();

note("--- Cut in two ---");
X.toggleCutMode();
X.cutAdd(0, 300); X.cutAdd(W, 330);
let asked = "";
global.confirm = t => { asked = t; return false; };
X.cutApply();
chk("asks first", asked,
    `Cut ${uid} into two sections? Its regions, plate and flags will be set aside`
    + " in a backup and both halves start blank.");
chk("...and a No changes nothing", filed(CUTS), undefined);
global.confirm = () => true;
Object.assign(X.st(uid), {fav: true, hard: true});
X.save();
chk("the section had curation", filed(X.KEY)[uid].fav, true);
X.cutApply();
chk("the clicks are saved, in the canonical frame",
    JSON.stringify(filed(CUTS)[uid]), JSON.stringify({ask: "cut", clicks: [[0, 100], [256, 110]], frame: "0|0|0"}));
// 04l's "fr" for the section: 04y refuses the cut if the picture's reformat changes.
chk("the curation went to the backup", filed(BACKUPS)[uid].fav, true);
chk("...and out of the curation", filed(X.KEY)[uid], undefined);
chk("the mode ends", X.cutMode, false);
chk("the section says the cut is waiting", /cut pending/.test(els.cutInfo.innerHTML), true);
chk("...outside the app it names the command",
    /04y_split_scenes\.py --apply/.test(els.cutInfo.innerHTML), true);
chk("...and offers Undo cut", els.cutUndoBtn.style.display, "");

note("--- Undo cut ---");
X.select(uid, true);
X.undoCut();
chk("the ask is gone", filed(CUTS)[uid], undefined);
chk("the curation is back", filed(X.KEY)[uid].fav, true);
chk("...and out of the backup", filed(BACKUPS)[uid], undefined);

note("--- no order of actions loses curation ---");
const u2 = uids[1];
X.select(u2, true);
Object.assign(X.st(u2), {rot: 12});          // a tilt only: not "ROI work", still curation
X.save();
X.toggleCutMode(); X.cutAdd(0, 300); X.cutAdd(W, 330); X.cutApply();
chk("a record with only a tilt is backed up too", filed(BACKUPS)[u2] && filed(BACKUPS)[u2].rot, 12);
X.toggleCutMode();
chk("no second cut while one is pending", X.cutMode, false);
Object.assign(X.st(u2), {fav: true}); X.save();   // curated again while pending
X.undoCut();
chk("Undo cut keeps the backup it could not put back",
    filed(BACKUPS)[u2] && filed(BACKUPS)[u2].rot, 12);
chk("...and the new curation", filed(X.KEY)[u2].fav, true);

note("--- exports of a study with no cut ---");
chk("this study has no cut", X.HAS_SPLITS, false);
blobs.length = 0; X.exportCsv();
const head = blobs.slice(0, 3).map(t => t.split("\n")[0]);
chk("no split columns in any export", head.some(h => /split_of|split_part/.test(h)), false);

done();
