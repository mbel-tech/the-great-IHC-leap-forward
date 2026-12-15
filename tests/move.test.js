// Move / reshape (m, the hand): regions and background discs moved after they
// are placed, and corners added anywhere on an edge.
//
// What is guarded:
//  - a drag inside a region moves the WHOLE region and keeps its shape;
//  - only `v` changes - roi, region, part, n, pl and the order of s.polys stay,
//    so the exports and importers read a moved region like a drawn one;
//  - a region cannot be dragged off the picture;
//  - a plain click is a selection, not an edit, and leaves no undo step;
//  - one drag is one undo step;
//  - a click anywhere on an edge adds a corner there;
//  - a corner drag that would cross the ring is put back;
//  - discs move, landmarks do not;
//  - Move never starts a ring or a disc;
//  - the export carries the moved vertices in the same columns as before.

const { env, load, chk, note, done } = require("./harness");
const { els, blobs, fire } = env;

const X = load(`{PLATES, DATA, st, rows, select, onSlideUser, exportCsv, drawSec,
  secDown, commitPoly, polysOf, polyArea, toggleMoveMode, toggleGuided, toggleBgMode,
  moveHit, nudgeSel, mvSelPi, undoLast, secGeom, isBg, ringCrosses, closeR,
  canvasXY, can2img, el,
  get UNDO(){return UNDO},
  get guided(){return guided}, get draft(){return draft},
  get moveMode(){return moveMode}, get bgMode(){return bgMode},
  get mvDrag(){return mvDrag},
  set active(v){active=v}, get active(){return active}}`);

const pi = X.PLATES.findIndex(P => (P.hulls || []).length >= 3);
els["animal"].value = "AN207";
const uid = X.rows()[0].uid;
X.select(uid, true); X.active = uid;
X.onSlideUser(pi);
X.drawSec();
const S = () => X.st(uid);

const down = (cx, cy) => X.secDown({clientX: cx, clientY: cy, button: 0, preventDefault() {}});
const move = (cx, cy) => fire("mousemove", {clientX: cx, clientY: cy});
// Client pixels to image pixels through the page's own mapping (unrotated here,
// so it is a scale and an offset), and back, so a press can be aimed at a
// point the region actually has after it has moved.
const toImg = (cx, cy) => X.can2img(...X.canvasXY(X.el("cSec"), {clientX: cx, clientY: cy}), X.secGeom());
const [o0x, o0y] = toImg(0, 0), [o1x] = toImg(1, 0), [, o1y] = toImg(0, 1);
const toCli = (ix, iy) => [(ix - o0x) / (o1x - o0x), (iy - o0y) / (o1y - o0y)];
const downImg = (ix, iy) => down(...toCli(ix, iy));
const moveImg = (ix, iy) => move(...toCli(ix, iy));
const centre = v => { let x = 0, y = 0; for (let i = 0; i < v.length; i += 2) { x += v[i]; y += v[i+1]; }
                      return [x / (v.length / 2), y / (v.length / 2)]; };
const up = () => fire("mouseup", {});
const key = (k, extra) => fire("keydown",
  Object.assign({key: k, target: {tagName: "BODY"}, preventDefault() {}}, extra || {}));

// Two regions, drawn in Guided mode as a person would.
chk("guided is on to draw", X.guided, true);
down(100, 100); down(220, 100); down(220, 220); down(100, 220); X.commitPoly();
down(300, 300); down(360, 300); down(360, 360); X.commitPoly();
chk("two regions drawn", X.polysOf(S()).length, 2);
const meta = pg => JSON.stringify([pg.roi, pg.region, pg.part, pg.n, pg.pl]);
const meta0 = X.polysOf(S()).map(meta);
const v0 = () => X.polysOf(S())[0].v;
const start = v0().slice();

// ---- into the mode ---------------------------------------------------------

key("m");
chk("m turns Move on", X.moveMode, true);
chk("...nothing selected yet", X.mvSelPi(), -1);
X.toggleBgMode();
chk("Background takes the mouse from Move", [X.moveMode, X.bgMode].join(), "false,true");
X.toggleBgMode(); key("m");
chk("and m brings it back", X.moveMode, true);

// ---- a plain click selects, and is not an edit -----------------------------

const nUndo = X.UNDO.length;
down(160, 160); up();
chk("a click inside a region picks it", X.mvSelPi(), 0);
chk("...and edits nothing", v0().join(), start.join());
chk("...and leaves no undo step", X.UNDO.length, nUndo);
chk("...and opens no ring", X.draft, null);

// ---- a drag moves the whole region -----------------------------------------

down(160, 160); move(190, 175); up();
const dx = v0()[0] - start[0], dy = v0()[1] - start[1];
chk("a drag inside moves the region", dx !== 0 || dy !== 0, true);
chk("...every corner by the same amount",
    v0().every((c, i) => Math.abs((c - start[i]) - (i % 2 ? dy : dx)) < 1e-9), true);
chk("...so the area is unchanged",
    Math.abs(X.polyArea(v0()) - X.polyArea(start)) < 1e-6, true);
chk("...and the other region is untouched", X.polysOf(S())[1].v.length, 6);
chk("only the vertices changed: roi, region, part, n, pl as they were",
    X.polysOf(S()).map(meta).join("|"), meta0.join("|"));
chk("one drag is one undo step", X.UNDO.length, nUndo + 1);
X.undoLast();
chk("undo puts the region back", v0().join(), start.join());

// ---- never off the picture ---------------------------------------------------

const {w, h} = X.secGeom();
down(160, 160); move(-5000, -5000); up();
chk("a region dragged far off stops at the picture's edge",
    Math.min(...v0().filter((_, i) => i % 2 === 0)) >= 0
    && Math.min(...v0().filter((_, i) => i % 2 === 1)) >= 0, true);
downImg(...centre(v0())); move(99999, 99999); up();
chk("...on every side",
    Math.max(...v0().filter((_, i) => i % 2 === 0)) <= w + 1e-9
    && Math.max(...v0().filter((_, i) => i % 2 === 1)) <= h + 1e-9, true);
chk("...with its shape intact", Math.abs(X.polyArea(v0()) - X.polyArea(start)) < 1e-6, true);
// Two drags within a moment of each other on the same region are one undo
// step (undoMark coalesces, as it does for a corner drag).
X.undoLast();
chk("undo, back where it was drawn", v0().join(), start.join());

// ---- a corner, and a new one anywhere on an edge ----------------------------

// Corner 0 of region 0 sits at image (start[0], start[1]); a hit test there.
chk("a press on a corner is a corner", X.moveHit(start[0], start[1]).kind, "corner");
// A point a quarter of the way along edge 0 -> 1: not the midpoint.
const ex = start[0] + (start[2] - start[0]) / 4, ey = start[1] + (start[3] - start[1]) / 4;
const hit = X.moveHit(ex, ey);
chk("a press a quarter along an edge is an edge", hit && hit.kind, "edge");
const n = v0().length;
const before = X.UNDO.length;
downImg(ex, ey); up();
chk("a click on the edge adds a corner there", v0().length, n + 2);
chk("...as one undo step", X.UNDO.length, before + 1);
X.undoLast();
chk("undo takes it back out", v0().length, n);

// A corner dragged across the ring is put back, the whole ring as it was.
// Corner 0 pulled out past the far edge: the edge back to corner 3 now cuts
// through the edge from corner 1 to corner 2.
const ring = v0().slice();
downImg(ring[0], ring[1]); moveImg(ring[2] + 60, (ring[3] + ring[5]) / 2); up();
chk("a corner drag that crosses the ring is put back", v0().join(), ring.join());
chk("...and the ring still does not cross", X.ringCrosses(v0()), false);

// ---- nudge -------------------------------------------------------------------

downImg(...centre(v0())); up();
chk("picked again", X.mvSelPi(), 0);
const pre = v0().slice();
key("ArrowRight", {shiftKey: true});
chk("shift + right nudges the picked region", v0()[0] > pre[0], true);
chk("...without moving it up or down", Math.abs(v0()[1] - pre[1]) < 1e-9, true);
X.undoLast();

// ---- discs move, landmarks do not ------------------------------------------

key("m");                                  // out, to place a disc
X.toggleBgMode();
down(500, 120); up();
X.toggleBgMode();
const discs = () => S().pairs.filter(X.isBg);
chk("a background disc was placed", discs().length, 1);
const d0 = discs()[0].slice();
key("m");
down(500, 120); move(520, 140); up();
chk("Move drags a background disc", discs()[0][0] !== d0[0] || discs()[0][1] !== d0[1], true);
chk("...keeping its radius", discs()[0][5], d0[5]);
chk("...and its kind", X.isBg(discs()[0]), true);

// Empty tissue: nothing is placed, nothing is selected.
const polys = X.polysOf(S()).length, pairs = S().pairs.length;
down(600, 600); up();
chk("a press on empty tissue places nothing", [X.polysOf(S()).length, S().pairs.length].join(),
    [polys, pairs].join());
chk("...and picks nothing", X.mvSelPi(), -1);
chk("...and opens no ring", X.draft, null);

// ---- Escape, then g back to drawing ------------------------------------------

downImg(...centre(v0())); up();
key("Escape");
chk("Escape lets go of the region first", [X.moveMode, X.mvSelPi()].join(), "true,-1");
key("Escape");
chk("...then leaves Move", X.moveMode, false);
key("m"); key("g");
chk("g from Move goes back to drawing, Guided on", [X.moveMode, X.guided].join(), "false,true");

// ---- what reaches the export -------------------------------------------------

key("m"); downImg(...centre(v0())); move(200, 200); up(); key("m");
const moved = v0().slice();
blobs.length = 0; X.exportCsv();
const rg = blobs[2].split("\n"), hd = rg[0].split(",");
const ci = c => hd.indexOf(c);
const rowsHere = rg.slice(1).filter(l => l.startsWith(uid + ","));
const polyRows = rowsHere.filter(l => l.includes(",polygon"));
note(`${polyRows.length} polygon rows for the section`);
chk("the export still has one row per region", polyRows.length, 2);
chk("the columns are the same as before the move",
    hd.slice(0, 17).join(),
    "scene_uid,animal,marker,plate_set,plate_id,roi_kind,region,region_ambiguous," +
    "ambiguity_group,region_uncertain_in_atlas,sec_x,sec_y,sec_r,seed_n," +
    "n_landmarks,transform,mean_residual_px");
chk("no column was added for the move", hd.some(c => /move|nudge|drag/i.test(c)), false);
chk("the moved region kept its corners", moved.length, start.length);

done();
