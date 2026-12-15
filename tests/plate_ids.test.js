// Drawn ROIs find their atlas outline by identity, not by reading-order number.
//
// The page numbers a plate's outlines 1..n in reading order on every build, so
// an outline added to or deleted from the atlas (the Atlas curator) shifts the
// numbers. A drawn polygon must still answer ITS outline: by the outline's
// stable id (pid) where both carry one, else by region + part, else by number
// and region together. Pinned here, with the cases a started study can hold.

const { load, chk, done } = require("./harness");

const X = load(`{PLATES, S, usedRois, firstUnusedRoi, hullFor, applyCustom, ATLAS_EDITS,
  atlasChanged, changeOf,
  get SEL(){return SEL}, set SEL(v){SEL=v}, set active(v){active=v}}`);
X.SEL = null;

const sq = x0 => [[x0, .2], [x0 + .1, .2], [x0 + .1, .4], [x0, .4]];
const H = (region, roi, pid, part = 1) => ({ region, part, n_parts: 1, roi, pid: pid || "",
  hex: "#123456", amb: "", unk: 0, seeds: [], v: sq(roi / 10) });
const plate = hulls => { X.PLATES.length = 0; X.PLATES.push({ id: "p1", fp: "f", w: 100, h: 100,
  missing: 0, seeds: [], hulls }); return X.PLATES[0]; };
const used = s => [...X.usedRois(s)].sort((a, b) => a - b).join(",");
const sec = polys => ({ plate: 0, pairs: [], polys });

// ---- a plate that never changed: exactly as before ---------------------------
plate([H("Dl", 1), H("Dm", 2), H("Vv", 3)]);
chk("no pids: a pl drawing answers its outline", used(sec([{ region: "Dm", part: 1, roi: 2, pl: "p1" }])), "2");
chk("no pids: an imported drawing (no pl) answers by number+region",
    used(sec([{ region: "Vv", roi: 3 }])), "3");
chk("...and the walk goes to the first undrawn", X.firstUnusedRoi(sec([{ region: "Dl", part: 1, roi: 1, pl: "p1" }])), 2);

// ---- an outline added in front: numbers shift --------------------------------
plate([H("Dc", 1), H("Dl", 2), H("Dm", 3), H("Vv", 4)]);
chk("Dm drawn as ROI 2 still answers Dm (now 3), not Dl",
    used(sec([{ region: "Dm", part: 1, roi: 2, pl: "p1" }])), "3");
chk("an imported drawing with a part answers by region+part",
    used(sec([{ region: "Vv", part: 1, roi: 3 }])), "4");
chk("an old drawing with no part and a stale number answers nothing",
    used(sec([{ region: "Vv", roi: 3 }])), "");

// ---- an outline deleted -------------------------------------------------------
plate([H("Dl", 1), H("Vv", 2)]);
chk("a pl drawing whose outline is gone marks nothing else done",
    used(sec([{ region: "Dm", part: 1, roi: 2, pl: "p1" }])), "");

// ---- two outlines with one name: the id decides --------------------------------
plate([H("Vl", 1, "1"), H("Vl", 2, "7", 2)]);
chk("pid picks the right one of two same-name outlines",
    used(sec([{ region: "Vl", part: 1, roi: 1, pid: "7", pl: "p1" }])), "2");
chk("hullFor: pid first", X.hullFor(X.PLATES[0], { region: "Vl", part: 1, pid: "7" }).roi, 2);
chk("hullFor: a pid the plate no longer has answers nothing (its outline was deleted)",
    X.hullFor(X.PLATES[0], { region: "Vl", part: 1, pid: "99" }), null);
// Two Dm outlines; the first is deleted, the survivor becomes part 1.
plate([H("Dm", 1, "5", 1)]);
chk("a drawing on the deleted Dm (part 1) does not mark the surviving Dm done",
    used(sec([{ region: "Dm", part: 1, roi: 1, pid: "4", pl: "p1" }])), "");
// One of two VI outlines renamed Dl: 05a measures a drawing under VI as VI
// (the old name is still on the plate), so the page counts it there too.
plate([H("Dl", 1, "1"), H("VI", 2, "2")]);
chk("pid on an outline now under another name: counted where 05a measures it",
    used(sec([{ region: "VI", part: 1, roi: 1, pid: "1", pl: "p1" }])), "2");
// An id the shipped set gave to a different region.
plate([H("Y", 1, "2")]);
chk("a pid now on a different region does not attach to it",
    used(sec([{ region: "X", part: 1, roi: 1, pid: "2", pl: "p1" }])), "");

// ---- added (custom) ROIs ------------------------------------------------------------
let P = plate([H("Dl", 1), H("Dm", 2), H("Dc", 3)]);
X.applyCustom(X.PLATES, { p1: [{ region: "Mine", roi: 3 }] });
chk("a custom ROI whose number an outline took is still shown",
    P.hulls.filter(h => h.region === "Mine").map(h => h.roi).join(), "4");
chk("...and a drawing on it counts", used(sec([{ region: "Mine", part: 1, roi: 3, pl: "p1" }])), "4");
P = plate([H("Dl", 1), H("Dm", 2)]);
X.applyCustom(X.PLATES, { p1: [{ region: "Dm", roi: 3 }] });
chk("a custom ROI the atlas now has is not added twice",
    P.hulls.filter(h => h.region === "Dm").length, 1);
P = plate([H("Dl", 1)]);
X.applyCustom(X.PLATES, { p1: [{ region: "Mine", roi: 2 }] });
chk("a custom ROI with a free number keeps it", P.hulls.find(h => h.region === "Mine").roi, 2);

// ---- the study renamed an outline in the Atlas curator --------------------------
plate([H("Dl", 1), H("Dd", 2)]);
X.ATLAS_EDITS.renames = { p1: { Om: "Dd" } };
const old = { region: "Om", part: 1, roi: 2, pl: "p1" };
chk("a drawing under the old name answers the renamed outline", used(sec([old])), "2");
chk("...and keeps the name it was drawn under (nothing rewritten)", old.region, "Om");
chk("the rename is per plate", (X.PLATES[0].id = "p2", used(sec([{ region: "Om", part: 1, roi: 2 }]))), "");
X.ATLAS_EDITS.renames = {};

// ---- an outline changed after ROIs were drawn on it --------------------------------
plate([H("Dl", 1), H("Dm", 2)]);
X.ATLAS_EDITS.changed = { p1: { Dm: "2026-12-15T10:00:00" } };
const pg = { region: "Dm", part: 1, roi: 2, pl: "p1" };
chk("an ROI on a changed outline is listed for a look", X.atlasChanged(sec([pg, { region: "Dl", part: 1, roi: 1 }])).length, 1);
chk("...and still counts", used(sec([pg])), "2");
pg.atlasOk = "2026-12-15T10:00:00";
chk("confirmed after the change: no longer listed", X.atlasChanged(sec([pg])).length, 0);
X.ATLAS_EDITS.changed = { p1: { Dm: "2026-12-16T09:00:00" } };
chk("changed again later: listed again", X.atlasChanged(sec([pg])).length, 1);
X.ATLAS_EDITS.renames = { p1: { Om: "Dm" } };
chk("drawn under an old name, the renamed outline changed: listed",
    X.atlasChanged(sec([{ region: "Om", part: 1, roi: 2, pl: "p1" }])).length, 1);
chk("drawn after the change (stamped): not listed",
    X.atlasChanged(sec([{ region: "Dm", part: 1, roi: 2, pl: "p1", atlasOk: X.changeOf(X.PLATES[0], { region: "Dm" }) }])).length, 0);
X.ATLAS_EDITS.renames = {};
X.ATLAS_EDITS.changed = {};

done();
