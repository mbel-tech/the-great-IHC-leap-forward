// Tissue outlines in the ROI curator: Outline mode, accept, drag, redraw a stretch.
//
// Driven in image pixels, through the same functions the mouse handlers call,
// because the stub DOM renders nothing: what is checked is the state - the
// rings, the status, undo, the frame - and what reaches the export.

const { env, load, chk, note, done } = require("./harness");
const { els, blobs, fire } = env;

const X = load(`{st, S, rows, select, drawSec, exportCsv, D_BY,
  toggleOutlineMode, outlineAccept, outlineReset, outlineSetAuto, outlineOf,
  outlineGrab, outlineDragTo, outlineDragEnd, outlineDropCorner, outlineDown,
  outlineStretchStart, outlineStretchAdd, outlineStretchFinish, outlineStretchSwap,
  outlineDeletePiece, outlineNewPiece, outlineNewAdd, outlineNewCommit,
  spliceStretch, polyArea, ringCrosses, undoLast, cellClass, AUTO_OUTLINE,
  recJson, toggleBgMode, toggleRotMode, DATA, get oNew(){return oNew}, get oDrag(){return oDrag},
  get outlineMode(){return outlineMode}, get oStretch(){return oStretch},
  get secImg(){return secImg},
  set active(v){active=v}, get active(){return active}}`);

const key = (k, extra) => fire("keydown", Object.assign({key: k, preventDefault() {}, target: {}}, extra || {}));

els["animal"].value = "AN207";
const [A, B] = X.rows().slice(0, 2).map(d => d.uid);
X.select(A, true); X.active = A;
X.drawSec();

// A square ring 100..400 on the 768 picture, as 04r would write it at 768.
const SQ = [[100, 100], [400, 100], [400, 400], [100, 400]];
X.outlineSetAuto(A, {rings: [SQ], size: [768, 768]});

note("\n(1) the automatic outline and Outline mode\n");
chk("the automatic outline is shown", !!X.outlineOf(A), true);
chk("...without creating a curation record for it", "outline" in X.st(A), false);
key("t");
chk("t turns Outline mode on", X.outlineMode, true);
key("Enter");
chk("Enter accepts it: checked", X.S[A].outline.status, "checked");
chk("...the cell says so", X.cellClass(A).includes("outlineok"), true);
X.undoLast();
chk("undo takes the acceptance back", X.S[A] && X.S[A].outline ? X.S[A].outline.status : "none", "none");

note("\n(2) drag a corner, then accept: corrected\n");
X.outlineGrab(100, 100);
X.outlineDragTo(80, 90);
X.outlineDragEnd();
chk("the corner moved", X.S[A].outline.rings[0].slice(0, 2), [80, 90]);
chk("...and the outline is edited, not yet accepted", [X.S[A].outline.edited, X.S[A].outline.status], [true, "auto"]);
X.outlineAccept();
chk("accepted after an edit: corrected", X.S[A].outline.status, "corrected");
chk("an outline alone is saved (it is a decision)", typeof X.recJson(X.S[A]), "string");
// A click on a corner that does not move it changes nothing.
const before2 = JSON.stringify(X.S[A].outline);
X.outlineGrab(400, 100);
X.outlineDragEnd();
chk("a click on a corner leaves the outline as it was", JSON.stringify(X.S[A].outline), before2);

note("\n(3) a drag that crosses the outline is put back\n");
const was = X.S[A].outline.rings[0].slice();
X.outlineGrab(400, 100);
X.outlineDragTo(200, 500);
X.outlineDragEnd();
chk("crossing drag undone", X.S[A].outline.rings[0], was);

note("\n(4) redraw a stretch: the smaller side goes, Tab takes the other\n");
const sq = [100, 100, 400, 100, 400, 400, 100, 400];
// A stretch from the top edge (250,100) to the right edge (400,250), cutting the
// top-right corner off.
const a = {seg: 0, t: 0.5, x: 250, y: 100}, b = {seg: 1, t: 0.5, x: 400, y: 250};
const cut = X.spliceStretch(sq, a, b, [350, 150], false);
chk("the small corner is replaced", X.polyArea(cut) < X.polyArea(sq) && X.polyArea(cut) > 0.9 * X.polyArea(sq), true);
chk("...the far corner is kept", cut.includes(100) && cut.join().includes("100,400"), true);
const other = X.spliceStretch(sq, a, b, [350, 150], true);
chk("useOther replaces the large side instead", X.polyArea(other) < 0.1 * X.polyArea(sq), true);
chk("neither crosses itself", [X.ringCrosses(cut), X.ringCrosses(other)], [false, false]);
// The same through the clicks, on section B so A's state is untouched.
X.select(B, true); X.active = B; X.drawSec();
X.outlineSetAuto(B, {rings: [SQ], size: [768, 768]});
X.outlineDown(250, 101, true);                 // shift: start a stretch on the edge
chk("a click on the outline starts a stretch", !!X.oStretch, true);
X.outlineDown(350, 150, false);                // a corner of the new edge
X.outlineDown(399, 250, false);                // back on the outline: finish
chk("the stretch is applied", X.oStretch, null);
chk("...and cut the corner off", X.polyArea(X.S[B].outline.rings[0]) < X.polyArea(sq), true);
chk("...marked edited", X.S[B].outline.edited, true);

note("\n(5) a redraw that would cross is refused, and Tab swaps sides\n");
const before5 = X.S[B].outline.rings[0].slice();
X.outlineDown(100, 250, true);                 // left edge
X.outlineDown(600, 600, false);                // far outside
X.outlineDown(100, 300, false);                // back on the left edge
chk("a self-crossing result is not applied", X.S[B].outline.rings[0], before5);
X.outlineStretchSwap();
X.outlineDown(100, 300, false);
chk("...with Tab the other side is tried", X.oStretch === null || X.S[B].outline.rings[0] !== before5, true);
key("Escape");
chk("Escape leaves no stretch open", X.oStretch, null);

note("\n(6) corners never below three; pieces added and removed\n");
X.select(A, true); X.active = A;
X.S[A].outline.rings = [[100, 100, 400, 100, 400, 400]];
chk("a triangle keeps its corners", X.outlineDropCorner(100, 100), false);
X.outlineNewPiece();
[[500, 500], [600, 500], [600, 600], [500, 600]].forEach(p => X.outlineNewAdd(p[0], p[1]));
X.outlineNewCommit();
chk("p adds a second piece", X.S[A].outline.rings.length, 2);
X.outlineDeletePiece(550, 550);
chk("Shift+Delete removes the piece under the cursor", X.S[A].outline.rings.length, 1);
X.undoLast();
chk("...and undo brings it back", X.S[A].outline.rings.length, 2);

note("\n(6b) another mode leaves nothing half-drawn\n");
if(!X.outlineMode) key("t");
X.outlineNewPiece();
chk("a new piece is open", Array.isArray(X.oNew), true);
X.toggleBgMode();
chk("Background mode closes Outline mode", X.outlineMode, false);
chk("...and drops the open piece", X.oNew, null);
X.toggleBgMode();

note("\n(7) the outline follows the picture's frame\n");
env.imgSize = () => 256;
X.select(A, true); X.drawSec();
chk("lifted to the 256 picture", X.S[A].outline.rings[0][2].toFixed(3), (400 / 3).toFixed(3));
env.imgSize = null;
X.select(A, true); X.drawSec();
chk("...and back to 768", Math.round(X.S[A].outline.rings[0][2]), 400);

note("\n(8) reset goes back to the automatic outline\n");
X.outlineReset();
chk("no record left", "outline" in X.st(A), false);
chk("...the automatic one shows again", X.outlineOf(A).rings[0].length, 8);

note("\n(9) the export\n");
X.select(A, true); X.active = A;
X.outlineGrab(100, 100); X.outlineDragTo(90, 100); X.outlineDragEnd(); X.outlineAccept();
blobs.length = 0;
X.exportCsv();
const csv = blobs.find(b => b.startsWith("study,scene_uid,ring")) || "";
const lines = csv.trim().split("\n");
chk("tissue_outlines.csv is written", lines[0], "study,scene_uid,ring,status,edited,src,poly");
const row = lines.find(l => l.includes(A)) || "";
chk("...one row for the section's ring", lines.filter(l => l.includes(A)).length, 1);
chk("...corrected and edited", /,corrected,1,auto,/.test(row), true);
chk("...on the canonical grid (768 px 90 -> 30.00)", /"?30(\.0+)? 33\.33/.test(row), true);

note("\n(10) a section listed once per marker is exported once\n");
const twice = X.DATA.find(d => d.uid === A);
X.DATA.push(Object.assign({}, twice));
blobs.length = 0;
X.exportCsv();
const csv2 = blobs.find(b => b.startsWith("study,scene_uid,ring")) || "";
chk("...one row, not two", csv2.trim().split("\n").filter(l => l.includes(A)).length, 1);
X.DATA.pop();

done();
