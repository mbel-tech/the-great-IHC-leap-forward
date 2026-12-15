"""How much the ROI curator's Review pane brightens each section's marker.

WHY THIS EXISTS. The Review pane shows the 01 overview (`<uid>_RGB.png` /
`_MARK.png`), and 01 draws every section through ONE frozen, study-wide display
range (qc/display_ranges.json). That is right for 01's own purposes - 04j reads
255 in `_MARK.png` as "clipped" - but the range's top is the 99.5th percentile
of a sample of sections, and when a few sampled sections are saturated it lands
on the 16-bit ceiling. Ordinary staining then sits at 8-20 out of 255 and the
pane shows a black section beside a thumbnail (04o, stretched per section) that
is plainly stained. Same data, two pictures that disagree; the dark one reads
as "nothing there".

So the pane brightens the marker per section, display only, like the strip
does. The factor is worked out here, once, from the overview's own `_MARK.png`
(no CZI is read) and cached next to the other QC tables, keyed by the file's
size and modification time so a re-run 01 is picked up. Nothing downstream
reads it: measurement, censoring and every export keep using the raw data and
the frozen range exactly as before.
"""
import csv
import os

import numpy as np

#: Where in-tissue marker pixels should top out on screen, of 255. Below 255 so
#: the brightest real staining is still told apart from clipping.
TARGET = 230.0
#: The in-tissue percentile that is mapped to TARGET. 99.5 as in 01's own
#: display range, but taken per section instead of across the study.
PCT = 99.5
#: Never darken (the frozen range already fits a bright section) and never
#: brighten beyond this: past it the picture is mostly 8-bit quantisation noise.
GAIN_MAX = 32.0

CACHE_COLS = ["scene_uid", "marker", "size", "mtime_ns", "gain"]


def mark_gain(mark, tissue=None):
    """The factor for one `_MARK.png` array (uint8, HxW or HxWxC).

    `tissue` is an optional mask of the same height and width (non-zero =
    tissue). Without one, every non-black pixel counts: 01 subtracts the
    range's bottom, so the slide background is 0 in `_MARK.png`. Returns 1.0
    when there is nothing to go on.
    """
    m = np.asarray(mark)
    if m.ndim == 3:
        m = m[..., 0]
    if tissue is not None:
        t = np.asarray(tissue)
        if t.ndim == 3:
            t = t[..., 0]
        inside = m[t > 0] if t.shape == m.shape else m[m > 0]
    else:
        inside = m[m > 0]
    if inside.size < 100:
        return 1.0
    top = float(np.percentile(inside, PCT))
    if top <= 0:
        return 1.0
    return round(float(min(GAIN_MAX, max(1.0, TARGET / top))), 1)


def _read(path):
    from PIL import Image
    with Image.open(path) as im:
        return np.asarray(im)


def mark_path(out_root, animal, marker, uid):
    """The overview `_MARK.png` - the same naming rule as the page's revSrc()."""
    return os.path.join(out_root, "overviews", animal, marker, f"{uid}_MARK.png")


def tissue_path(out_root, uid):
    return os.path.join(out_root, "tissue", f"{uid}_tissue.png")


def gains(rows, out_root, cache_path, keep_cache=True):
    """{scene_uid: gain} for provenance rows (scene_uid, animal, marker).

    A section with no overview gets no entry; the page then shows it as it
    always did.
    """
    cache = {}
    if os.path.exists(cache_path):
        try:
            with open(cache_path, newline="", encoding="utf-8") as fh:
                cache = {(r["scene_uid"], r["marker"]): r for r in csv.DictReader(fh)}
        except (OSError, KeyError, csv.Error):
            cache = {}
    out, fresh, n_new = {}, {}, 0
    for r in rows:
        uid, marker = r.get("scene_uid", ""), r.get("marker", "")
        p = mark_path(out_root, r.get("animal", ""), marker, uid)
        try:
            st = os.stat(p)
        except OSError:
            continue
        key = (uid, marker)
        c = cache.get(key)
        if c and c.get("size") == str(st.st_size) and c.get("mtime_ns") == str(st.st_mtime_ns):
            try:
                out[uid] = float(c["gain"])
                fresh[key] = c
                continue
            except (TypeError, ValueError):
                pass
        try:
            tp = tissue_path(out_root, uid)
            tissue = _read(tp) if os.path.exists(tp) else None
            g = mark_gain(_read(p), tissue)
        except Exception:                                     # noqa: BLE001
            continue
        n_new += 1
        out[uid] = g
        fresh[key] = {"scene_uid": uid, "marker": marker, "size": str(st.st_size),
                      "mtime_ns": str(st.st_mtime_ns), "gain": repr(g)}
    if keep_cache and n_new:
        merged = dict(cache)
        merged.update(fresh)
        try:
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            tmp = cache_path + ".tmp"
            with open(tmp, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=CACHE_COLS)
                w.writeheader()
                for k in sorted(merged):
                    w.writerow({c: merged[k].get(c, "") for c in CACHE_COLS})
            os.replace(tmp, cache_path)
        except OSError as exc:
            print(f"  review brightness: could not keep {cache_path}: {exc}")
    if rows:
        print(f"  review brightness: {len(out)} of {len(rows)} sections"
              + (f" ({n_new} worked out now)" if n_new else ""))
    return out
