// How sure a plate suggestion is, and suggestions past the end anchors: the
// hide-one accuracy check, the likely range it gives each suggestion, the flag
// on an anchor far off its fish's trend, and the fill out to the atlas's ends -
// shown differently and exported as "...+extrapolated", with the 0/1
// plate_interpolated column meaning what it always did.

const { env, load, chk, note, done } = require("./harness");
const { els, blobs } = env;

const X = load(`{DATA, PLATES, S, rows, select, exportCsv, cellClass, cellTag, render,
  onSlideUser, markAssigned, undoLast, interpAll, interpPlate, isInterp, interpToggle,
  interpolatePlates, theilSen, crossCheck, oddAnchors, seriesMeta, likelyRange, quantile,
  interpMeta, isExtrap, oddAnchor, hasPlateWork, runCheck, rangeOf,
  set active(v){active=v}, get active(){return active}}`);

const even = n => Array.from({length: n}, (_, i) => i);
const ser = (plates, extra = {}) => plates.map((p, i) =>
  Object.assign({uid: "u" + i, plate: p, pos: i, skip: false, barrier: false}, extra[i] || {}));

note("\nthe pieces\n");
{
  const f = X.theilSen([{x: 0, y: 0}, {x: 1, y: 2}, {x: 2, y: 4}, {x: 3, y: 6}, {x: 4, y: 40}]);
  chk("Theil-Sen ignores one wild point", f.b, 2);
  chk("...and no slope without two positions", X.theilSen([{x: 1, y: 1}, {x: 1, y: 3}]), null);
  chk("80th percentile", X.quantile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.8), 8);
}

note("\nthe hide-one check\n");
{
  // Anchors every 2 sections, one plate per section: every hidden anchor is
  // predicted exactly.
  const list = ser([10, null, 12, null, 14, null, 16, null, 18]);
  const acc = {inner: [], ends: []};
  X.crossCheck(list, even(40), acc);
  chk("each anchor with one either side is checked", acc.inner.length, 3);
  chk("...on a straight series, exactly", acc.inner.every(t => t.err === 0), true);
  chk("the end anchors are checked against the fill past the ends", acc.ends.length, 2);
  chk("...exactly too", acc.ends.every(t => t.err === 0), true);
  const bent = ser([10, null, 12, null, 20, null, 16, null, 18]);
  const acc2 = {inner: [], ends: []};
  X.crossCheck(bent, even(40), acc2);
  chk("a wrong anchor shows as a miss", Math.max(...acc2.inner.map(t => t.err)) >= 5, true);
  const bar = ser([10, null, 12, null, 14], {2: {plate: null, barrier: true}});
  const acc3 = {inner: [], ends: []};
  X.crossCheck(bar, even(40), acc3);
  chk("nothing is checked across a barrier", acc3.inner.length, 0);
}

note("\nodd anchors\n");
{
  const odd = {};
  X.oddAnchors(ser([10, null, 12, null, 24, null, 16, null, 18, null, 20, null, 22]), even(40), odd);
  chk("the anchor off its fish's line is flagged", Object.keys(odd).join(), "u4");
  chk("...with the plate the line points at", odd.u4, 14);
  const end = {};
  X.oddAnchors(ser([10, null, 12, null, 14, null, 16, null, 18, null, 32]), even(40), end);
  chk("...also at the end of a run", Object.keys(end).join(), "u10");
  const none = {};
  X.oddAnchors(ser([10, null, 12, null, 15, null, 16, null, 18, null, 20]), even(40), none);
  chk("a plate one off the line is not", Object.keys(none).length, 0);
  const four = {};
  // Four anchors, the third wrong: too few to tell which one is (a fit
  // without the right end anchor would point at it instead).
  X.oddAnchors(ser([14, null, 16, null, 30, null, 20]), even(40), four);
  chk("fewer than six anchors are never flagged", Object.keys(four).length, 0);
  // An unevenly cut atlas taken as even: the line bends a little everywhere.
  const uneven = [0, 1, 2, 3, 3.5, 4, 4.5, 5, 7, 9, 11, 12, 13, 14, 15];
  const un = {};
  X.oddAnchors(ser([0, null, 2, null, 4, null, 6, null, 8, null, 10, null, 12, null, 14]), uneven, un);
  chk("an uneven atlas does not set off flags", Object.keys(un).length, 0);
}

note("\npast the end anchors\n");
{
  const list = ser([null, null, null, 10, null, 12, null, 14, null, null, null]);
  const sugg = X.interpolatePlates(list, even(40)), meta = {};
  X.seriesMeta(list, even(40), sugg, {}, meta);
  chk("filled out before the first anchor", [sugg.u0, sugg.u1, sugg.u2].join(" "), "7 8 9");
  chk("...and after the last", [sugg.u8, sugg.u9, sugg.u10].join(" "), "15 16 17");
  chk("...marked as past the ends", meta.u0.x && meta.u10.x && !meta.u4.x, true);
  chk("...further from the anchor, further in h", meta.u0.h, 3);
  const two = ser([null, 10, null, 12, null]);
  const s2 = X.interpolatePlates(two, even(40)), m2 = {};
  X.seriesMeta(two, even(40), s2, {}, m2);
  chk("not with only two anchors", "u0" in s2 || "u4" in s2, false);
  // The atlas has 12 plates: the fill stops at its last one, not beyond.
  const end = ser([4, null, 6, null, 8, null, null, null, null, null, null, null, null, null]);
  const s3 = X.interpolatePlates(end, even(12)), m3 = {};
  X.seriesMeta(end, even(12), s3, {}, m3);
  chk("the fill stops where the atlas ends", ["u5", "u6", "u7", "u8", "u9"].map(u => s3[u] === undefined ? "-" : s3[u]).join(" "), "9 10 11 - -");
  const sk = ser([null, null, 10, null, 12, null, 14], {1: {skip: true}});
  const s4 = X.interpolatePlates(sk, even(40)), m4 = {};
  X.seriesMeta(sk, even(40), s4, {}, m4);
  chk("an excluded section past the end gets nothing but keeps its place", [s4.u0, s4.u1].join(" "), "8 ");
  const od = ser([null, 30, null, 12, null, 14, null, 16]);
  const s5 = X.interpolatePlates(od, even(40)), m5 = {};
  X.seriesMeta(od, even(40), s5, {u1: 10}, m5);
  chk("nothing is drawn on from an end anchor that is itself odd", s5.u0, undefined);
  const o6 = ser([null, 15, null, null, 18, null, null, 21, null, null, 36]);
  const s6 = X.interpolatePlates(o6, even(40)), m6 = {};
  X.seriesMeta(o6, even(40), s6, {u10: 24}, m6);
  chk("...and an odd anchor does not bend the trend at the other end", s6.u0, 14);
  // An anchor on a plate with no picture: the fill stops there.
  const d7 = even(40); d7[16] = null;
  const o7 = ser([10, null, 12, null, 14, null, 16, null, null]);
  const s7 = X.interpolatePlates(o7, d7), m7 = {};
  X.seriesMeta(o7, d7, s7, {}, m7);
  chk("the fill does not run over an anchor on a missing plate", ["u6", "u7", "u8"].map(u => s7[u] === undefined ? "-" : s7[u]).join(" "), "- - -");
}

note("\nthe likely range\n");
{
  const m = {want: 20.2, lo: 18, hi: 24, x: false};
  chk("plates within the half-width", X.likelyRange(m, 20, 1.5, even(40)).join("-"), "19-21");
  chk("...never past the anchors", X.likelyRange(m, 20, 5, even(40)).join("-"), "18-24");
  chk("...give or take the slack asked for", X.likelyRange(m, 20, 5, even(40), 1).join("-"), "17-25");
  chk("...always holding the suggestion", X.likelyRange(m, 20, 0, even(40)).join("-"), "20-20");
}

// ---- in the page ---------------------------------------------------------------
els["animal"].value = "AN207";
els["marker"].value = "AF568";
X.render();
const U = X.rows().map(d => d.uid);
chk("(a long enough series)", U.length >= 14, true);
const set = (i, p) => { X.select(U[i], true); X.active = U[i]; X.onSlideUser(p); };
note("\nin the page\n");
X.interpToggle(true);
set(4, 14); set(6, 16); set(8, 18);
chk("before the first anchor is suggested", X.interpPlate(U[0]), 10);
chk("...shown as less certain", X.cellClass(U[0]).split(" ").includes("extrap"), true);
chk("...with a ? after the plate", X.cellTag(U[0]).endsWith("?"), true);
chk("between anchors is not", X.isExtrap(U[5]), false);
chk("nothing is written to the store", X.hasPlateWork(X.S[U[0]]), false);
X.select(U[0], true); X.active = U[0];
chk("the plate panel says it is past the ends", els["plGuess"].textContent.includes("past the end anchors"), true);

note("\nthe export\n");
blobs.length = 0;
X.exportCsv();
const pl = blobs[0].split("\n").filter(Boolean).map(l => l.split(","));
const col = n => pl[0].indexOf(n), row = u => pl.slice(1).find(r => r[0] === u);
chk("a section past the ends is exported as a suggestion", row(U[0])[col("plate_interpolated")], "1");
chk("...saying it was extrapolated", row(U[0])[col("interp_spacing")], "even+extrapolated");
chk("...a section between anchors as before", row(U[5])[col("interp_spacing")], "even");

note("\nan odd anchor\n");
set(10, 20); set(12, 40); set(13, 23);
chk("the anchor far off the trend is flagged", X.oddAnchor(U[12]) !== undefined, true);
chk("...in the strip", X.cellTag(U[12]).includes(`data-ic="warning"`), true);
chk("...not its neighbours", X.oddAnchor(U[10]), undefined);
X.select(U[12], true); X.active = U[12];
chk("...and the plate panel says why", els["plGuess"].textContent.includes("Off this fish's trend"), true);
set(0, 10); X.runCheck();
chk("the check under the button counts it", els["interpCheck"].textContent.includes("1 anchor(s) sit off"), true);
chk("...and reports the hidden-anchor check", els["interpCheck"].textContent.includes("Checked on"), true);
X.select(U[5], true); X.active = U[5];
const rg = X.rangeOf(U[5]);
chk("a suggestion between anchors gets a likely range", Array.isArray(rg) && rg[0] <= X.interpPlate(U[5]) && X.interpPlate(U[5]) <= rg[1], true);
chk("...said in the plate panel", /likely/.test(els["plGuess"].textContent), true);

note("\nswitched off\n");
X.interpToggle(false);
chk("no fill past the ends", X.isInterp(U[0]), false);
chk("no flags", X.oddAnchor(U[12]), undefined);
chk("no check line", els["interpCheck"].textContent, "");

done();
