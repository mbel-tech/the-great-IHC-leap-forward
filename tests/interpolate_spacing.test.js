// Learning an atlas's spacing from the anchors. The salmon atlas records no
// section levels, and its plates were selected, not cut evenly; two anchors of
// one fish n sections apart on plates p and q say the plates from p to q span
// n sections, and over many pairs and fish (each with its own interval) that
// gives each gap between neighbouring plates.

const { env, load, chk, note, done } = require("./harness");
const { els } = env;

const X = load(`{DATA, PLATES, S, rows, select, render, onSlideUser, interpToggle,
  interpPlate, isInterp, learnGaps, anchorPairs, spacingDepths, LEARN_MIN_PAIRS,
  get INTERP_SPACING(){return INTERP_SPACING},
  set active(v){active=v}, get active(){return active}}`);

note("\nlearnGaps recovers uneven spacing\n");
{
  // Eleven plates; the gap from plate 4 to 5 is three times the others (the
  // atlas skipped sections there). Two fish, cut at different intervals.
  const truth = [1, 1, 1, 1, 3, 1, 1, 1, 1, 1];
  const span = (p, q) => truth.slice(p, q).reduce((a, b) => a + b, 0);
  const pairs = [];
  for(const [key, s] of [["A", 2], ["B", 3.5]])
    for(const [p, q] of [[0, 2], [2, 4], [4, 5], [5, 7], [7, 10], [1, 3], [3, 5], [6, 9]])
      pairs.push({p, q, n: s * span(p, q), key});
  const g = X.learnGaps(pairs, 11);
  const r = g[4] / ((g[0] + g[1] + g[2] + g[3] + g[5] + g[6] + g[7] + g[8] + g[9]) / 9);
  chk("the wide gap is found about three times the others", r > 2.5 && r < 3.5, true);
  chk("...the rest stay about even", g.filter((_, k) => k !== 4).every(v => v > 0.8 && v < 1.25), true);
  chk("a gap no pair covers keeps 1", X.learnGaps([{p: 0, q: 2, n: 4, key: "A"}], 5)[3], 1);

  // One mis-placed anchor: one pair of fish B says 4x too many sections.
  const bad = pairs.map((pr, i) => i === 10 ? Object.assign({}, pr, {n: pr.n * 4}) : pr);
  const gb = X.learnGaps(bad, 11);
  const rb = gb[4] / ((gb[0] + gb[1] + gb[2] + gb[3] + gb[5] + gb[6] + gb[7] + gb[8] + gb[9]) / 9);
  chk("one wrong pair barely moves it", rb > 2.4 && rb < 3.6, true);
  chk("...nor the other gaps", gb.filter((_, k) => k !== 4).every(v => v > 0.7 && v < 1.4), true);
}

note("\nwhat counts as enough\n");
{
  const one = ["A", "B", "C", "D"].map(key => ({p: 0, q: 3, n: 6, key}));
  X.spacingDepths(X.PLATES, one);
  chk("four fish with one pair each say nothing about the atlas", X.INTERP_SPACING.how, "even");
}

note("\nanchorPairs\n");
chk("consecutive anchors, positions apart, plates ordered",
    JSON.stringify(X.anchorPairs([{plate: 10, pos: 1}, {plate: null, pos: 2},
                                  {plate: 7, pos: 5}], "A")),
    JSON.stringify([{p: 7, q: 10, n: 4, key: "A"}]));
chk("not across a barrier, not on the same plate",
    X.anchorPairs([{plate: 3}, {barrier: true, plate: null}, {plate: 5}, {plate: 5}], "A").length, 0);

note("\nin the page\n");
els["animal"].value = "AN207";
els["marker"].value = "AF568";
X.render();
X.interpToggle(true);
const U = X.rows().map(d => d.uid);
chk("the series is long enough", U.length >= 13, true);
// Anchors every three sections. Plates: 10, 13, 16, then a jump of 9 plates in
// three sections, then 28 - so learning has something uneven to see.
const place = (i, p) => { X.select(U[i], true); X.active = U[i]; X.onSlideUser(p); };
place(0, 10); place(3, 13); place(6, 16);
chk("two pairs in one fish: still even", X.INTERP_SPACING.how, "even");
chk("...and says how many it has", X.INTERP_SPACING.pairs, 2);
place(9, 25); place(12, 28);
X.interpPlate(U[1]);
chk("four pairs in one fish (three constraints): learned", X.INTERP_SPACING.how, "learned");
chk("...from one fish", X.INTERP_SPACING.fish, 1);
chk("...the note says so", els["interpSpacing"].textContent.startsWith("Spacing: learned from 4"), true);
chk("the anchors are still the anchors", X.S[U[9]].plate, 25);
chk("a section between anchors is still suggested", X.isInterp(U[10]), true);
const v = X.interpPlate(U[10]);
chk("...on a plate between its anchors", v > 25 && v < 28, true);

note("\nan atlas with its own levels is never overridden\n");
{
  const plates = [{level: 0}, {level: 1}, {level: 5}, {level: 6}];
  const pairs = Array.from({length: 6}, () => ({p: 0, q: 3, n: 3, key: "A"}));
  chk("levels win", JSON.stringify(X.spacingDepths(plates, pairs)), "[0,1,5,6]");
}

done();
