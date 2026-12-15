// Plates between anchors: the operator gives a few sections a plate and every
// section between two of them is offered the plate at its share of the way, in
// atlas depth. Pinned here: the rule itself (sharing and skipping, either
// direction, uneven atlas spacing, excluded positions, barriers), that a
// suggestion is never a decision until a gesture makes it one, that it follows
// its anchors live, and that an export without suggestions is unchanged while
// one with them carries them only in columns of their own.

const { env, load, chk, note, done } = require("./harness");
const { els, blobs } = env;

const X = load(`{DATA, PLATES, S, st, rows, select, exportCsv, cellClass, cellTag,
  onSlideUser, stepPlate, markAssigned, toggleExcl, toggleFav, undoLast, render,
  interpolatePlates, plateDepths, interpAll, interpPlate, isInterp, interpToggle,
  shotPick, hasPlateWork, moveSection, resetOrder, railToggle, unassignPlate, plateLabel,
  set active(v){active=v}, get active(){return active}}`);

// ---- the rule, on its own ----------------------------------------------------
note("\nthe rule\n");
const ser = (plates, extra = {}) => plates.map((p, i) =>
  Object.assign({uid: "u" + i, plate: p, skip: false, barrier: false}, extra[i] || {}));
const even = n => Array.from({length: n}, (_, i) => i);
const fill = (list, depth) => {
  const got = X.interpolatePlates(list, depth || even(40));
  return list.map(x => x.plate !== null ? x.plate : (x.uid in got ? got[x.uid] : "-")).join(" ");
};
chk("more sections than plates share plates evenly",
    fill(ser([12, null, null, null, null, null, null, null, null, 16])),
    "12 12 13 13 14 14 15 15 16 16");
chk("fewer sections than plates skip plates evenly",
    fill(ser([12, null, null, 24])), "12 16 20 24");
chk("the same anchors the other way round fill the mirror image",
    fill(ser([16, null, null, null, null, null, null, null, null, 12])),
    "16 16 15 15 14 14 13 13 12 12");
chk("an excluded section takes a place but no plate",
    fill(ser([10, null, null, 13], {1: {skip: true}})), "10 - 12 13");
chk("nothing outside the first and last anchor",
    fill(ser([null, 10, null, 12, null])), "- 10 11 12 -");
chk("a barrier stops the fill across it",
    fill(ser([10, null, null, 20, null, 30], {3: {plate: null, barrier: true}})), "10 - - - - 30");
// Atlas sections 0, 1, 2, 10 (a gap after the third plate): a section halfway
// between plate 0 and plate 3 is at depth 5, nearest plate 2 (depth 2) rather
// than the plate-number answer.
chk("uneven atlas spacing is followed in depth",
    fill(ser([0, null, 3]), [0, 1, 2, 10]), "0 2 3");
chk("a plate with no image is never suggested",
    fill(ser([0, null, 2]), [0, null, 2]), "0 2 2");
{
  // A subset build: sections 3-8 are not in this page. Positions are section
  // numbers, so 2 and 9 still sit one step from their anchors.
  const got = X.interpolatePlates([
    {uid: "a", plate: 20, pos: 1}, {uid: "b", plate: null, pos: 2},
    {uid: "c", plate: null, pos: 9}, {uid: "d", plate: 29, pos: 10}], even(40));
  chk("positions are section numbers, so a subset build still spaces right",
      got.b + " " + got.c, "21 28");
}
chk("depths come from level when every plate has one",
    JSON.stringify(X.plateDepths([{level: 23}, {level: 31}, {level: 33, missing: 1}])), "[23,31,null]");
chk("...and are the index when any plate has none",
    JSON.stringify(X.plateDepths([{level: 23}, {}, {level: 33}])), "[0,1,2]");

// ---- in the page ---------------------------------------------------------------
els["animal"].value = "AN207";
els["marker"].value = "AF568";
X.render();
const list = X.rows();
chk("the synthetic animal has a long enough series", list.length >= 10, true);
const U = list.map(d => d.uid);
const ix = id => X.PLATES.findIndex(P => P.id === id);
const PA = 20, PB = 29;   // nine plates over the first ten sections

note("\nno anchors: nothing changes\n");
blobs.length = 0;
X.exportCsv();
const head0 = blobs[0].split("\n")[0];
chk("no suggestion anywhere", Object.keys(X.interpAll()).length, 0);
chk("the export header is the old one", head0.includes("plate_interpolated"), false);

note("\ntwo anchors, before the button is pressed\n");
X.select(U[0], true); X.active = U[0]; X.onSlideUser(PA);
X.select(U[9], true); X.active = U[9]; X.onSlideUser(PB);
chk("off until pressed: no suggestion", X.isInterp(U[4]), false);
chk("...and the button says off", els["interpBtn"].textContent, "Interpolate plates");
blobs.length = 0;
X.exportCsv();
const headAnch = blobs[0].split("\n")[0];
chk("...and the export has the old shape", headAnch, head0);

note("\npressing Interpolate plate assignment\n");
X.interpToggle();
chk("the button says on", els["interpBtn"].textContent, "Interpolate plates");
chk("...and is pressed", els["interpBtn"].getAttribute("aria-pressed"), "true");
chk("the anchors are decisions", X.hasPlateWork(X.S[U[0]]) && X.hasPlateWork(X.S[U[9]]), true);
chk("every section between them is suggested", U.slice(1, 9).every(X.isInterp), true);
chk("...one plate per step", U.slice(1, 9).map(X.interpPlate).join(" "), "21 22 23 24 25 26 27 28");
chk("nothing past the last anchor", X.isInterp(U[10]), false);
chk("the strip draws it dashed", X.cellClass(U[4]).split(" ").includes("interp"), true);
chk("...and names the plate", X.cellTag(U[4]).replace("&#8776;", "~"), "~Plate " + +X.PLATES[24].id.replace(/\D/g, ""));
chk("the plate panel says Plate N, not the id", X.plateLabel("plate_020"), "Plate 20");
chk("...an id of another shape as it is", X.plateLabel("Tel_3b"), "Tel_3b");

note("\nopening a suggested section\n");
X.select(U[4], true); X.active = U[4];
chk("the slider goes to the suggestion", +els["slider"].value, 24);
chk("...without making it a decision", X.hasPlateWork(X.S[U[4]]), false);
chk("...so it is still a suggestion", X.isInterp(U[4]), true);

note("\nan anchor moves: the suggestions follow\n");
X.select(U[9], true); X.active = U[9]; X.onSlideUser(PA + 18);
chk("the suggestions are redone", X.interpPlate(U[4]), PA + 8);

note("\nan excluded section in the gap\n");
X.select(U[2], true); X.active = U[2]; X.toggleExcl();
chk("it gets no plate", X.isInterp(U[2]), false);
chk("...but still counts as a position", X.interpPlate(U[4]), PA + 8);
X.toggleExcl();

note("\nstepping the plate on a suggestion makes it yours\n");
X.select(U[5], true); X.active = U[5];
const at5 = X.interpPlate(U[5]);
X.stepPlate(1);
chk("it is a decision now", X.hasPlateWork(X.S[U[5]]), true);
chk("...on the stepped plate", X.S[U[5]].plate, at5 + 1);
chk("...and an anchor for its neighbours", X.interpPlate(U[4]) <= at5 + 1, true);
X.undoLast();
chk("undo puts the suggestion back", X.isInterp(U[5]), true);

note("\nkeeping a suggestion that moved since the section was opened\n");
{
  X.select(U[6], true); X.active = U[6];
  const shown = X.interpPlate(U[6]);
  // Another tab moves the far anchor: the suggestion changes under the open section.
  X.S[U[9]].plate += 2; X.S[U[9]].plate_id = X.PLATES[X.S[U[9]].plate].id;
  const now = X.interpPlate(U[6]);
  chk("(the suggestion did move)", now !== shown, true);
  X.markAssigned();
  chk("a keeps the suggestion the strip shows now", X.S[U[6]].plate, now);
  X.undoLast();
  X.S[U[9]].plate -= 2; X.S[U[9]].plate_id = X.PLATES[X.S[U[9]].plate].id;
}

note("\nthe export\n");
X.select(U[3], true); X.active = U[3]; X.toggleFav();
blobs.length = 0;
X.exportCsv();
const pl = blobs[0].split("\n").filter(Boolean).map(l => l.split(","));
const col = n => pl[0].indexOf(n);
const row = u => pl.slice(1).find(r => r[0] === u);
chk("the header gains two trailing columns", pl[0].slice(-2).join(","), "plate_interpolated,interp_spacing");
chk("...and starts as it always did", pl[0].slice(0, -2).join(","), head0);
const P6 = X.PLATES[X.interpPlate(U[6])];
chk("a suggested-only section has a row", !!row(U[6]), true);
chk("...exported as a normal assignment: plate_id", row(U[6])[col("plate_id")], P6.id);
chk("...plate_index", row(U[6])[col("plate_index")], String(X.interpPlate(U[6])));
chk("...the plate's own fingerprint", row(U[6])[col("plate_fp")], P6.fp || "");
chk("...status plate_only", row(U[6])[col("status")], "plate_only");
chk("...flagged as interpolated", row(U[6])[col("plate_interpolated")], "1");
chk("...with the spacing it was made with", row(U[6])[col("interp_spacing")], "even");
chk("...and nothing written to the store", X.hasPlateWork(X.S[U[6]]), false);
chk("a favourite in the gap goes out on its suggested plate",
    row(U[3])[col("plate_id")], X.PLATES[X.interpPlate(U[3])].id);
chk("...flagged", row(U[3])[col("plate_interpolated")], "1");
chk("...and still a favourite", row(U[3])[col("favorite")], "1");
chk("an anchor's row is not flagged", row(U[0])[col("plate_interpolated")], "0");
chk("...and has its plate as before", row(U[0])[col("plate_id")], X.PLATES[PA].id);
chk("a section past the last anchor has no row", !!row(U[11]), false);

note("\nShotgun\n");
const pick = X.shotPick();
// The synthetic study may have no treatment groups, so the favourite can land
// in noGroup; what matters is that it is not refused for having no plate.
chk("a favourite with a suggestion is not refused for want of a plate",
    pick.noPlate.includes(U[3]), false);
const it = pick.take.find(t => t.d.uid === U[3]);
if(it) chk("...and goes in on its suggested plate", it.s.plate, X.interpPlate(U[3]));
chk("...without writing it to the record", X.hasPlateWork(X.S[U[3]]), false);

note("\na section moved by hand in the strip\n");
{
  // Move the section suggested between the anchors one place later: it swaps
  // positions with its neighbour, and so swaps suggestions with it.
  const before = [X.interpPlate(U[4]), X.interpPlate(U[5])];
  X.select(U[4], true); X.active = U[4];
  X.moveSection(1);
  chk("the suggestions follow the new order",
      [X.interpPlate(U[5]), X.interpPlate(U[4])].join(" "), before.join(" "));
  X.select(U[4], true); X.active = U[4];
  X.resetOrder();
  chk("...and the scanner order brings them back",
      [X.interpPlate(U[4]), X.interpPlate(U[5])].join(" "), before.join(" "));
}

note("\nswitched off\n");
X.interpToggle(false);
chk("no suggestions", X.isInterp(U[4]), false);
blobs.length = 0;
X.exportCsv();
chk("...and the export is the old shape again", blobs[0].split("\n")[0], head0);
X.interpToggle(true);
chk("back on", X.isInterp(U[4]), true);

note("\na plate the atlas no longer vouches for is a barrier\n");
X.S[U[9]].verified = "gone";
chk("no suggestion across it", X.isInterp(U[4]), false);
delete X.S[U[9]].verified;

note("\na again takes a plate back\n");
{
  X.select(U[7], true); X.active = U[7];
  X.markAssigned();
  chk("a keeps the suggestion as a decision", X.S[U[7]].assigned && X.S[U[7]].verified, "ok");
  X.markAssigned();
  chk("a second a takes it back", X.S[U[7]].assigned, false);
  chk("...no plate named any more", X.S[U[7]].plate_id, undefined);
  chk("...so it is a suggestion again", X.isInterp(U[7]), true);
  X.undoLast();
  chk("undo puts the decision back", X.S[U[7]].assigned, true);
  chk("double-click in the strip does the same", X.unassignPlate(U[7]), true);
  X.select(U[8], true); X.active = U[8]; X.markAssigned();
  X.S[U[8]].pairs = [[1, 1, 2, 2, 0, 5]];
  chk("a section with landmarks keeps its plate", X.unassignPlate(U[8]), false);
  chk("...still assigned", X.S[U[8]].assigned, true);
  X.S[U[8]].pairs = []; X.unassignPlate(U[8]);
}

note("\nthe tool panel can be put away\n");
X.railToggle(false);
chk("hidden", global.document.body.classList.contains("rail-off"), true);
X.railToggle();
chk("...and back", global.document.body.classList.contains("rail-off"), false);

done();
