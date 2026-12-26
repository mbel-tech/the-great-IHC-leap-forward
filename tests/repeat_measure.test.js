// The repeat check as a measuring tool (CURATION FEEDBACK block of
// roi_curator_page.html).
//
// What is pinned here:
//   - the distance between two outlines' edges (mean and largest gap);
//   - a list of sections chosen for the check: kept per study, and when it has
//     any, the check runs on exactly those and not on a random five;
//   - a finished pair is saved with its section, edge distance, area ratio and
//     the second outline, in the check's own key - never in the curation;
//   - no atlas proposal is offered on a section while it is being redrawn;
//   - the results can be saved as a table.

const { env, load, chk, note, done } = require("./harness");
const { els, store, blobs } = env;

const X = load(`{KEY, STUDY, PLATES, S, st, rows, select, status, onSlideUser, secDown, drawSec,
  skipRoi, polysOf, exportCsv, outlineSetAuto, proposalsFor, polyEdgeDist,
  fbDecided, fbSetOpt, fbRepeatStart, fbRepeatStop, fbRepOn, fbReps,
  fbRepList, fbRepListToggle, fbRepeatRows, fbRepeatSave, fbRepeatResults,
  get FB_REP(){return FB_REP}, set FB_REPS(v){FB_REPS=v},
  get gTarget(){return gTarget},
  set SEL(v){SEL=v},
  get proposalsOn(){return proposalsOn}, set proposalsOn(v){proposalsOn=v},
  get propsEnabled(){return propsEnabled}, set propsEnabled(v){propsEnabled=v},
  set active(v){active=v}, get active(){return active}}`);

note("\nthe distance between two outlines\n");
const sq = (x, y, w) => [x, y, x + w, y, x + w, y + w, x, y + w];
const same = X.polyEdgeDist(sq(0, 0, 100), sq(0, 0, 100));
chk("the same outline twice: no gap", [same.mean, same.max].map(v => +v.toFixed(3)).join(), "0,0");
const moved = X.polyEdgeDist(sq(0, 0, 100), sq(10, 0, 100));
chk("moved 10 sideways: the largest gap is 10", Math.abs(moved.max - 10) < 0.6, true);
chk("...and the mean gap is between 0 and 10", moved.mean > 2 && moved.mean < 8, true);
const inner = X.polyEdgeDist(sq(0, 0, 100), sq(20, 20, 60));
chk("one inside the other, 20 in from every side: mean about 20", Math.abs(inner.mean - 20) < 2, true);
chk("it is the same both ways round",
    X.polyEdgeDist(sq(10, 0, 100), sq(0, 0, 100)).mean.toFixed(4), moved.mean.toFixed(4));
chk("a ring too short to be a shape gives no number", X.polyEdgeDist([0, 0, 1, 1], sq(0, 0, 9)), null);

const pi = X.PLATES.findIndex(P => (P.sil || []).length >= 3
  && P.hulls.filter(h => h.region === "Dl").length === 2);
const P = X.PLATES[pi];
els["animal"].value = "AN207";
els["marker"].value = "AF568";
const R = X.rows();
const [u1, u2, u3] = R.map(d => d.uid);
const study = k => { const v = store[k]; return v ? (JSON.parse(v)._studies || {})[X.STUDY] : undefined; };
const open = uid => { X.select(uid, true); X.active = uid; X.onSlideUser(pi); X.drawSec(); };
const click = (cx, cy) => X.secDown({clientX: cx, clientY: cy, button: 0, preventDefault(){}});
const square = (x0, y0, w) => { click(x0, y0); click(x0 + w, y0); click(x0 + w, y0 + w); click(x0, y0 + w); click(x0, y0); };
const finish = () => { let k = 0; while(X.gTarget && k++ < 200){ if(k === 1) square(100, 100, 80); else X.skipRoi(); } };

X.SEL = ["Dl"];
for(const u of [u1, u2, u3]){ open(u); square(100, 100, 80); finish(); }
chk("three sections are finished", [u1, u2, u3].every(u => X.fbDecided(u)), true);
X.fbSetOpt("repeat", true);

note("\na chosen list of sections\n");
chk("the list starts empty", X.fbRepList().length, 0);
chk("a finished section can be put on it", X.fbRepListToggle(u2), true);
chk("...and is then on it", X.fbRepList().join(), u2);
chk("...kept in the check's own key, filed per study", ((study(X.KEY + "_repeat") || {}).list || []).join(), u2);
const unfinished = R.map(d => d.uid).find(u => !X.fbDecided(u));
chk("a section that is not finished cannot be", unfinished ? X.fbRepListToggle(unfinished) : false, false);
chk("pressing again takes it off", (X.fbRepListToggle(u2), X.fbRepList().length), 0);
X.fbRepListToggle(u2); X.fbRepListToggle(u3);
X.select(u2, true); X.active = u2; X.status();
chk("on a listed section the button offers to take it off", els["fbRepListBtn"].textContent, "Take section off repeat list");
X.select(u1, true); X.active = u1; X.status();
chk("...and on any other, to add it", els["fbRepListBtn"].textContent, "Add section to repeat list");
X.FB_REPS = undefined;                         // as a fresh page reads the key again
chk("the list survives a reload", X.fbRepList().slice().sort().join(), [u2, u3].sort().join());
const exportBefore = (() => { const n = blobs.length; X.exportCsv(); return blobs.slice(n).join("\n@@\n"); })();
chk("an export holds the regions", exportBefore.includes("Dl"), true);
chk("with a list, the check runs on exactly those sections",
    (X.fbRepeatStart(), X.FB_REP.batch.slice().sort().join()), [u2, u3].sort().join());

note("\nno atlas proposal while a section is being redrawn\n");
const first = X.FB_REP.batch[0];
const ring = P.sil.map(([x, y]) => [80 + x * 560, 90 + y * 560 * P.h / P.w]);
X.propsEnabled = true; X.proposalsOn = true;
X.outlineSetAuto(first, {rings: [ring], size: [768, 768]});
chk("the open repeat section shows none of your outlines", X.polysOf(X.st(first)).length, 0);
chk("...and gets no proposal either", X.proposalsFor(first).length, 0);

note("\nwhat a finished pair keeps\n");
const before = JSON.stringify([X.S[u2], X.S[u3]]);
// What an export holds, as text: the harness keeps each written file's content.
const exported = () => { const n = blobs.length; X.exportCsv(); return blobs.slice(n).join("\n@@\n"); };
for(let i = 0; i < 2 && X.fbRepOn(); i++){
  X.drawSec();
  square(110, 100, 80);                       // the same square, 10 px to the right
  let k = 0; while(X.fbRepOn() && X.gTarget && X.active === X.FB_REP.batch[i] && k++ < 50) X.skipRoi();
}
if(X.fbRepOn()) X.fbRepeatStop(true);
chk("the curation is as it was", JSON.stringify([X.S[u2], X.S[u3]]), before);
chk("once the check is over the proposals are back", X.proposalsFor(first).length > 0, true);
const run = X.fbReps().runs[X.fbReps().runs.length - 1];
chk("one pair per redrawn region", run.pairs.length, 2);
const p0 = run.pairs[0];
chk("a pair names its section", [u2, u3].includes(p0.uid), true);
chk("...keeps the overlap as before", p0.dice > 0.7 && p0.dice < 1, true);
chk("...the mean edge distance, in picture pixels", p0.dist > 0 && p0.dist < p0.dist_max, true);
chk("...the largest gap", p0.dist_max > 0, true);
chk("...the area of the second outline over the first", Math.abs(p0.area_ratio - 1) < 0.02, true);
chk("...the second outline itself, with the picture size it was drawn on",
    Array.isArray(p0.v) && p0.v.length >= 6 && p0.frame > 0, true);
chk("...and micrometres only when the section's scale is known", p0.um === null || p0.um > 0, true);
chk("an export after the check is the export from before it", exported(), exportBefore);

note("\nthe results as a table\n");
const T = X.fbRepeatRows();
chk("a header and one row per pair of every run", T.length, 1 + X.fbReps().runs.reduce((n, r) => n + r.pairs.length, 0));
chk("the header names the columns",
    T[0].join(), "run_at,scene_uid,region,part,dice,edge_mean_px,edge_max_px,edge_mean_um,edge_max_um,area_ratio");
chk("no row carries an animal's group or a count", /group|treat|nuclei|count/i.test(JSON.stringify(T)), false);
const nb = blobs.length;
X.fbRepeatSave();
chk("Save results writes the table", blobs.slice(nb).some(b => b.startsWith("run_at,scene_uid,region")), true);
X.fbRepeatResults();
chk("the results window shows the edge distance", els["fbDlgBody"].innerHTML.includes("Edge distance"), true);
chk("...and names no section or animal", /AN207/.test(els["fbDlgBody"].innerHTML), false);

note("\nresults from before this change still open\n");
X.fbReps().runs.unshift({at: "2026-12-01T10:00:00.000Z", sections: 1, pairs: [{region: "Dl", dice: 0.9}]});
X.fbRepeatResults();
chk("an old run is listed", els["fbDlgBody"].innerHTML.includes("2026-12-01"), true);
chk("...and its row in the table has blanks where it kept nothing",
    X.fbRepeatRows()[1].join(), "2026-12-01T10:00:00.000Z,,Dl,,0.9,,,,,");

done();
