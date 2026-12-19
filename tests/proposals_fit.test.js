// Atlas proposals, the fit: a plate's brain silhouette onto a section's tissue
// outline (fitSil / applyFit), and the corner densifier.
//
// Synthetic shapes only: a two-lobed, deliberately lopsided silhouette (so a
// mirror image is not an equally good answer), warped by a known affine into
// "tissue". The fit is judged by where plate points land against where the
// known transform puts them.

const { load, chk, note, done } = require("./harness");
const X = load(`{fitSil, applyFit, densify, clipPoly, PROP_MIN_SCORE}`);

const P = {w: 1000, h: 800};
// Two lobes, unequal, in plate fractions.
const SIL = [];
for (let i = 0; i < 120; i++) {
  const f = 2 * Math.PI * i / 120;
  const r = 1 + 0.32 * Math.cos(2 * f) + 0.18 * Math.sin(f) + 0.08 * Math.cos(3 * f);
  SIL.push([0.5 + 0.3 * r * Math.cos(f), 0.5 + 0.33 * r * Math.sin(f)]);
}
const px = ([x, y]) => [x * P.w, y * P.h];

function affine(scale, deg, tx, ty, mirror) {
  const t = deg * Math.PI / 180, c = Math.cos(t) * scale, s = Math.sin(t) * scale;
  const m = mirror ? -1 : 1;
  return ([x, y]) => [c * m * x - s * y + tx, s * m * x + c * y + ty];
}
const ring = (pts, T) => pts.map(p => T(px(p))).flat();
const corners = [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8], [0.5, 0.5]].map(px);
function worst(F, T, pts) {
  let w = 0;
  for (const p of pts) {
    const [a, b] = X.applyFit(F, p[0], p[1]), [c, d] = T(p);
    w = Math.max(w, Math.hypot(a - c, b - d));
  }
  return w;
}
const diagOf = T => { const a = T([0, 0]), b = T([P.w, P.h]); return Math.hypot(a[0] - b[0], a[1] - b[1]); };

note("\n(1) a known affine is recovered\n");
{
  const T = affine(1.3, 25, 300, 150, false);
  const F = X.fitSil(SIL, P, [ring(SIL, T)], {rot: -25});
  chk("a fit is returned", !!F, true);
  chk("corners within 3% of the plate diagonal", worst(F, T, corners) < 0.03 * diagOf(T), true);
  chk("score above 0.85", F.score > 0.85, true);
  chk("not low", F.low, false);
}

note("\n(2) mirrored and upside down, with no rotation hint\n");
{
  const T = affine(0.9, 180, 1400, 1100, true);
  const F = X.fitSil(SIL, P, [ring(SIL, T)], {rot: 0});
  chk("corners within 3%", worst(F, T, corners) < 0.03 * diagOf(T), true);
}

note("\n(3) a torn piece does not drag the fit\n");
let intactScore;
{
  const T = affine(1.1, 10, 200, 100, false);
  intactScore = X.fitSil(SIL, P, [ring(SIL, T)], {rot: -10}).score;
  // Keep x <= 0.72: about a quarter of the right lobe is gone.
  const cut = X.clipPoly(SIL, -1, 0, 0.72);
  const F = X.fitSil(SIL, P, [ring(cut, T)], {rot: -10});
  const left = [[0.25, 0.35], [0.3, 0.6], [0.45, 0.5], [0.4, 0.3]].map(px);
  chk("intact side within 5%", worst(F, T, left) < 0.05 * diagOf(T), true);
  chk("score lower than intact", F.score < intactScore, true);
}

note("\n(4) lobes pushed apart are fitted one by one\n");
{
  const T = affine(1.0, 0, 100, 100, false);
  const shift = 0.15 * P.w;
  const L = X.clipPoly(SIL, -1, 0, 0.5), R = X.clipPoly(SIL, 1, 0, -0.5);
  const TR = p => { const q = T(p); return [q[0] + shift, q[1]]; };
  const F = X.fitSil(SIL, P, [ring(L, T), ring(R, TR)], {rot: 0});
  chk("halves are used", !!F.halves, true);
  const inL = [[0.3, 0.4], [0.35, 0.6], [0.42, 0.5]].map(px);
  const inR = [[0.65, 0.45], [0.7, 0.55], [0.6, 0.6]].map(px);
  chk("left lobe within 4%", worst(F, T, inL) < 0.04 * diagOf(T), true);
  chk("right lobe within 4%", worst(F, TR, inR) < 0.04 * diagOf(T), true);
}

note("\n(5) something that is not this brain is low confidence\n");
{
  // A torn-off ribbon of tissue: no brain-shaped fit can cover it, because the
  // fit may stretch one way only so far (sections are not that distorted).
  const ribbon = [0, 0, 1200, 0, 1200, 60, 0, 60];
  const F = X.fitSil(SIL, P, [ribbon], {rot: 0});
  chk("low", !F || F.low, true);
  chk("threshold is a named constant", typeof X.PROP_MIN_SCORE, "number");
}

note("\n(6) nothing to fit\n");
chk("no tissue -> null", X.fitSil(SIL, P, [], {rot: 0}), null);
chk("no silhouette -> null", X.fitSil([], P, [ring(SIL, affine(1, 0, 0, 0))], {rot: 0}), null);

note("\n(7) densify\n");
{
  const sq = [0, 0, 300, 0, 300, 300, 0, 300];
  const d = X.densify(sq, 15, 200);
  chk("a 300 px square at 15 px has >= 80 corners", d.length / 2 >= 80, true);
  chk("...capped", X.densify(sq, 15, 60).length / 2 <= 60, true);
  chk("...original corners kept", d.slice(0, 2).join(), "0,0");
}

done();
