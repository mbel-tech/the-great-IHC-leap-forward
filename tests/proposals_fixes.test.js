// Atlas proposals, after the whole-branch review: a fit that shrank onto one
// lobe is marked low and Y leaves it; a frame change keeps the accepted shape
// in step; the rotation reaches the fit in degrees; dragging an outline corner
// refits; drawing never waits on a fit; the switch is the study's; an accepted
// proposal is held to the same rules as a drawn region.

const { env, load, chk, note, done } = require("./harness");
const { els, blobs, fire, store } = env;

const X = load(`{S, st, rows, select, drawSec, status, PLATES, syncFrame, exportCsv,
  outlineSetAuto, AUTO_OUTLINE, proposalsFor, acceptProposal, acceptAllProposals,
  onSlideUser, clipPoly, PROPOSALS, PROPS_KEY, proposalsToggle,
  get proposalsOn(){return proposalsOn}, set proposalsOn(v){proposalsOn=v},
  get propsEnabled(){return propsEnabled}, set propsEnabled(v){propsEnabled=v},
  get fitSil(){return fitSil}, set fitSil(f){fitSil=f},
  set SEL(v){SEL=v}, set active(v){active=v}, get active(){return active}}`);
const key = (k, extra) => fire("keydown",
  Object.assign({key: k, target: {tagName: "BODY"}, preventDefault() {}}, extra || {}));
const E = id => document.getElementById(id);

els["animal"].value = "AN207";
els["marker"].value = "AF568";
const U = X.rows().map(d => d.uid);
const PI = X.PLATES.findIndex(P => (P.sil || []).length >= 3
  && P.hulls.filter(h => h.region === "Dl").length === 2);
const P = X.PLATES[PI];
const OX = 80, OY = 90, SC = 560;
const at = (fx, fy) => [OX + fx * SC, OY + fy * SC * P.h / P.w];
const PTS = P.sil.map(([x, y]) => at(x, y));
const RING = PTS;                       // outlineSetAuto takes [x,y] pairs, as 04r writes
const show = (uid, ring) => {
  X.select(uid, true); X.active = uid; X.onSlideUser(PI);
  X.outlineSetAuto(uid, {rings: [ring], size: [768, 768]});
};
X.propsEnabled = true; X.proposalsOn = true; X.SEL = ["Dl"];

// Counting real fits: the spy stands in for fitSil and passes through.
const realFit = X.fitSil;
let fits = 0, lastOpts = null;
X.fitSil = (...a) => { fits++; lastOpts = a[3]; return realFit(...a); };

note("\n(3) the rotation reaches the fit in degrees\n");
show(U[0], RING);
X.st(U[0]).rot = 90;
X.proposalsFor(U[0]);
chk("fitSil is given the section's turn as it is stored", lastOpts && lastOpts.rot, 90);
X.st(U[0]).rot = 0;

note("\n(1) a fit that shrank onto one lobe\n");
show(U[1], RING); show(U[2], RING);
chk("whole sections fit well", [U[0], U[1], U[2]].every(u => { const L = X.proposalsFor(u);
  return L.length === 2 && L.every(p => !p.low); }), true);
const half = X.clipPoly(PTS, -1, 0, OX + 0.5 * SC);
show(U[3], half);
const LH = X.proposalsFor(U[3]);
chk("one lobe missing: its proposals are marked low", LH.length > 0 && LH.every(p => p.low), true);
X.active = U[3];
key("Y", {shiftKey: true});
chk("Y leaves low proposals", ((X.S[U[3]] || {}).polys || []).length, 0);

note("\n(4) dragging an outline corner refits\n");
const r = X.AUTO_OUTLINE[U[1]].rings[0];
const before = JSON.stringify(X.proposalsFor(U[1]).map(p => p.v));
const n = fits;
for(let i = 0; i < r.length; i += 2) if(i > 2) r[i] += 40;   // all but the first corner
X.proposalsFor(U[1]);
chk("the fit is run again", fits, n + 1);
chk("...and the proposals move", JSON.stringify(X.proposalsFor(U[1]).map(p => p.v)) !== before, true);

note("\n(7) an accepted proposal is checked like a drawn region\n");
X.active = U[2]; X.select(U[2], true);
const L2 = X.proposalsFor(U[2]);
const c2 = X.PROPOSALS[U[2]];
const p0 = c2.list.find(p => p.part === L2[0].part);
const keep = p0.v;
p0.v = [100, 100, 200, 200, 200, 100, 100, 200];            // a bowtie
chk("a crossing proposal is refused", X.acceptProposal(U[2], 0), false);
chk("...nothing is stored", ((X.S[U[2]] || {}).polys || []).length, 0);
chk("...and the header says why", /crosses or touches itself/.test(E("polyWarn").textContent), true);
p0.v = keep;

note("\n(2) a frame change keeps the accepted shape in step\n");
chk("(accepts)", X.acceptProposal(U[2], 0), true);
const pg = X.S[U[2]].polys[0];
env.imgSize = () => 1536;
X.syncFrame(U[2]);
chk("the shape is lifted", Math.abs(pg.v[0] / pg.src_v[0] - 1) < 1e-9, true);
blobs.length = 0; X.exportCsv();
const rg = blobs[2].split("\n").filter(Boolean).map(l => l.split(","));
const row = rg.find(x => x[0] === U[2] && x[rg[0].indexOf("roi_source")] === "atlas_fit");
chk("...so the export still says untouched", row && row[rg[0].indexOf("roi_source_iou")], "1");
env.imgSize = null;

note("\n(6) the switch is the study's\n");
X.propsEnabled = false;
X.select(U[0], true); X.active = U[0]; X.status();
const was = X.proposalsOn;
key("j");
chk("config off: j does nothing", X.proposalsOn, was);
chk("...the tile is hidden", E("propBtn").style.display, "none");
chk("...and nothing is proposed", X.proposalsFor(U[0]).length, 0);
X.propsEnabled = true; X.status();
chk("config on: the tile shows", E("propBtn").style.display, "");
X.proposalsToggle(false);
const saved = store[X.PROPS_KEY] || "";
chk("the choice is filed under the study", /_studies/.test(saved), true);

note("\n(5) drawing never waits on a fit\n");
X.proposalsToggle(true);
const n5 = fits;
X.select(U[4], true); X.active = U[4]; X.onSlideUser(PI + 1);
X.outlineSetAuto(U[4], {rings: [RING], size: [768, 768]});
X.drawSec(); X.status();
chk("no fit inside a redraw", fits, n5);
setTimeout(() => {
  chk("...it runs a moment later", fits > n5, true);
  X.fitSil = realFit;
  done();
}, 400);
