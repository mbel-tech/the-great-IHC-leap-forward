// Misread region names, and a choice of ROIs made with another atlas.
//
// Two ways a Wullimann study's outlines stayed grey and could not be drawn:
//
//  - The shipped outlines named plate 71's Dm "Om" (OCR read the book's D as
//    O), so choosing Dm never lit it. The outlines now arrive corrected
//    (atlas_polygons.REGION_ALIASES), and the page corrects what was stored
//    before: a polygon already drawn on "Om" answers the Dm outline, and a
//    choice that says "Om" means Dm. Only on a plate of THIS set.
//  - The ROIs chosen to draw are names kept study-wide. A study that switched
//    from the salmon atlas keeps the salmon names, and every outline not among
//    them is grey. The page now says so, at load and in the ROIs... list.

const { env, load, chk, done } = require("./harness");

const X = load(`{PLATES, S, initState, parseSel, hullOf, REGION_ALIAS, canonRegion,
  selStale, selStaleNotice, selOpen, selCancel, selRegions,
  get SEL(){return SEL}, set SEL(v){SEL=v}}`);

// The page was built from a study on another set, so its map is empty: fill it
// as 04l does for plates_wullimann.
Object.assign(X.REGION_ALIAS, { Om: "Dm", DI: "Dl" });

const hull = (region, part, roi) => ({ region, part, n_parts: 1, roi, hex: "#123456",
  amb: "", unk: false, seeds: [], v: [[.1, .1], [.2, .1], [.2, .2]] });
X.PLATES.length = 0;
X.PLATES.push({ id: "wplate_071", fp: "f71", w: 100, h: 100, missing: 0, seeds: [],
                hulls: [hull("Dm", 1, 1), hull("Vv", 1, 2)] });
X.PLATES.push({ id: "wplate_098", fp: "f98", w: 100, h: 100, missing: 0, seeds: [],
                hulls: [hull("Dl", 1, 1), hull("DP", 1, 2)] });

// ---- the names -----------------------------------------------------------------

chk("Om reads as Dm", X.canonRegion("Om"), "Dm");
chk("a correct name is unchanged", X.canonRegion("Vv"), "Vv");
chk("case-sensitive: DP stays DP", X.canonRegion("DP"), "DP");

// ---- polygons drawn before the fix ------------------------------------------------

const poly = (region) => ({ region, part: 1, roi: 1, v: [10, 10, 20, 10, 20, 20] });
const stored = {
  A: { plate_id: "wplate_071", plate_fp: "f71", plate_px: "100x100", assigned: true,
       polys: [poly("Om"), poly("Vv")], pairs: [] },
  // A section still on a plate of another atlas: its names are that atlas's.
  B: { plate_id: "plate_071", plate_fp: "zz", plate_px: "100x100", assigned: true,
       polys: [poly("Om")], pairs: [] },
};
const S2 = X.initState(JSON.stringify(stored), null);
chk("a polygon drawn on Om is Dm now", S2.A.polys.map(p => p.region).join(), "Dm,Vv");
chk("...and answers the Dm outline",
    !!X.hullOf(X.PLATES[0], S2.A.polys[0]) && X.hullOf(X.PLATES[0], S2.A.polys[0]).region, "Dm");
chk("a section on another atlas's plate keeps its names", S2.B.polys[0].region, "Om");

// ---- the ROI choice ------------------------------------------------------------------

chk("a choice saying Om means Dm", JSON.stringify(X.parseSel('["Om","Vv"]')), '["Dm","Vv"]');
chk("Om and Dm in one choice are one region", JSON.stringify(X.parseSel('["Dm","Om"]')), '["Dm"]');

// A choice made on the salmon atlas: POA and Vd are not in these plates.
X.SEL = ["Dm", "POA", "Vd"];
chk("names this atlas lacks are found", X.selStale().join(), "POA,Vd");
chk("...and counted at load", X.selStaleNotice(), 2);
chk("...and said in the notices row", /2 of the 3 regions chosen to draw are not in this atlas/
    .test(env.els.selWarn.textContent), true);
chk("...naming them", /POA, Vd/.test(env.els.selWarn.textContent), true);
chk("...and shown", env.els.selWarn.style.display, "");
X.selOpen();
chk("the ROIs... list names them as chosen with another atlas",
    /POA[\s\S]*chosen with another atlas/.test(env.els.selList.innerHTML), true);
X.selCancel();

X.SEL = ["Dm", "Dl"];
chk("a choice this atlas has in full is not stale", X.selStaleNotice(), 0);
chk("...and the notice is hidden", env.els.selWarn.style.display, "none");
X.SEL = null;
chk("nothing chosen is never stale", X.selStale().length, 0);

done();
