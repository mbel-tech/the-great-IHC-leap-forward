// Zoom and pan on the ATLAS PLATE pane, and the one selection colour.
//
// The plate's view is a transform on top of the plate's own pixel frame, which
// is the frame every landmark's plate point is stored in. So, as for the
// section: a click while zoomed lands on the plate pixel under the cursor, the
// point under the cursor stays put while zooming, a left drag pans without also
// placing a landmark, and nothing stored changes shape.

const { env, load, chk, done } = require("./harness");
const { fire } = env;

const X = load(`{rows, select, drawSec, drawPl, secDown, clickPl, plZoom, plFit, plPanStart,
  canvasXY, uiScale, el, toggleGuided, st, SEL_HI,
  get PV(){return PV}, get plView(){return plView}, get zoomPane(){return zoomPane},
  set zoomPane(v){zoomPane=v}, get secView(){return secView},
  get guided(){return guided}, get pending(){return pending},
  set active(v){active=v}, get active(){return active}}`);

const uids = X.rows().map(r => r.uid);
X.select(uids[0], true);
if (X.guided) X.toggleGuided();              // free mode: section click, then plate click
X.drawSec(); X.drawPl();
const c = X.el("cPl");
const ev = (x, y, extra) => Object.assign({ clientX: x, clientY: y, button: 0,
                                            preventDefault() {} }, extra || {});
const near = (a, b, tol) => Math.abs(a - b) <= (tol || 1e-6);
const W = c.width;
chk("the plate canvas keeps the plate's own size", W > 0, true);

const [x1, y1] = X.canvasXY(c, ev(300, 300));
chk("unzoomed, the pane centre is the plate centre",
    near(x1, W / 2) && near(y1, c.height / 2), true);
const u1 = X.uiScale(c);

const [ax, ay] = X.canvasXY(c, ev(150, 420));
X.plZoom(4, ax, ay);
const [bx, by] = X.canvasXY(c, ev(150, 420));
chk("zooming keeps the point under the cursor", near(ax, bx) && near(ay, by), true);
chk("plate annotations keep their screen size", near(X.uiScale(c), u1 / 4, 1e-9), true);
chk("the section's zoom is untouched", X.secView.z, 1);

// A landmark placed while the plate is zoomed stores the plate pixel under the cursor.
const n0 = X.st(X.active).pairs.length;
X.secDown(ev(300, 300)); fire("mouseup", {});
chk("a section click is pending", !!X.pending, true);
X.clickPl(ev(150, 420));
const pr = X.st(X.active).pairs[n0];
chk("a plate click while zoomed lands on that plate pixel",
    !!pr && near(pr[2], ax) && near(pr[3], ay), true);

// A left drag pans, and the click that follows it is not a landmark.
X.secDown(ev(200, 200)); fire("mouseup", {});
const before = X.canvasXY(c, ev(300, 300));
X.plPanStart(ev(300, 300));
fire("mousemove", ev(400, 300));
fire("mouseup", {});
X.clickPl(ev(400, 300));                     // the browser's click after a drag
const after = X.canvasXY(c, ev(300, 300));
chk("a left drag pans the plate by the distance dragged",
    near(before[0] - after[0], 100 * X.uiScale(c), 1e-6) && near(before[1], after[1]), true);
chk("...and places no landmark", X.st(X.active).pairs.length, n0 + 1);
chk("...the section point is still waiting for its plate point", !!X.pending, true);
X.clickPl(ev(300, 300));
chk("the next real click does place it", X.st(X.active).pairs.length, n0 + 2);

// A plain left press without movement is still an ordinary click.
X.secDown(ev(210, 210)); fire("mouseup", {});
X.plPanStart(ev(250, 250)); fire("mouseup", {});
X.clickPl(ev(250, 250));
chk("a press without a drag is a click", X.st(X.active).pairs.length, n0 + 3);

// Unzoomed, a left drag does nothing to the view.
X.plFit();
chk("0 fits the plate again", X.plView.z, 1);
X.plPanStart(ev(300, 300)); fire("mousemove", ev(400, 300)); fire("mouseup", {});
chk("unzoomed, a drag does not move the plate", X.plView.cx, 0.5);

// Keys + - 0 follow the pane under the mouse.
X.zoomPane = "pl";
fire("keydown", { key: "+", target: { tagName: "BODY" }, preventDefault() {} });
chk("+ over the plate zooms the plate", X.plView.z > 1, true);
chk("...not the section", X.secView.z, 1);
fire("keydown", { key: "0", target: { tagName: "BODY" }, preventDefault() {} });
chk("0 over the plate fits the plate", X.plView.z, 1);
X.zoomPane = "sec";
fire("keydown", { key: "+", target: { tagName: "BODY" }, preventDefault() {} });
chk("+ over the section zooms the section", X.secView.z > 1, true);
chk("...not the plate", X.plView.z, 1);

X.plZoom(100);
chk("plate zoom is capped", X.plView.z, 8);
X.plZoom(3);
X.select(uids[1], true); X.drawSec(); X.drawPl();
chk("a new section opens with the plate fitted", X.plView.z, 1);

chk("one selection colour", X.SEL_HI, "#2ee66b");
done();
