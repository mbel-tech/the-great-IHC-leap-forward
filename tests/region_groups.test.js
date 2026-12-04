// A REGION GROUP's outline (TN: the salmon tuberal nuclei, ls_regions) answers
// to the atlas names it pools, in the two places the page matches by name.
//
//  - A section curated BEFORE the group was switched on holds polygons named
//    after one of the members. 06a counts them as TN, so the guided walk must
//    treat the TN outline as answered rather than ask for it again (the same
//    tissue would be measured twice).
//  - An ROI selection saved before the switch names the members; it must still
//    select the TN outline.

const { load, chk, done } = require("./harness");

const X = load(`{PLATES, S, usedRois, firstUnusedRoi, isSel, selRank,
  get SEL(){return SEL}, set SEL(v){SEL=v}, set active(v){active=v}}`);

const sq = x0 => [[x0, .2], [x0 + .1, .2], [x0 + .1, .4], [x0, .4]];
const HULLS = [
  { region: "Dl", part: 1, n_parts: 1, roi: 1, hex: "#111111", amb: "", unk: 0, seeds: [], v: sq(.05) },
  { region: "TN", part: 1, n_parts: 1, roi: 2, hex: "#222222", amb: "", unk: 0, seeds: [], v: sq(.40),
    members: ["Nucleus Anterior tuberal", "Nucleus Lateral tuberal"] },
];
X.PLATES.length = 0;
X.PLATES.push({ id: "p1", fp: "f", w: 100, h: 100, missing: 0, seeds: [], hulls: HULLS });

const old = { region: "Nucleus Lateral tuberal", roi: 5, part: 1, v: sq(.4) };
X.S.A = { plate: 0, pairs: [], polys: [old] };
X.active = "A";
chk("a polygon under a member's name answers the TN outline",
    [...X.usedRois(X.S.A)].sort().join(","), "2");
chk("...so the walk goes to nothing on this plate after Dl",
    X.firstUnusedRoi(X.S.A), 1);

X.S.B = { plate: 0, pairs: [], polys: [] };
chk("an empty section still asks for TN", X.firstUnusedRoi({ ...X.S.B, polys:
    [{ region: "Dl", roi: 1, part: 1, v: sq(.05) }] }), 2);

X.SEL = ["Nucleus Anterior tuberal"];
chk("a selection saved under a member's name selects TN", X.isSel(HULLS[1]), true);
chk("...and ranks it", X.selRank(HULLS[1]), 1);
chk("...and leaves Dl unselected", X.isSel(HULLS[0]), false);
X.SEL = null;
chk("no selection: every outline is selected", X.isSel(HULLS[1]), true);

done();
