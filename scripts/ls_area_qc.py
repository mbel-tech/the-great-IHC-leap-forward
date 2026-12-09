"""The ROI area check: is a hand-drawn outline the size of the same region on
the same atlas plate in the other animals?

Warn only. Nothing here changes a measured number; it says which outlines to
look at again. Pure functions, no I/O: stage 05d (the report) and 06a (the
dataset columns) call it, and the ROI curator carries a JavaScript port of the
same rule (`areaQcJudge` in roi_curator_page.html). Both are held to one case
table, tests/area_qc_cases.json.

The unit judged
---------------
One region on one section, one marker and one side: every lobe (`part`) of it
summed. A left and a right outline of one region are two units of that region.
Region names come with a measured side suffix stripped (`Dl_left` -> `Dl`,
side `left`), so a study that keeps left and right apart in 05a is judged the
same way as one that does not.

Peers
-----
The same plate and the same region in the OTHER animals - never the unit's own
animal, so an animal with three sections on a plate cannot set its own norm.
Each peer animal counts once, as the median of its own units. With
`split_sides` on, a side is compared only with the same side.

The rule (on ln area: an outline drawn too big and one drawn too small are
then equally far from the reference)
- fewer than `min_peer_animals` peer animals: no verdict (`too_few_peers`);
- up to `robust_min_animals` - 1: the ratio to the peers' median alone,
  flagged above `ratio_small_hi` or below `ratio_small_lo`;
- from `robust_min_animals`: flagged only when BOTH the modified z score
  (0.6745 |ln a - median| / MAD, Iglewicz & Hoaglin 1993; median and MAD over
  the per-animal medians, MAD floored at `mad_floor_ln`) is above `z_cut` AND
  the ratio is outside `ratio_lo` .. `ratio_hi`. The floor and the ratio
  condition stop near-identical peers (MAD close to 0, which the MAD is prone to
  at small n: Rousseeuw & Croux 1993) from flagging a trivial difference.
  Median/MAD rather than mean/SD: Leys et al. 2013.
- severity `strong` beyond `strong_hi` / `strong_lo`, else `check`.

Left/right pair: one region drawn on both sides of one section; flagged when
the larger is more than `lr_ratio` times the smaller. Shrinkage and cutting
angle largely cancel within a section, so this is the tightest check there is.

A unit on an interpolated plate (`plate_interpolated`) is judged like any
other but its verdict is marked low confidence: the plate itself is a guess.
"""

import math

DEFAULTS = {
    "min_peer_animals": 2,
    "robust_min_animals": 5,
    "ratio_small_hi": 2.5,
    "ratio_small_lo": 0.4,
    "z_cut": 3.5,
    "ratio_hi": 2.0,
    "ratio_lo": 0.5,
    "strong_hi": 3.0,
    "strong_lo": 0.33,
    "mad_floor_ln": 0.15,
    "lr_ratio": 1.5,
    "split_sides": False,
}

SIDES = ("left", "right")


def settings(config):
    """DEFAULTS overlaid with the study's `qc.roi_area` block; unknown keys ignored."""
    block = ((config or {}).get("qc") or {}).get("roi_area") or {}
    out = dict(DEFAULTS)
    for k, v in block.items():
        if k in DEFAULTS and v is not None:
            out[k] = type(DEFAULTS[k])(v)
    return out


def base_region(region):
    """("Dl", "left") for "Dl_left", ("Dl", "right"), else (region, "")."""
    for s in SIDES:
        suf = "_" + s
        if region.endswith(suf) and len(region) > len(suf):
            return region[:-len(suf)], s
    return region, ""


def _truthy(v):
    return str(v).strip().lower() in ("1", "true", "yes")


def units(rows):
    """Sum rows into units, keyed (scene_uid, marker, region, side).

    A row carries scene_uid, animal, marker, plate_id, region, side, area_um2,
    plate_interpolated. The side comes from `side` or, failing that, from a
    measured suffix on the region name.
    """
    out = {}
    for r in rows:
        region, suf = base_region(str(r.get("region") or ""))
        side = (str(r.get("side") or "").strip().lower()) or suf
        key = (str(r["scene_uid"]), str(r.get("marker") or ""), region, side)
        u = out.get(key)
        if u is None:
            u = out[key] = {"key": key, "scene_uid": key[0], "animal": str(r.get("animal") or ""),
                            "marker": key[1], "plate_id": str(r.get("plate_id") or ""),
                            "region": region, "side": side, "area_um2": 0.0,
                            "plate_interpolated": False}
        u["area_um2"] += float(r["area_um2"])
        u["plate_interpolated"] = u["plate_interpolated"] or _truthy(r.get("plate_interpolated"))
    return list(out.values())


def _median(xs):
    xs = sorted(xs)
    n = len(xs)
    if not n:
        return None
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def _plain(x):
    return f"{x:.1f}".rstrip("0").rstrip(".")


def judge(unit_list, s):
    """{unit key: verdict} for every unit with a positive area.

    verdict: n_peer_rois, n_peer_animals, reference_um2, ratio, mod_z, rule
    (too_few_peers / ratio / robust), flag ("" / check / strong), reason,
    lr_ratio, lr_flag ("" / check), low_confidence.
    """
    good = [u for u in unit_list if u["area_um2"] > 0 and u["plate_id"]]
    groups = {}
    for u in good:
        g = (u["plate_id"], u["region"]) + ((u["side"],) if s["split_sides"] else ())
        groups.setdefault(g, []).append(u)

    res = {}
    for g, members in groups.items():
        by_animal = {}
        for u in members:
            by_animal.setdefault(u["animal"], []).append(math.log(u["area_um2"]))
        for u in members:
            peer = {a: _median(v) for a, v in by_animal.items() if a != u["animal"]}
            n_rois = sum(len(v) for a, v in by_animal.items() if a != u["animal"])
            n = len(peer)
            ref_ln = _median(list(peer.values())) if n else None
            ratio = math.exp(math.log(u["area_um2"]) - ref_ln) if n else None
            z = None
            flag = ""
            if n < s["min_peer_animals"]:
                rule = "too_few_peers"
            elif n < s["robust_min_animals"]:
                rule = "ratio"
                if ratio > s["ratio_small_hi"] or ratio < s["ratio_small_lo"]:
                    flag = "check"
            else:
                rule = "robust"
                mad = _median([abs(x - ref_ln) for x in peer.values()])
                z = 0.6745 * abs(math.log(u["area_um2"]) - ref_ln) / max(mad, s["mad_floor_ln"])
                if z > s["z_cut"] and (ratio > s["ratio_hi"] or ratio < s["ratio_lo"]):
                    flag = "check"
            if flag and (ratio > s["strong_hi"] or ratio < s["strong_lo"]):
                flag = "strong"
            where = f"on {u['plate_id']}"
            if rule == "too_few_peers":
                reason = (f"only {n} other animal{'s' if n != 1 else ''} {where}; "
                          f"not judged")
            else:
                reason = f"{_plain(ratio)}x the median of {n} other animals {where}"
            res[u["key"]] = {
                "n_peer_rois": n_rois, "n_peer_animals": n,
                "reference_um2": math.exp(ref_ln) if n else None,
                "ratio": ratio, "mod_z": z, "rule": rule, "flag": flag,
                "reason": reason, "lr_ratio": None, "lr_flag": "",
                "low_confidence": bool(u["plate_interpolated"]),
            }

    pairs = {}
    for u in good:
        if u["side"] in SIDES:
            pairs.setdefault((u["scene_uid"], u["marker"], u["region"]), {})[u["side"]] = u
    for sides in pairs.values():
        if len(sides) < 2:
            continue
        a, b = sides["left"]["area_um2"], sides["right"]["area_um2"]
        lr = max(a, b) / min(a, b)
        for u in sides.values():
            v = res[u["key"]]
            v["lr_ratio"] = lr
            if lr > s["lr_ratio"]:
                v["lr_flag"] = "check"
    return res
