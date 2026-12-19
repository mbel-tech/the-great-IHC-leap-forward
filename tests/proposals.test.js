// Atlas proposals in the curator: shown for the plate on screen, never stored
// until accepted, accepted with y / Y, toggled with j.
//
// The section outline is the plate's own silhouette, scaled into the picture,
// so the fit has a known answer: a plate point (fx, fy) belongs at
// (OX + fx * SC, OY + fy * SC * h / w) on the section.

const { env, load, chk, note, done } = require("./harness");
const { els, fire } = env;

const X = load(`{S, st, rows, select, drawSec, status, PLATES, plateAt, recJsonU,
  outlineSetAuto, AUTO_OUTLINE, proposalsFor, acceptProposal, acceptAllProposals,
  undoLast, onSlideUser, interpToggle, isInterp, interpPlate, PROPOSALS_DEFAULT,
  set propsEnabled(v){propsEnabled=v},
  get proposalsOn(){return proposalsOn}, set proposalsOn(v){proposalsOn=v},
  set lastSec(v){lastSec=v}, set SEL(v){SEL=v},
  set active(v){active=v}, get active(){return active}}`);

const key = (k, extra) => fire("keydown",
  Object.assign({key: k, target: {tagName: "BODY"}, preventDefault() {}}, extra || {}));

note("\nthe built page\n");
chk("proposals are off unless the study turns them on", X.PROPOSALS_DEFAULT, false);
chk("every plate carries a silhouette", X.PLATES.every(P => Array.isArray(P.sil)), true);

els["animal"].value = "AN207";
els["marker"].value = "AF568";
const U = X.rows().map(d => d.uid);
const PI = X.PLATES.findIndex(P => (P.sil || []).length >= 3
  && P.hulls.filter(h => h.region === "Dl").length === 2);
const P = X.PLATES[PI];
const OX = 80, OY = 90, SC = 560;
const at = (fx, fy) => [OX + fx * SC, OY + fy * SC * P.h / P.w];
const RING = P.sil.map(([x, y]) => at(x, y));
const show = (uid, outline) => {
  X.select(uid, true); X.active = uid;
  if(outline) X.outlineSetAuto(uid, {rings: [RING], size: [768, 768]});
  X.drawSec();
};
const centre = v => { let x = 0, y = 0; for(let i = 0; i < v.length; i += 2){ x += v[i]; y += v[i + 1]; }
                      return [2 * x / v.length, 2 * y / v.length]; };
const hullCentre = h => at(h.v.reduce((a, p) => a + p[0], 0) / h.v.length,
                           h.v.reduce((a, p) => a + p[1], 0) / h.v.length);

X.propsEnabled = true;   // as if the study switched roi_proposals.enabled on
X.proposalsOn = true;
X.SEL = ["Dl"];
const A = U[0];
X.select(A, true); X.active = A; X.onSlideUser(PI);
show(A, true);

note("\nviewing stores nothing\n");
const before = X.recJsonU(A);
const L = X.proposalsFor(A);
chk("one proposal per selected region per part", L.length, 2);
chk("...only the selected region", L.every(p => p.region === "Dl"), true);
chk("...from the atlas fit", L.every(p => p.src === "atlas_fit"), true);
chk("...with a score", L.every(p => p.score > 0.6 && !p.low), true);
X.drawSec(); X.status();
chk("the record is unchanged", X.recJsonU(A), before);
chk("...and has no polygons", (X.st(A).polys || []).length, 0);
const h1 = P.hulls.find(h => h.region === "Dl" && h.part === L[0].part);
const [ex, ey] = hullCentre(h1), [gx, gy] = centre(L[0].v);
chk("the proposal sits where the plate puts it", Math.hypot(gx - ex, gy - ey) < 0.05 * SC, true);
chk("...densified", L[0].v.length / 2 >= h1.v.length, true);

note("\nwith three landmarks the landmark fit is used\n");
const pp = [[0.3, 0.3], [0.7, 0.35], [0.5, 0.7]];
X.st(A).pairs = pp.map(([fx, fy]) => [...at(fx, fy), fx * P.w, fy * P.h, 0]);
const LL = X.proposalsFor(A);
chk("src is landmarks", LL.length === 2 && LL.every(p => p.src === "landmarks"), true);
X.st(A).pairs = [];
chk("...and back to the fit without them", X.proposalsFor(A)[0].src, "atlas_fit");

note("\naccepting\n");
const want = X.proposalsFor(A)[0];
X.acceptProposal(A, 0);
const rec = (X.S[A].polys || [])[0] || {};
chk("a polygon is added", (X.S[A].polys || []).length, 1);
chk("...on this plate", rec.pl, X.plateAt(X.st(A)).id);
chk("...naming the outline", rec.region + "/" + rec.part, "Dl/" + want.part);
chk("...with its source", rec.src, "atlas_fit");
chk("...its score", rec.src_score, want.score);
chk("...and the shape as accepted", JSON.stringify(rec.src_v), JSON.stringify(rec.v));
chk("that outline is no longer proposed",
    X.proposalsFor(A).some(p => p.part === want.part), false);
chk("...the other one still is", X.proposalsFor(A).length, 1);
X.undoLast();
chk("undo takes it back", (X.S[A] && X.S[A].polys || []).length, 0);
chk("...and it is proposed again", X.proposalsFor(A).length, 2);

note("\nkeys\n");
key("j"); chk("j turns proposals off", X.proposalsOn, false);
chk("...and none are offered", X.proposalsFor(A).length, 0);
key("j"); chk("j again turns them on", X.proposalsOn, true);
const tgt = X.proposalsFor(A)[1];
X.lastSec = centre(tgt.v);
key("y");
chk("y accepts the one under the pointer", (X.S[A].polys || []).map(q => q.part).join(), String(tgt.part));
X.undoLast();
key("Y", {shiftKey: true});
chk("Y accepts every proposal", (X.S[A].polys || []).length, 2);
X.undoLast();
chk("...in one undo", (X.S[A] && X.S[A].polys || []).length, 0);

note("\nan interpolated section\n");
const Z = U[9];
X.select(Z, true); X.active = Z; X.onSlideUser(PI + 2);
X.interpToggle(true);
const M = U[4];
show(M, true);
chk("(it is interpolated)", X.isInterp(M), true);
const ip = X.interpPlate(M);
if(X.proposalsFor(M).length){
  X.acceptProposal(M, 0);
  chk("accepting fixes it on its plate", X.S[M].plate, ip);
  chk("...it no longer follows its anchors", X.isInterp(M), false);
} else chk("(the interpolated plate has a Dl to propose)", false, true);
X.interpToggle(false);

note("\nno outline\n");
const B = U[1];
X.select(B, true); X.active = B; X.onSlideUser(PI);
X.AUTO_OUTLINE[B] = null;
X.drawSec(); X.status();
chk("no outline, no proposals", X.proposalsFor(B).length, 0);
chk("...and the hint says what to run", /Tissue outlines/.test(els["lmHint"].innerHTML), true);

note("\na plate without a silhouette (a page built before)\n");
const sil = P.sil; delete P.sil;
let threw = false, n = -1;
try { X.select(A, true); X.active = A; n = X.proposalsFor(A).length; X.drawSec(); } catch(e){ threw = e; }
chk("nothing proposed, nothing thrown", [n, threw], [0, false]);
P.sil = sil;

note("\nthe outline in another frame than the picture\n");
const C = U[2];
const at768 = (() => { X.select(C, true); X.active = C; X.onSlideUser(PI); show(C, true);
                       return centre(X.proposalsFor(C)[0].v); })();
env.imgSize = () => 1536;
const D = U[3];
X.select(D, true); X.active = D; X.onSlideUser(PI); show(D, true);
const at1536 = centre(X.proposalsFor(D)[0].v);
chk("proposals are in the picture's frame",
    Math.abs(at1536[0] / at768[0] - 2) < 0.06 && Math.abs(at1536[1] / at768[1] - 2) < 0.06, true);
env.imgSize = null;

done();
