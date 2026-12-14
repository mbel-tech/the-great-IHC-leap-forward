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
  cutLine, cutHalves, render, isExcl,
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
chk("...and nothing is asked yet", els.cutAsk.style.display, "none");
X.cutAdd(W - 2, 390);
chk("edge to edge is a cut", X.cutValid(), true);
chk("...and Cut in two is on", els.cutApply.disabled, false);
X.cutCancel(); X.toggleCutMode();
for(const [x, y] of [[0, 100], [400, 500], [400, 100], [200, 500], [W, 300]]) X.cutAdd(x, y);
chk("a line that crosses itself is not a cut", X.cutValid(), false);
X.cutCancel();

note("--- two points inside the picture ---");
X.toggleCutMode();
X.cutAdd(300, 384); X.cutAdd(468, 384);
chk("are a cut", X.cutValid(), true);
chk("...the line carried on to both edges", JSON.stringify(X.cutLine(X.cutPts, W, W)),
    JSON.stringify([[0, 384], [W, 384]]));
chk("a slanted one follows its own direction",
    JSON.stringify(X.cutLine([[100, 100], [200, 200]], W, W)), JSON.stringify([[0, 0], [W, W]]));
chk("...and a bend in the middle is kept",
    JSON.stringify(X.cutLine([[100, 300], [384, 350], [600, 300]], W, W)),
    JSON.stringify([[0, 300 - 100 * 50 / 284], [384, 350], [W, 300 - 168 * 50 / 216]]));
chk("the question shows on the picture as soon as the line is a cut",
    els.cutAsk.style.display, "");
chk("...naming the section", els.cutAskText.innerHTML.includes(uids[0]), true);
const [h1, h2] = X.cutHalves([[0, 384], [W, 384]], W, W);
chk("half 1 is the upper one", Math.max(...h1.map(p => p[1])), 384);
chk("...half 2 the lower", Math.min(...h2.map(p => p[1])), 384);
const [l1] = X.cutHalves([[300, 0], [300, W]], W, W);
chk("for an upright cut half 1 is the left one", Math.max(...l1.map(p => p[0])), 300);
X.cutCancel();
chk("leaving the mode takes the question away", els.cutAsk.style.display, "none");

note("--- Cut in two ---");
global.confirm = () => { throw new Error("no browser pop-up: the question is on the page"); };
Object.assign(X.st(uid), {fav: true, hard: true});
X.save();
chk("the section had curation", filed(X.KEY)[uid].fav, true);
X.toggleCutMode();
X.cutAdd(300, 300); X.cutAdd(468, 312);
key({key: "Enter"});
chk("Enter answers yes: the extended line is saved, in the canonical frame",
    JSON.stringify(filed(CUTS)[uid]),
    JSON.stringify({ask: "cut", clicks: [[0, 92.857], [256, 111.143]], frame: "0|0|0",
                    size: [256, 256]}));
// 04l's "fr" for the section: 04y refuses the cut if the picture's reformat changes.
chk("the curation went to the backup", filed(BACKUPS)[uid].fav, true);
chk("...and out of the curation", filed(X.KEY)[uid], undefined);
chk("the mode ends", X.cutMode, false);
chk("the section says the cut is waiting", /cut pending/.test(els.cutInfo.innerHTML), true);
chk("...outside the app it names the command",
    /04y_split_scenes\.py --apply/.test(els.cutInfo.innerHTML), true);
chk("...and offers Undo cut", els.cutUndoBtn.style.display, "");
const strip = els.strip.innerHTML;
chk("the strip shows the two halves at once", (strip.match(/data-half="[12]"/g) || []).length, 2);
chk("...each showing only its side of the picture", (strip.match(/clip-path:polygon\(/g) || []).length, 2);
chk("...marked as being made", /being made/.test(strip), true);
chk("...in place of the whole section",
    (strip.match(new RegExp(`data-uid="${uid}"`, "g")) || []).length, 2);
chk("the uncut original is excluded at once", X.isExcl(uid), true);
global.confirm = () => true;

note("--- Undo cut ---");
X.select(uid, true);
X.undoCut();
chk("the ask is gone", filed(CUTS)[uid], undefined);
chk("...the original is no longer excluded", X.isExcl(uid), false);
chk("...and the section is whole in the strip again", /data-half=/.test(els.strip.innerHTML), false);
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
