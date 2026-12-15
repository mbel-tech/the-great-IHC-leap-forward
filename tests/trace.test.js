// Drawing ROIs by hand: tracing, the double-click, the first click next to a
// finished region, tidying a traced wobble, and redrawing part of a border.
//
// What is guarded:
//  - a double-click places ONE corner, not two, and closes nothing early;
//  - a press that moves is a trace: many corners, simplified, closed by ending
//    back at the start, stored like a clicked ring (same fields, same order);
//  - clicks and a trace mix in one ring;
//  - a traced ring with a small loop is tidied (largest part kept, said),
//    a clicked crossing is still refused;
//  - in Guided a click on a neighbour's EDGE starts the new region, and a dense
//    traced outline's corners are not grabbed;
//  - Reshape: a drag starting and ending on a border redraws that part, as one
//    undo step; Tab swaps the part replaced; ending off the border changes
//    nothing and says so.

const { env, load, chk, done } = require("./harness");
const { fire } = env;

const X = load(`{PLATES, st, rows, select, onSlideUser, drawSec, secDown, commitPoly,
  polysOf, polyArea, ringCrosses, toggleReshapeMode, toggleGuided, undoLast, canvasXY,
  can2img, secGeom, el, untangle, simplifyLine, HANDLE_MAX,
  get UNDO(){return UNDO}, get guided(){return guided}, get draft(){return draft},
  get moveMode(){return moveMode}, get vDrag(){return vDrag}, get gTarget(){return gTarget},
  set active(v){active=v}, get active(){return active}}`);

const pi = X.PLATES.findIndex(P => (P.hulls || []).length >= 4);
const uid = X.rows()[0].uid;
X.select(uid, true); X.active = uid;
X.onSlideUser(pi);
X.drawSec();
const S = () => X.st(uid);
const E = id => X.el(id);

const ev = (cx, cy, extra) => Object.assign({clientX: cx, clientY: cy, button: 0, preventDefault() {}}, extra || {});
const down = (cx, cy) => X.secDown(ev(cx, cy));
const move = (cx, cy) => fire("mousemove", ev(cx, cy));
const up = () => fire("mouseup", {});
const click = (cx, cy) => { down(cx, cy); up(); };
const key = k => fire("keydown", {key: k, target: {tagName: "BODY"}, preventDefault() {}});
const toImg = (cx, cy) => X.can2img(...X.canvasXY(E("cSec"), ev(cx, cy)), X.secGeom());
// A circle of radius r screen px about (cx, cy), traced in `steps` moves from angle 0.
const circle = (cx, cy, r, steps, turns) => {
  const pts = [];
  for (let k = 0; k <= steps; k++) {
    const a = 2 * Math.PI * (turns || 1) * k / steps;
    pts.push([cx + r * Math.cos(a), cy + r * Math.sin(a)]);
  }
  return pts;
};
const trace = pts => { down(...pts[0]); for (const p of pts.slice(1)) move(...p); up(); };

chk("Guided is on", X.guided, true);

// ---- a double-click places one corner ---------------------------------------
click(100, 100); click(100, 100);
chk("a double-click places one corner, not two", X.draft && X.draft.length, 2);
click(101, 102);
chk("...nor does a second click a pixel away", X.draft.length, 2);
key("Escape");
chk("Esc drops the ring", X.draft, null);

// ---- a trace ------------------------------------------------------------------
const n0 = X.polysOf(S()).length;
const roi0 = X.gTarget;
trace(circle(300, 300, 80, 120));
chk("a press-drag-release back at the start closes a region", X.polysOf(S()).length, n0 + 1);
const pg = X.polysOf(S())[n0];
chk("...for the ROI that was asked for", pg.roi, roi0);
const nc = pg.v.length / 2;
chk("...with many corners (a smooth outline)", nc > 20, true);
chk("...but simplified, not every sample", nc < 120, true);
const r = toImg(380, 300)[0] - toImg(300, 300)[0];
const want = Math.PI * r * r, got = Math.abs(X.polyArea(pg.v));
chk("...enclosing the traced area (within 3%)", Math.abs(got - want) / want < 0.03, true);
chk("...stored like a clicked one: same fields",
    Object.keys(pg).filter(k => !["pid", "atlasOk"].includes(k)).sort().join(),
    "n,part,pl,region,roi,v");
chk("...a flat list of numbers", pg.v.every(c => typeof c === "number" && isFinite(c)), true);
chk("...that does not cross itself", X.ringCrosses(pg.v), false);

// ---- clicks and a trace in one ring ---------------------------------------------
const n1 = X.polysOf(S()).length;
click(80, 450); click(200, 450);
trace([[200, 450], [220, 470], [230, 500], [220, 530], [200, 550]]);
chk("a trace carries on from the clicked corners", X.draft && X.draft.length > 6, true);
click(80, 550);
key("Enter");
chk("Enter closes a mixed ring", X.polysOf(S()).length, n1 + 1);

// ---- a traced wobble is tidied, a clicked crossing is not ---------------------
const n2 = X.polysOf(S()).length;
// A rectangle whose last stroke overshoots across the first edge: a small
// loop where the hand went too far. Released away from the start, then Enter.
trace([[400, 100], [450, 100], [500, 100], [500, 150], [500, 200], [450, 200], [390, 200],
       [390, 150], [390, 90], [415, 90], [415, 115]]);
key("Enter");
const tidied = X.polysOf(S()).length === n2 + 1;
chk("a traced ring that crosses itself is tidied and closed", tidied, true);
chk("...and the header says what was dropped", /TIDIED/.test(E("polyWarn").textContent), true);
if (tidied) chk("...leaving a ring that does not cross", X.ringCrosses(X.polysOf(S())[n2].v), false);

chk("untangle keeps the big loop of a ring with a small one",
    X.untangle([0,0, 100,0, 100,100, 0,100, 0,-5, 5,5]) !== null, true);
chk("...and refuses a figure-8 of two equal lobes",
    X.untangle([0,0, 100,100, 100,0, 0,100]), null);
chk("simplifyLine keeps the ends and drops collinear points",
    X.simplifyLine([0,0, 1,0, 2,0, 3,0], 0.5).join(), "0,0,3,0");

// ---- the first click next to a finished region starts a new one ---------------
// The clicked square from before is far smaller than HANDLE_MAX corners, so its
// corners still grab; an edge does not any more.
const sq = X.polysOf(S())[n1].v.slice();
const midX = (sq[0] + sq[2]) / 2, midY = (sq[1] + sq[3]) / 2;
// Press on the mixed ring's first edge, between two corners: a new ring starts.
const cli = (ix, iy) => {
  const [a0, b0] = toImg(0, 0), [a1] = toImg(1, 0), [, b1] = toImg(0, 1);
  return [(ix - a0) / (a1 - a0), (iy - b0) / (b1 - b0)];
};
const before = X.polysOf(S())[n1].v.join();
click(...cli(midX, midY));
chk("a click on a neighbour's edge starts the new region", X.draft && X.draft.length, 2);
chk("...and leaves the neighbour as it was", X.polysOf(S())[n1].v.join(), before);
key("Escape");
// A dense traced outline shows no handles, so its corners are not grabbed.
chk("the traced circle has more corners than handles are drawn for", nc > X.HANDLE_MAX, true);
click(...cli(pg.v[0], pg.v[1]));
chk("a click on a traced outline's corner is not a grab", X.vDrag, null);
key("Escape");

// ---- Reshape: redraw part of a border -------------------------------------------
X.toggleReshapeMode();
chk("Reshape is on", X.moveMode, true);
const R = () => X.polysOf(S())[n0];
const was = R().v.slice(), a0 = Math.abs(X.polyArea(was));
const nU = X.UNDO.length;
// From the right of the traced circle, out in a bump, back onto the border.
const p1 = circle(300, 300, 80, 120)[0];               // (380, 300)
trace([[380, 300], [400, 290], [420, 270], [420, 250], [400, 235], [366, 253]]);
const a1 = Math.abs(X.polyArea(R().v));
chk("a drag from the border back to the border redraws that part", a1 > a0 * 1.02, true);
chk("...as one undo step", X.UNDO.length, nU + 1);
chk("...still a ring that does not cross", X.ringCrosses(R().v), false);
chk("...for the same ROI", R().roi, roi0);
key("Tab");
const a2 = Math.abs(X.polyArea(R().v));
chk("Tab replaces the other part instead", a2 < a0 * 0.5, true);
key("Tab");
chk("...and back", Math.abs(Math.abs(X.polyArea(R().v)) - a1) < 1e-6, true);
X.undoLast();
chk("undo puts the region back as it was", R().v.join(), was.join());

trace([[380, 300], [410, 300], [440, 320]]);
chk("a drag that does not end on the border changes nothing", R().v.join(), was.join());
chk("...and says why", /end it back on the same border/.test(E("polyWarn").textContent), true);
chk("...and leaves no undo step", X.UNDO.length, nU);

done();
