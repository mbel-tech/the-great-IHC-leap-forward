// An interpolated plate counts as ASSIGNED. With Interpolate plates on, a
// section between (or past) anchors is treated as having its plate: the strip
// draws it as assigned (still marked as interpolated), Guided walks its ROIs
// straight away, the plate button says so, and it is counted with the assigned
// sections. It keeps following its anchors until the operator touches it.
// Drawing on it freezes it on that plate AND keeps the plate_interpolated flag;
// stepping the plate or pressing a makes it the operator's own (flag 0).

const { env, load, chk, note, done } = require("./harness");
const { els, blobs } = env;

const X = load(`{DATA, PLATES, S, st, rows, select, exportCsv, cellClass, cellTag,
  onSlideUser, stepPlate, markAssigned, undoLast, render, save, status, counts,
  interpAll, interpPlate, isInterp, interpToggle, hasPlateWork, gWaits, gSync,
  unassignPlate,
  get gTarget(){return gTarget},
  set active(v){active=v}, get active(){return active}}`);

els["animal"].value = "AN207";
els["marker"].value = "AF568";
X.render();
const U = X.rows().map(d => d.uid);
const PA = 20, PB = 29;
X.select(U[0], true); X.active = U[0]; X.onSlideUser(PA);
X.select(U[9], true); X.active = U[9]; X.onSlideUser(PB);

note("\nInterpolate plates off: nothing changes\n");
X.select(U[4], true); X.active = U[4];
chk("Guided waits on an unassigned section", X.gWaits(), true);
chk("the strip shows no plate", X.cellClass(U[4]).split(" ").includes("plateonly"), false);

note("\nInterpolate plates on: interpolated = assigned\n");
X.interpToggle(true);
X.select(U[4], true); X.active = U[4]; X.status();
chk("(it is interpolated)", X.isInterp(U[4]), true);
chk("the strip draws it as assigned", X.cellClass(U[4]).split(" ").includes("plateonly"), true);
chk("...still marked interpolated", X.cellClass(U[4]).split(" ").includes("interp"), true);
chk("Guided does not wait on it", X.gWaits(), false);
X.gSync();
chk("...and walks the plate's ROIs (when the plate has any)",
    X.gTarget === 0 || X.gTarget > 0, true);
chk("the plate button says assigned (interpolated)",
    els["assignBtn"].textContent, "Plate assigned (interpolated)");
X.counts();
chk("it is counted with the assigned sections", +els["nassign"].textContent >= 8, true);
chk("...and nothing is written to its record yet", X.hasPlateWork(X.S[U[4]]), false);

note("\nit follows its anchors until touched\n");
X.select(U[9], true); X.active = U[9]; X.onSlideUser(PB + 2);
chk("moving an anchor moves it", X.interpPlate(U[4]) > 24, true);
X.select(U[9], true); X.active = U[9]; X.onSlideUser(PB);

note("\ndrawing on it keeps the plate and the flag\n");
X.select(U[4], true); X.active = U[4];
const p4 = X.interpPlate(U[4]);
X.st(U[4]).polys = [{region: "Dl", v: [0, 0, 10, 0, 10, 10]}];
X.save();
chk("it has its plate now", X.S[U[4]].plate, p4);
chk("...recorded as interpolated", X.S[U[4]].interp, "even");
chk("...and is no longer a live suggestion", X.isInterp(U[4]), false);
X.select(U[9], true); X.active = U[9]; X.onSlideUser(PB + 2);
chk("moving an anchor no longer moves it", X.S[U[4]].plate, p4);
X.select(U[9], true); X.active = U[9]; X.onSlideUser(PB);
blobs.length = 0;
X.exportCsv();
let pl = blobs[0].split("\n").filter(Boolean).map(l => l.split(","));
let col = n => pl[0].indexOf(n), row = u => pl.slice(1).find(r => r[0] === u);
chk("export: flagged interpolated", row(U[4])[col("plate_interpolated")], "1");
chk("...spacing says it was kept", row(U[4])[col("interp_spacing")], "even+kept");
chk("...on its plate", row(U[4])[col("plate_id")], X.PLATES[p4].id);
chk("a plain suggestion is still exported as before",
    row(U[5])[col("interp_spacing")], "even");

note("\nstepping the plate makes it the operator's own\n");
X.select(U[4], true); X.active = U[4];
X.stepPlate(1);
chk("the flag is gone", X.S[U[4]].interp, undefined);
blobs.length = 0;
X.exportCsv();
pl = blobs[0].split("\n").filter(Boolean).map(l => l.split(","));
chk("export: 0", row(U[4])[col("plate_interpolated")], "0");
X.undoLast();
chk("undo brings the flag back", X.S[U[4]].interp, "even");

note("\na confirms a kept plate rather than taking it back\n");
X.select(U[4], true); X.active = U[4];
X.markAssigned();
chk("the flag is gone", X.S[U[4]].interp, undefined);
chk("...the plate stays", X.S[U[4]].plate, p4);
chk("...assigned", X.S[U[4]].assigned, true);
X.undoLast();
chk("undo brings the flag back", X.S[U[4]].interp, "even");

note("\na on a live interpolated plate keeps it (flag 0)\n");
X.select(U[6], true); X.active = U[6];
X.markAssigned();
chk("assigned", X.S[U[6]].assigned, true);
chk("...as the operator's own", X.S[U[6]].interp, undefined);

note("\nswitched off again\n");
X.interpToggle(false);
chk("a section with nothing on it waits again", (X.select(U[7], true), X.active = U[7], X.gWaits()), true);
chk("a kept one keeps its plate", X.S[U[4]].plate, p4);

done();
