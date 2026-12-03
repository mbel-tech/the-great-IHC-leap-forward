"""Stage 4s - the tissue outlines carried to the slide: GeoJSON, Fiji ROIs and,
when switched on, versioned training examples.

READS the newest complete ROI curator export (the same lookup 04q uses: the
output folder, the exports folder, the backup folder on this computer) and the
`tissue_outlines.csv` that came with it. A section in the export whose outline
nobody touched is exported from its automatic outline (`outlines/auto`, 04r)
with status `auto`.

THE GEOMETRY is 05a's, not a copy: `section_frame` rebuilds the canonical grid
-> CZI pixel map exactly as the ROIs are placed, so an outline and the ROIs
drawn on the same section land on the slide together. A vertex goes
curator position -> `curator_to_grid` (half a pixel) -> the 2x3 map -> CZI
absolute pixels, the same numbers 05a's boxes are in.

WRITES, per section:
  outlines/geojson/<uid>.geojson   one Polygon per ring, slide micrometres
                                   (CZI absolute pixel x pixel_size_um; y down)
  outlines/imagej/<uid>.zip        one polygon ROI per ring, in the CZI scene's
                                   own full-resolution pixels (open the scene
                                   in Fiji, then the zip in the ROI Manager)
and one index, outlines/outlines.csv.

TRAINING EXAMPLES (only when `training.save_examples` is on, off by default):
every outline a person accepted (`checked`) or edited (`corrected`) becomes
`training/examples/<study token>_<uid>/v<N>/` with example.json, the curation
picture(s) copied byte for byte, the 16-bit counterstain when there is one,
mask.png and outline.geojson. A new version is written only when the outline,
the plate or the ROIs changed; nothing is overwritten or deleted. No folder
path and no person's name is written into an example: only the slide file's
name.

Run:  python 04s_export_outlines.py
"""

import argparse
import csv
import datetime
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys

import numpy as np
from PIL import Image

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402,F401
import ls_curation as CU  # noqa: E402
import ls_imagej_roi as IJ  # noqa: E402
import ls_jsonio as JIO  # noqa: E402
import ls_outline as LO  # noqa: E402


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(_HERE, file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GEO = _load("_geo4s", "05a_roi_geometry.py")
Q = _load("_q4s", "04q_import_curation.py")

OUT_ROOT = CONFIG["out_root"]
REFORMAT_DIR = os.path.join(OUT_ROOT, "reformatted")
OUTLINES = os.path.join(OUT_ROOT, "outlines")
AUTO_DIR = os.path.join(OUTLINES, "auto")
SECTIONS_JSON = os.path.join(OUT_ROOT, "curation", "curator_sections.json")
TRAINING = os.path.join(OUT_ROOT, "training")
PX_UM = float(CONFIG["pixel_size_um"])
SEC_GRID = 256
SCHEMA = 1
#: The CZI's fingerprint reads this much of the file plus its size: enough to
#: tell two slides apart, quick enough for a slide on a slow drive.
DIGEST_BYTES = 64 * 2 ** 20
TRAINED = ("checked", "corrected")
MAX_LISTED = 25


# ---------------------------------------------------------------- inputs

def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def training_on(cfg=CONFIG):
    return bool((cfg.get("training") or {}).get("save_examples"))


def curator_sections():
    """{uid: [entries]} from the list 04l wrote with the page ({} if none)."""
    try:
        with open(SECTIONS_JSON, encoding="utf-8") as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return {}
    out = {}
    for e in got.get("sections", []):
        out.setdefault(e["uid"], []).append(e)
    return out


def auto_outline(uid):
    """The automatic outline on the canonical grid, as curator positions, or None."""
    try:
        with open(os.path.join(AUTO_DIR, uid + ".json"), encoding="utf-8") as fh:
            rec = json.load(fh)
    except (OSError, ValueError):
        return None
    w, h = rec.get("size") or (0, 0)
    if not (w and h and rec.get("rings")):
        return None
    rings = [[c for p in r for c in (p[0] * SEC_GRID / w, p[1] * SEC_GRID / h)]
             for r in rec["rings"]]
    return {"rings": rings, "status": "auto", "edited": False, "src": "auto",
            "method": rec.get("method", "")}


def outlines_for(files, plates):
    """{uid: outline} - the export's own, then the automatic one for any section
    of the export that has none."""
    found = {}
    path = Q.outlines_file(files)
    if path:
        found = Q.outlines(read_csv(path))
    for uid, o in found.items():
        o.setdefault("method", "curator")
    for r in plates:
        uid = r.get("scene_uid")
        if uid and uid not in found:
            a = auto_outline(uid)
            if a:
                found[uid] = a
    return found


# ---------------------------------------------------------------- geometry

def flat_pts(flat):
    a = np.asarray(flat, float).reshape(-1, 2)
    return a[:, 0], a[:, 1]


def to_czi(M, U, V):
    """Curator positions on the canonical grid -> CZI absolute pixels (05a's map)."""
    return GEO.apply_affine(M, *GEO.curator_to_grid(U, V))


def picture_to_slide_um(M, side_w, side_h):
    """2x3: a picture pixel position (pixel i spans [i, i+1]) -> slide um."""
    S = np.diag([SEC_GRID / float(side_w), SEC_GRID / float(side_h)])
    A = M[:, :2] @ S
    b = M[:, :2] @ np.array([-GEO.CURATOR_PX_OFFSET, -GEO.CURATOR_PX_OFFSET]) + M[:, 2]
    return (np.hstack([A, b.reshape(2, 1)]) * PX_UM).round(6).tolist()


def rings_um(M, rings):
    out = []
    for r in rings:
        X, Y = to_czi(M, *flat_pts(r))
        out.append([[round(float(x) * PX_UM, 2), round(float(y) * PX_UM, 2)]
                    for x, y in zip(X, Y)])
    return out


def closed(ring):
    return ring + [ring[0]] if ring and ring[0] != ring[-1] else ring


def geojson(uid, fr, rum, status, method, software):
    feats = []
    for i, r in enumerate(rum):
        feats.append({"type": "Feature",
                      "geometry": {"type": "Polygon", "coordinates": [closed(r)]},
                      "properties": {"uid": uid, "slide": fr["czi"], "scene": fr["si"],
                                     "ring": i, "status": status, "method": method,
                                     "software": software, "units": "um",
                                     "y_axis": "down"}})
    return {"type": "FeatureCollection", "features": feats}


def area_mm2(rum):
    return round(sum(LO.ring_area(r) for r in rum) / 1e6, 4)


def rois_um(regions, uid, M):
    """The section's ROIs and background discs in slide um, as 05a places them."""
    out = []
    for r in regions:
        if r.get("scene_uid") != uid:
            continue
        poly = GEO.parse_poly(r.get("sec_poly", ""))
        sr = float(r.get("sec_r") or 0)
        if poly is not None:
            U, V, shape = poly[:, 0], poly[:, 1], "polygon"
        elif sr > 0:
            t = np.linspace(0, 2 * np.pi, 128, endpoint=False)
            U = float(r["sec_x"]) + sr * np.cos(t)
            V = float(r["sec_y"]) + sr * np.sin(t)
            shape = "disc"
        else:
            continue
        X, Y = to_czi(M, U, V)
        out.append({"kind": r.get("roi_kind") or "roi", "region": r.get("region", ""),
                    "shape": shape,
                    "points_um": [[round(float(x) * PX_UM, 2), round(float(y) * PX_UM, 2)]
                                  for x, y in zip(X, Y)]})
    return out


# ---------------------------------------------------------------- per-section outputs

def write_section(uid, fr, o, software):
    """geojson + imagej zip for one section; returns its outlines.csv row."""
    rum = rings_um(fr["M"], o["rings"])
    gj = os.path.join(OUTLINES, "geojson", uid + ".geojson")
    os.makedirs(os.path.dirname(gj), exist_ok=True)
    JIO.write_json_atomic(gj, geojson(uid, fr, rum, o["status"], o.get("method", ""), software))
    rx, ry = fr["rect"][0], fr["rect"][1]
    rois = []
    for i, r in enumerate(o["rings"]):
        X, Y = to_czi(fr["M"], *flat_pts(r))
        rois.append(("%s_tissue_%d" % (uid, i), list(X - rx), list(Y - ry)))
    ij = os.path.join(OUTLINES, "imagej", uid + ".zip")
    ij_rel = "imagej/%s.zip" % uid
    try:
        IJ.write_roi_zip(ij, rois)
    except ValueError as e:
        # A scene wider than ImageJ's 16-bit ROI bounds: the GeoJSON still
        # carries the outline; this one section goes without a Fiji file.
        print("  %s: no Fiji ROI file (%s)" % (uid, e))
        ij_rel = ""
    return rum, {"scene_uid": uid, "slide": fr["czi"], "scene": fr["si"],
                 "status": o["status"], "rings": len(rum), "area_mm2": area_mm2(rum),
                 "geojson": "geojson/%s.geojson" % uid, "imagej": ij_rel}


# ---------------------------------------------------------------- training examples

def czi_digest(name, cache):
    """sha256 of the CZI's first DIGEST_BYTES plus its size ('' when absent),
    cached by (name, size, mtime) in `cache` {name: row}."""
    path = os.path.join(CONFIG["source_dir"], name)
    try:
        st = os.stat(path)
    except OSError:
        return ""
    row = cache.get(name)
    if row and row["size"] == str(st.st_size) and row["mtime"] == str(int(st.st_mtime)):
        return row["sha256"]
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        h.update(fh.read(DIGEST_BYTES))
    h.update(str(st.st_size).encode())
    cache[name] = {"name": name, "size": str(st.st_size), "mtime": str(int(st.st_mtime)),
                   "sha256": h.hexdigest()}
    return cache[name]["sha256"]


def load_digests():
    p = os.path.join(TRAINING, "czi_digests.csv")
    try:
        return {r["name"]: r for r in read_csv(p)}
    except OSError:
        return {}


def save_digests(cache):
    write_csv(os.path.join(TRAINING, "czi_digests.csv"),
              ["name", "size", "mtime", "sha256"], cache.values())


def write_csv(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=header, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    os.replace(tmp, path)


def content_hash(rum, plate, rois):
    blob = json.dumps({"rings_um": rum, "plate": plate, "rois": rois},
                      sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


VERSION_RE = re.compile(r"^v(\d+)$")


def versions(folder):
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    return sorted(int(m.group(1)) for m in map(VERSION_RE.match, names) if m)


def latest_hash(folder):
    vs = versions(folder)
    if not vs:
        return None
    try:
        with open(os.path.join(folder, "v%d" % vs[-1], "example.json"), encoding="utf-8") as fh:
            return json.load(fh).get("content_sha256")
    except (OSError, ValueError):
        return None


def pictures(uid, entries):
    """[(file name in the example, absolute source)] for the curation picture(s)."""
    seen, pics = set(), []
    for e in entries:
        p = os.path.join(REFORMAT_DIR, e["img"])
        if p in seen or not os.path.exists(p):
            continue
        seen.add(p)
        pics.append((e.get("marker", ""), p))
    if len(pics) == 1:
        return [("image.png", pics[0][1])]
    return [("image_%s.png" % (m or str(i)), p) for i, (m, p) in enumerate(pics)]


def render_um_px(pic, uid):
    log = os.path.dirname(pic) + "_render.csv"
    try:
        rows = [r for r in read_csv(log) if r.get("scene_uid") == uid]
    except OSError:
        return None
    try:
        return float(rows[-1]["um_per_px"]) if rows else None
    except (KeyError, ValueError):
        return None


def save_example(uid, fr, o, rum, plate_row, regions, entries, token, digests, stamp,
                 software):
    """Write a new version when the content changed. Returns 'new', 'same' or a reason."""
    pics = pictures(uid, entries)
    if not pics:
        return "no curation picture"
    with Image.open(pics[0][1]) as im:
        w, h = im.size
    plate = {"plate_set": plate_row.get("plate_set", ""), "plate_id": plate_row.get("plate_id", "")}
    rois = rois_um(regions, uid, fr["M"])
    digest = content_hash(rum, plate, rois)
    folder = os.path.join(TRAINING, "examples", "%s_%s" % (token, uid))
    if latest_hash(folder) == digest:
        return "same"
    n = (versions(folder) or [0])[-1] + 1
    final = os.path.join(folder, "v%d" % n)
    tmp = final + ".partial"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    for name, src in pics:
        shutil.copyfile(src, os.path.join(tmp, name))
    nuc = os.path.join(os.path.dirname(pics[0][1]) + "_nuc", uid + ".png")
    if os.path.exists(nuc):
        shutil.copyfile(nuc, os.path.join(tmp, "counterstain.png"))
    px_rings = [[(x * w / SEC_GRID, y * h / SEC_GRID) for x, y in zip(*flat_pts(r))]
                for r in o["rings"]]
    Image.fromarray(LO.rings_to_mask(px_rings, (h, w)).astype(np.uint8) * 255).save(
        os.path.join(tmp, "mask.png"))
    JIO.write_json_atomic(os.path.join(tmp, "outline.geojson"),
                          geojson(uid, fr, rum, o["status"], o.get("method", ""), software))
    rep, (rx, ry, rw, rh) = fr["rep"], fr["rect"]
    view_rot = plate_row.get("view_rotation_deg", "")
    ex = {
        "schema": SCHEMA,
        "study_token": token,
        "uid": uid,
        "animal": fr["f"].get("animal", ""),
        "slide": fr["czi"],
        "scene": fr["si"],
        "markers": sorted({e.get("marker", "") for e in entries if e.get("marker")}),
        "czi_file": fr["czi"],
        "czi_sha256": czi_digest(fr["czi"], digests),
        "czi_digest_rule": "sha256 of the first 64 MiB, then the size in bytes as text",
        "scene_rect_px": [rx, ry, rw, rh],
        "scene_rect_um": [round(v * PX_UM, 2) for v in (rx, ry, rw, rh)],
        "pixel_size_um": PX_UM,
        "picture": {"files": [n_ for n_, _ in pics], "size": [w, h],
                    "um_per_px": render_um_px(pics[0][1], uid)},
        "picture_to_slide_um": picture_to_slide_um(fr["M"], w, h),
        "outline": {"status": o["status"], "edited": bool(o.get("edited")),
                    "method": o.get("method", ""), "rings_um": rum},
        "rotation": {"angle_deg": round(float(rep.get("angle", 0)), 4),
                     "flip": int(rep.get("flip", 0)),
                     "manual_rotation_deg": float(fr.get("extra") or 0),
                     "view_rotation_deg": float(view_rot) if view_rot not in ("", None) else 0.0},
        "atlas": plate,
        "rois": rois,
        "software": software,
        "exported": stamp,
        "content_sha256": digest,
    }
    JIO.write_json_atomic(os.path.join(tmp, "example.json"), ex)
    os.replace(tmp, final)
    return "new"


def write_index():
    rows = []
    root = os.path.join(TRAINING, "examples")
    for name in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        for v in versions(os.path.join(root, name)):
            p = os.path.join(root, name, "v%d" % v, "example.json")
            try:
                with open(p, encoding="utf-8") as fh:
                    ex = json.load(fh)
            except (OSError, ValueError):
                continue
            rows.append({"example": name, "version": v, "uid": ex.get("uid", ""),
                         "status": (ex.get("outline") or {}).get("status", ""),
                         "plate": (ex.get("atlas") or {}).get("plate_id", ""),
                         "written": ex.get("exported", "")})
    write_csv(os.path.join(TRAINING, "index.csv"),
              ["example", "version", "uid", "status", "plate", "written"], rows)
    return rows


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--reformat-dir", default=REFORMAT_DIR, help=argparse.SUPPRESS)
    ap.add_argument("--plates", help="roi_plates CSV (default: the newest export)")
    ap.add_argument("--landmarks", help="roi_landmarks CSV")
    ap.add_argument("--regions", help="roi_regions CSV")
    args = ap.parse_args(argv)
    files = Q.resolve_inputs(args)
    plates = read_csv(files["plates"])
    regions = read_csv(files["regions"])
    found = outlines_for(files, plates)
    if not found:
        print("No tissue outlines to export: run 04r (Tissue outlines) and check them in "
              "the ROI curator's Outline mode, then export from the curator.")
        return 0
    plate_of = {}
    for r in plates:
        plate_of.setdefault(r.get("scene_uid"), r)

    focus, man, index = GEO.frame_tables()
    rect_cache, skipped, rows = {}, [], []
    train = training_on()
    software = LO.software_version()
    stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    # Made if the study has none yet, so two studies never share an example name.
    token = CU.study_token(OUT_ROOT, create=train) or "study"
    entries = curator_sections()
    digests = load_digests() if train else {}
    n_new = n_same = 0
    not_trained = []
    for uid in sorted(found):
        o = found[uid]
        fr, why = GEO.section_frame(uid, focus, man, index, rect_cache)
        if fr is None:
            skipped.append((uid, why))
            continue
        rum, row = write_section(uid, fr, o, software)
        rows.append(row)
        if train and o["status"] in TRAINED:
            got = save_example(uid, fr, o, rum, plate_of.get(uid, {}), regions,
                               entries.get(uid, []), token, digests, stamp, software)
            if got == "new":
                n_new += 1
            elif got == "same":
                n_same += 1
            else:
                not_trained.append((uid, got))
    write_csv(os.path.join(OUTLINES, "outlines.csv"),
              ["scene_uid", "slide", "scene", "status", "rings", "area_mm2",
               "geojson", "imagej"], rows)
    by = {}
    for r in rows:
        by[r["status"]] = by.get(r["status"], 0) + 1
    print("outlines exported: %d (%s) -> %s" % (
        len(rows), ", ".join("%d %s" % (n, s) for s, n in sorted(by.items())) or "none",
        OUTLINES))
    for uid, why in skipped[:MAX_LISTED]:
        print("  not placed: %s: %s" % (uid, why))
    if len(skipped) > MAX_LISTED:
        print("  ... and %d more not placed" % (len(skipped) - MAX_LISTED))
    if train:
        save_digests(digests)
        write_index()
        print("training examples: %d new version(s), %d unchanged -> %s"
              % (n_new, n_same, os.path.join(TRAINING, "examples")))
        for uid, why in not_trained[:MAX_LISTED]:
            print("  not saved as an example: %s: %s" % (uid, why))
    else:
        print("training examples: switched off (Set up > Training data)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
