"""Pure logic of the count check: where a crop sits, which crops are drawn,
how a human's points are matched to detected nuclei, and the agreement
statistics. No file or config access; the stages 05e, 06m and 06n call it.

All coordinates are pixels. Points are (x, y); label images are indexed
[y, x]. Nothing here changes a count the pipeline has already produced.
"""

import math
import random

import numpy as np
from scipy import ndimage

NAN = float("nan")


# ---- crop placement and sampling -------------------------------------------

def place_window(box, side_px, margin_px, inside):
    """Window (x0, y0, w, h) in CZI pixels for one crop, inside `box`.

    `box` carries czi_x0, czi_y0, czi_w, czi_h. The window is `side_px` square
    but clamped to the box, so a small box gives a smaller crop (w, h are its
    real size). Among positions that keep `margin_px` from the box edge it
    takes the one nearest the box centre whose window centre satisfies
    `inside(x, y)`. When the margin does not fit on either axis (one is
    enough), or no position satisfies `inside`, the window is centred in the
    box on both axes.
    """
    bx, by = int(box["czi_x0"]), int(box["czi_y0"])
    bw, bh = int(box["czi_w"]), int(box["czi_h"])
    w, h = min(int(side_px), bw), min(int(side_px), bh)
    cx0, cy0 = bx + (bw - w) // 2, by + (bh - h) // 2

    lo_x, hi_x = bx + margin_px, bx + bw - margin_px - w
    lo_y, hi_y = by + margin_px, by + bh - margin_px - h
    if hi_x < lo_x or hi_y < lo_y:
        return (cx0, cy0, w, h)

    step = max(1, int(side_px) // 8)

    def axis(lo, hi):
        vals = set(range(lo, hi + 1, step))
        vals.add(lo)
        vals.add(hi)
        return sorted(vals)

    xs, ys = axis(lo_x, hi_x), axis(lo_y, hi_y)
    # the centred position when it keeps the margin, so it wins ties
    cand_x = xs + ([cx0] if lo_x <= cx0 <= hi_x else [])
    cand_y = ys + ([cy0] if lo_y <= cy0 <= hi_y else [])
    best = None
    for x in cand_x:
        for y in cand_y:
            d = (x - cx0) ** 2 + (y - cy0) ** 2
            if best is not None and d >= best[0]:
                continue
            if inside(x + w / 2.0, y + h / 2.0):
                best = (d, x, y)
    if best is None:
        return (cx0, cy0, w, h)
    return (best[1], best[2], w, h)


def stratified_sample(rows, n, keys, seed):
    """Up to `n` distinct rows, round-robin over animals first, then over the
    other strata within each animal.

    `keys[0]` is the top level (the animal); the rest of `keys` together make
    the stratum within it. Each draw takes the next top-level group in turn,
    and from it the next of its strata in turn, so a sample smaller than the
    number of strata still spans every top-level group. One seeded shuffled
    order of all the strata is shared by the groups, each group starting at
    its own offset into it (the group's place in the shuffled group order), so
    with as many groups as strata each stratum is drawn about equally often
    across groups. The group order, the stratum order and the rows within each
    stratum are shuffled by `random.Random(seed)`. Same input and seed give the
    same list.
    """
    rng = random.Random(seed)
    top, inner = keys[0], tuple(keys[1:])
    tree = {}
    for row in rows:
        sub = tree.setdefault(str(row.get(top)), {})
        sub.setdefault(tuple(str(row.get(k)) for k in inner), []).append(row)
    order = sorted({k for sub in tree.values() for k in sub})
    rng.shuffle(order)
    for g in sorted(tree):
        for key in sorted(tree[g]):
            rng.shuffle(tree[g][key])
    names = sorted(tree)
    rng.shuffle(names)
    # [strata of the group, the next place in `order` to look at]
    groups = [[tree[g], j % len(order) if order else 0] for j, g in enumerate(names)]
    out = []
    while len(out) < n and any(q for g in groups for q in g[0].values()):
        for g in groups:
            if len(out) >= n:
                break
            for step in range(len(order)):
                k = (g[1] + step) % len(order)
                q = g[0].get(order[k])
                if q:
                    out.append(q.pop())
                    g[1] = k + 1
                    break
    return out


def density_tertile(values):
    """0, 1 or 2 per value: its tertile by rank (ties broken by position)."""
    n = len(values)
    order = sorted(range(n), key=lambda i: (values[i], i))
    out = [0] * n
    for rank, i in enumerate(order):
        out[i] = min(2, rank * 3 // n)
    return out


# ---- matching ---------------------------------------------------------------

def _centroids(labels):
    ids = [int(i) for i in np.unique(labels) if i > 0]
    if not ids:
        return {}
    com = ndimage.center_of_mass(np.ones_like(labels, dtype=np.uint8), labels, ids)
    return {i: (float(c[1]), float(c[0])) for i, c in zip(ids, com)}


def match_points(labels, points, tol_px, window, split_px=None):
    """Match one human's points to the detected labels of one crop.

    `labels` is the label image cropped to the window, in the same frame as
    `points` (origin at the window's top-left). `window` is (x0, y0, w, h) in
    that frame, typically (0, 0, w, h). Detected objects are the labels whose
    centroid lies in [x0, x0+w) x [y0, y0+h); human points are the points in
    the same box.

    A point under a detected label goes to that label. Any other point goes to
    the nearest detected centroid within `tol_px`, whether or not that label
    already has a point (if it does, that is a merge). A label takes one true positive (the point nearest its
    centroid); further points on it are misses and the label counts once in
    `merges`. A label with no point is a false positive; one whose centroid is
    within `split_px` (default 2 * tol_px) of a matched label's is also a
    split candidate.

    Returns n_human, n_detected, tp, fp, fn, merges, split_candidates, and
    matched [(point_idx, label)], missed [point_idx], false [label].
    """
    wx, wy, ww, wh = window
    if split_px is None:
        split_px = 2.0 * tol_px
    cents = {i: c for i, c in _centroids(labels).items()
             if wx <= c[0] < wx + ww and wy <= c[1] < wy + wh}
    ids = sorted(cents)

    pts = [(i, float(p[0]), float(p[1])) for i, p in enumerate(points)
           if wx <= p[0] < wx + ww and wy <= p[1] < wy + wh]
    h, w = labels.shape

    owner = {}                                   # label -> [point idx]
    loose = []
    for i, x, y in pts:
        lab = int(labels[min(h - 1, max(0, int(y))), min(w - 1, max(0, int(x)))])
        if lab in cents:
            owner.setdefault(lab, []).append(i)
        else:
            loose.append((i, x, y))

    pos = {i: (x, y) for i, x, y in pts}
    missed = []
    for i, x, y in loose:
        near = sorted((math.hypot(cents[l][0] - x, cents[l][1] - y), l) for l in ids)
        near = [(d, l) for d, l in near if d <= tol_px]
        if near:
            owner.setdefault(near[0][1], []).append(i)
        else:
            missed.append(i)

    matched, merges = [], 0
    for lab in sorted(owner):
        idx = owner[lab]
        cx, cy = cents[lab]
        idx = sorted(idx, key=lambda i: (math.hypot(pos[i][0] - cx, pos[i][1] - cy), i))
        matched.append((idx[0], lab))
        if len(idx) > 1:
            merges += 1
            missed.extend(idx[1:])
    matched.sort()
    missed.sort()

    false = [l for l in ids if l not in owner]
    matched_c = [cents[l] for l in owner]
    split = sum(1 for l in false
                if any(math.hypot(cents[l][0] - c[0], cents[l][1] - c[1]) <= split_px
                       for c in matched_c))
    tp = len(matched)
    return {"n_human": len(pts), "n_detected": len(ids), "tp": tp,
            "fp": len(false), "fn": len(pts) - tp, "merges": merges,
            "split_candidates": split, "matched": matched, "missed": missed,
            "false": false}


def match_point_sets(a, b, tol_px):
    """Greedy nearest one-to-one pairing of two point lists within `tol_px`.

    `b` is treated as "detected": returns tp, fp (b unpaired), fn (a unpaired).
    """
    pairs = sorted((math.hypot(p[0] - q[0], p[1] - q[1]), i, j)
                   for i, p in enumerate(a) for j, q in enumerate(b))
    ua, ub, tp = set(), set(), 0
    for d, i, j in pairs:
        if d > tol_px:
            break
        if i in ua or j in ub:
            continue
        ua.add(i)
        ub.add(j)
        tp += 1
    return {"tp": tp, "fp": len(b) - tp, "fn": len(a) - tp}


# ---- statistics -------------------------------------------------------------

def prf(tp, fp, fn):
    """(precision, recall, F1); NaN where the denominator is 0."""
    p = tp / (tp + fp) if tp + fp else NAN
    r = tp / (tp + fn) if tp + fn else NAN
    f = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else NAN
    return p, r, f


def log_ratio(detected, human):
    return math.log(detected + 0.5) - math.log(human + 0.5)


def bland_altman(ratios):
    """Mean bias and 95% limits of agreement (1.96 SD) of log ratios."""
    r = np.asarray(ratios, dtype=float)
    n = int(r.size)
    if n == 0:
        return {"bias": NAN, "loa_low": NAN, "loa_high": NAN, "n": 0}
    bias = float(r.mean())
    sd = float(r.std(ddof=1)) if n > 1 else NAN
    return {"bias": bias, "loa_low": bias - 1.96 * sd,
            "loa_high": bias + 1.96 * sd, "n": n}


#: Fewest animals for which a bootstrap CI is shown; with fewer the percentile
#: bootstrap over animals is too coarse to mean anything.
MIN_ANIMALS = 6


def _percentile_ci(v):
    v = v[np.isfinite(v)]
    if not v.size:
        return NAN, NAN
    lo, hi = np.percentile(v, (2.5, 97.5))
    return float(lo), float(hi)


def bootstrap_prf(units, reps=2000, seed=1):
    """Bootstrap 95% CIs of pooled recall and precision over animals.

    `units` is [(animal, tp, fp, fn)], one per crop. Animals (not crops) are
    resampled with replacement `reps` times (numpy, seeded); each replicate
    pools the counts of the animals drawn. The CI is the 2.5 and 97.5
    percentiles of the replicates that are defined. Fewer than MIN_ANIMALS
    animals give NaN (the percentile bootstrap is only approximate, and
    coarse with few animals).
    """
    per = {}
    for a, tp, fp, fn in units:
        t = per.setdefault(str(a), [0, 0, 0])
        t[0] += tp
        t[1] += fp
        t[2] += fn
    out = {"animals": len(per), "recall_ci_low": NAN, "recall_ci_high": NAN,
           "precision_ci_low": NAN, "precision_ci_high": NAN}
    if len(per) < MIN_ANIMALS:
        return out
    arr = np.array([per[a] for a in sorted(per)], dtype=float)
    rng = np.random.default_rng(int(seed))
    idx = rng.integers(0, len(arr), size=(int(reps), len(arr)))
    tot = arr[idx].sum(axis=1)                    # reps x (tp, fp, fn)
    tp, fp, fn = tot[:, 0], tot[:, 1], tot[:, 2]
    with np.errstate(invalid="ignore", divide="ignore"):
        rec = tp / (tp + fn)
        prec = tp / (tp + fp)
    out["recall_ci_low"], out["recall_ci_high"] = _percentile_ci(rec)
    out["precision_ci_low"], out["precision_ci_high"] = _percentile_ci(prec)
    return out


def bootstrap_mean(units, reps=2000, seed=1):
    """Bootstrap 95% CI of the mean of crop values, resampling animals.

    `units` is [(animal, value)], one per crop (NaN values are left out).
    Animals are resampled with replacement `reps` times (numpy, seeded); each
    replicate is the mean over the crops of the animals drawn. The CI is the
    2.5 and 97.5 percentiles. Fewer than MIN_ANIMALS animals give NaN.
    """
    per = {}
    for a, v in units:
        if v == v:
            t = per.setdefault(str(a), [0.0, 0])
            t[0] += float(v)
            t[1] += 1
    out = {"animals": len(per), "ci_low": NAN, "ci_high": NAN}
    if len(per) < MIN_ANIMALS:
        return out
    arr = np.array([per[a] for a in sorted(per)], dtype=float)
    rng = np.random.default_rng(int(seed))
    idx = rng.integers(0, len(arr), size=(int(reps), len(arr)))
    tot = arr[idx].sum(axis=1)                    # reps x (sum, count)
    out["ci_low"], out["ci_high"] = _percentile_ci(tot[:, 0] / tot[:, 1])
    return out


def mean_density_per_1000(detected, human, area_mm2):
    """The mean of the two counts per area, in 1000 nuclei/mm2: the x of the
    density slope (Bland-Altman: the mean, so neither count is on both axes)."""
    if not area_mm2 or area_mm2 <= 0:
        return NAN
    return (detected + human) / 2.0 / area_mm2 / 1000.0


def density_slope(ratios, densities):
    """OLS slope of log ratio on density, with SE and 95% CI (t, n-2 df).

    The slope is per unit of `densities`; the stages pass
    mean_density_per_1000, so it is per 1000 nuclei/mm2.
    """
    y = np.asarray(ratios, dtype=float)
    x = np.asarray(densities, dtype=float)
    n = int(y.size)
    bad = {"slope": NAN, "se": NAN, "ci_low": NAN, "ci_high": NAN, "n": n}
    if n < 3:
        return bad
    sxx = float(((x - x.mean()) ** 2).sum())
    if sxx == 0:
        return bad
    slope = float(((x - x.mean()) * (y - y.mean())).sum() / sxx)
    resid = y - (y.mean() + slope * (x - x.mean()))
    se = math.sqrt(float((resid ** 2).sum()) / (n - 2) / sxx)
    from scipy import stats
    t = float(stats.t.ppf(0.975, n - 2))
    return {"slope": slope, "se": se, "ci_low": slope - t * se,
            "ci_high": slope + t * se, "n": n}


def verdict(summary, criteria):
    """Pass/fail per criterion for one marker.

    `summary` has recall, precision and bias (mean log ratio); `criteria` has
    recall_min, precision_min and abs_log_bias_max. A NaN fails.
    """
    def ge(v, lo):
        return bool(v == v and v >= lo)

    b = summary.get("bias", NAN)
    return {"recall": ge(summary.get("recall", NAN), criteria["recall_min"]),
            "precision": ge(summary.get("precision", NAN), criteria["precision_min"]),
            "bias": bool(b == b and abs(b) <= criteria["abs_log_bias_max"])}
