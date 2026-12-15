// Looking at a section in the ROI curator changes nothing that is stored.
//
// Three slips found in a curation session (2026-12-14):
//
//   1. opening a section with no plate work - a favourite, an exclusion, a plate
//      taken back - wrote the slider's plate into its stored record. Switching
//      animal opens the first section, so whole runs of sections had their
//      recorded plate replaced by whatever plate was last on screen;
//   2. the guided walk asked for the ROIs of a plate the section had not been
//      given ("draw ROI 1 (Dl)" on a section nobody had placed yet);
//   3. a click in the strip opened the neighbour when the strip moved between
//      the press and the release, and a double-click could take back the
//      neighbour's plate.

const { env, load, chk, note, done } = require("./harness");
const { els, store } = env;

const X = load(`{KEY, STUDY, PLATES, st, rows, select, save, autosave, onSlideUser,
  markAssigned, unassignPlate, stepPlate, toggleFav, toggleExcl, undoLast, openStudy,
  exportCsv, stripDown, stripClick, stripDbl, hasPlateWork, BACKUP_KEY,
  get S(){return S}, get guided(){return guided}, get gTarget(){return gTarget},
  set active(v){active=v}, get active(){return active}}`);

els["animal"].value = "AN207";
const list = X.rows();
const uidAt = i => list[i].uid;
const stored = () => (X.openStudy(X.KEY)._studies[X.STUDY] || {});
const storedPlate = u => (stored()[u] || {}).plate;
const slider = () => +els["slider"].value;
const labelled = X.PLATES.map((P, i) => P.labelled ? i : -1).filter(i => i >= 0);
note(`${list.length} sections, ${X.PLATES.length} plates, ${labelled.length} with ROIs\n`);

// ---- 1. a look writes nothing ----------------------------------------------

const A = uidAt(0), B = uidAt(1), C = uidAt(2);
// A: a favourite with no plate work, kept while the slider stood on plate 3.
X.select(A, true); els["slider"].value = 3;
X.st(A).plate = 3;
X.toggleFav();
chk("A is stored as a favourite", !!(stored()[A] || {}).fav, true);
chk("A's stored plate is 3", storedPlate(A), 3);
chk("A has no plate work", X.hasPlateWork(X.S[A]), false);

// B: assigned on another plate, so the slider stands there afterwards.
X.select(B, true); els["slider"].value = 7; X.onSlideUser(7);
chk("the slider is on plate 7", slider(), 7);

X.select(A, true);
chk("opening A shows the slider's plate", X.S[A].plate, 7);
chk("...but A's stored plate is still 3", storedPlate(A), 3);
X.save(); X.autosave();
chk("a save after the look keeps plate 3", storedPlate(A), 3);
chk("A is still not assigned", !!stored()[A].assigned, false);
const bk = JSON.parse(store[X.BACKUP_KEY] || "{}");
const bkA = ((bk._studies || {})[X.STUDY] || bk).S || {};
chk("the backup snapshot keeps plate 3 too", (bkA[A] || {}).plate, 3);

// Another decision on A, not about the plate: still not a plate change.
X.toggleExcl();
chk("excluding A keeps its stored plate", storedPlate(A), 3);
X.toggleExcl();

// Assigning A IS the plate decision: the plate on screen becomes its own.
X.markAssigned();
chk("assigning A stores the plate on screen", storedPlate(A), 7);
chk("...and assigned", stored()[A].assigned, true);
X.undoLast();
chk("undoing the assign puts plate 3 back in the store", storedPlate(A), 3);
chk("...and A is unassigned again", !!stored()[A].assigned, false);

// A plate step on A is a deliberate choice of plate, kept.
X.select(A, true);
X.stepPlate(+1);
chk("stepping A's plate stores the step", storedPlate(A), 8);

// A section never stored before: looking at it stores nothing at all.
X.select(C, true);
chk("a look at a fresh section stores nothing", stored()[C], undefined);

// Switching animal opens its first section: none of this one is rewritten.
const before = JSON.stringify(stored());
X.select(B, true); els["slider"].value = 12; X.onSlideUser(12);
const afterAssign = JSON.parse(JSON.stringify(stored()));
for(const d of list.slice(0, 6)) X.select(d.uid, true);
X.save();
const now = stored();
chk("visiting six sections changes no stored plate",
    Object.keys(afterAssign).every(u => (now[u] || {}).plate === afterAssign[u].plate), true);
note("  (stored before the last assign: " + Object.keys(JSON.parse(before)).length + " sections)");

// ---- 2. no guided prompt before the plate is decided -----------------------

const D = uidAt(3);
X.select(D, true);
els["slider"].value = labelled[0];
X.select(D, true);
chk("guided is on", X.guided, true);
chk("unassigned section: no ROI asked for", X.gTarget, 0);
chk("the title says the plate is not assigned",
    /no plate assigned/.test(els["secTitle"].textContent), true);
X.markAssigned();
chk("once assigned, the walk asks for the first ROI", X.gTarget > 0, true);
chk("...and the title names it", /draw ROI/.test(els["secTitle"].textContent), true);
X.unassignPlate(D);
chk("taken back, the walk waits again", X.gTarget, 0);

// ---- 3. the strip opens the section that was pressed ----------------------

const cell = uid => ({ dataset: { uid }, closest: () => cell(uid) });
const ev = uid => ({ target: uid ? cell(uid) : { closest: () => null } });
X.select(A, true);
// Pressed on B; the strip moved and the release landed on C.
X.stripDown(ev(B)); X.stripClick(ev(C));
chk("press on B, release on C: B opens", X.active, B);
// Pressed on C; press and release on different cells: the click lands on the strip.
X.stripDown(ev(C)); X.stripClick(ev(null));
chk("a click reported on the strip itself still opens C", X.active, C);
// A plain click.
X.stripDown(ev(A)); X.stripClick(ev(A));
chk("a plain click opens A", X.active, A);
// A double-click that ends on the neighbour takes back nothing.
X.select(B, true);
X.select(A, true); X.markAssigned(); X.select(B, true);
X.stripDbl(ev(A));
chk("a double-click ending on another cell leaves its plate", X.S[A].assigned, true);
X.stripDbl(ev(B));
chk("a double-click on the open cell takes its plate back", !!X.S[B].assigned, false);

done();
