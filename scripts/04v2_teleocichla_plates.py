"""Cut the Teleocichla atlas plates out of the article's PDF and outline their regions.

The plates of the built-in `teleocichla2025` atlas come from

    Leao-Reis R, Magalhaes KX, Pereira TNA, Muriel-Cunha J, Akama A (2025).
    Neuroanatomical diversity in Teleocichla with new volumetric and histological
    insights into the encephalon of Teleocichla monogramma Kullander 1988.
    The Anatomical Record. doi:10.1002/ar.70095 (CC BY 4.0; see atlas/README.md)

whose Figs 3, 4 and 6 show 27 transverse 80 um cresyl-violet sections, each as a
photograph on the LEFT and a labelled drawing of the same section on the RIGHT.
This script turns them into the plate set in atlas/plates_teleocichla/:

    tplate_01.png ... tplate_27.png   one section per plate, photo and drawing
    plates.csv                        plate_id, image size, the article's labels,
                                      source figure and the symmetry line
    polygons.csv                      named region outlines (fractions of the plate)
    seeds.csv                         empty: a polygon atlas has no seeds

Its output ships with the app, so a study never runs it; it is kept so the set
can be rebuilt and checked. What a person decided is read from
atlas/teleocichla2025/, not guessed again:

    plates_source.csv   per plate: source panel, symmetry line (top and bottom x
                        as fractions of the width; set by hand where the section
                        is tilted), the labels printed on it, names_checked
    region_names.csv    plate_id, area, region: which traced area carries which
                        label. Areas not listed are dropped.
    abbreviations.csv   the article's abbreviations, for reference

How:
  * The figures are the PDF's embedded images, pulled out at their own resolution
    (300 ppi, lossless), never re-rendered.
  * Each section is one connected blob of stain plus drawing; its labels are the
    small pieces nearer to it than to any other section. Panel letters "(a)" are
    whitened.
  * Areas: the white, unsaturated, closed regions on the drawing side of the
    symmetry line, eroded by one pixel so a thin outline still separates them,
    numbered top-to-bottom in the order OpenCV finds them. region_names.csv refers
    to these numbers.
  * Pieces with the same name on one plate (a region cut by a leader line or by
    its own lettering) are joined when they lie within JOIN_PX of each other;
    pieces further apart stay separate outlines with the same name.
  * An outline is `reviewed` when its plate has names_checked = 1, else `auto`
    (the ROI curator shows reviewed outlines only unless told otherwise).

Run:  python 04v2_teleocichla_plates.py PATH/TO/article.pdf [--out DIR]
Needs pymupdf, opencv and scipy.
"""

import argparse
import csv
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

SOURCE_DIR = os.path.join(REPO, "atlas", "teleocichla2025")
DEFAULT_OUT = os.path.join(REPO, "atlas", "plates_teleocichla")

#: The figures holding sections: (figure, embedded image size, rows of panels).
#: Identified by size, which is unique in the article.
FIGURES = (("3", (2092, 1295), 2), ("4", (2084, 1502), 3), ("6", (2079, 1316), 2))

#: Panel letters "(a)" the generic finder misses (parentheses too small in Fig 4,
#: the lone letter in Fig 6), as boxes measured on a 2000 px wide copy.
LETTER_BOXES = {
    "4": [(40, 405, 100, 445), (630, 400, 680, 440), (1120, 395, 1165, 440),
          (1580, 415, 1630, 460), (35, 840, 95, 885), (610, 845, 660, 890),
          (1060, 845, 1110, 890), (1555, 845, 1615, 890), (45, 1335, 95, 1380),
          (560, 1340, 610, 1385), (1000, 1345, 1045, 1390), (1555, 1340, 1600, 1385)],
    "6": [(0, 1105, 85, 1175)],
}

WHITE = 225          # grey level from which a pixel is paper inside an outline
MIN_AREA = 0.0012    # smallest area kept, as a fraction of the plate
SIMPLIFY = 0.0015    # polygon simplification, as a fraction of the plate diagonal
JOIN_PX = 7          # same-name pieces closer than this become one outline
#: Columns of the plate set's plates.csv; and of the two decision files read.
PLATE_KEYS = ["plate_id", "page", "image_file", "px_w", "px_h", "n_seeds", "regions",
              "source_figure", "midline_frac", "midline_top_frac", "midline_bottom_frac"]
SOURCE_KEYS = ["plate_id", "figure", "panel", "midline_top_frac", "midline_bottom_frac",
               "midline_by", "labels", "names_checked"]
NAME_KEYS = ["plate_id", "area", "region"]


def figure_images(pdf):
    """{figure: BGR image} for Figs 3, 4 and 6, from the PDF's embedded images."""
    import cv2
    import pymupdf
    want = {size: fig for fig, size, _ in FIGURES}
    out = {}
    doc = pymupdf.open(pdf)
    for page in doc:
        for im in page.get_images(full=True):
            x = doc.extract_image(im[0])
            fig = want.get((x["width"], x["height"]))
            if fig and fig not in out:
                out[fig] = cv2.imdecode(np.frombuffer(x["image"], np.uint8), cv2.IMREAD_COLOR)
    missing = [f for f, _, _ in FIGURES if f not in out]
    if missing:
        raise SystemExit("figure(s) %s not found in %s: is this the article's PDF?"
                         % (", ".join(missing), pdf))
    return out


def cut_panels(im, fig, rows):
    """The sections of one figure, in reading order, each with its own labels."""
    import cv2
    from scipy import ndimage as ndi
    im = im.copy()
    H, W = im.shape[:2]
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    tissue = hsv[..., 1] > 40
    k = W / 2000.0
    for (a, b, c, d) in LETTER_BOXES.get(fig, []):
        x0, y0 = max(0, int(a * k) - 12), max(0, int(b * k) - 12)
        x1, y1 = int(c * k) + 12, int(d * k) + 12
        sub = im[y0:y1, x0:x1]
        sub[(~tissue[y0:y1, x0:x1]) | (hsv[y0:y1, x0:x1, 2] < 110)] = 255
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    fg = (gray < 215) | tissue
    lab, n = ndi.label(ndi.binary_dilation(fg, iterations=2))
    objs = ndi.find_objects(lab)
    tcount = ndi.sum(tissue, lab, index=np.arange(1, n + 1))
    mains = [i + 1 for i in range(n) if tcount[i] > 15000]
    box = {m: (objs[m - 1][0].start, objs[m - 1][0].stop,
               objs[m - 1][1].start, objs[m - 1][1].stop) for m in mains}
    order = sorted(mains, key=lambda m: (int(((box[m][0] + box[m][1]) / 2) // (H / rows)), box[m][2]))

    # "(x)": a tall thin "(" and ")" on one baseline, the letter between.
    parens = []
    rl, _ = ndi.label(fg)
    for sl in ndi.find_objects(rl):
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if 34 <= h <= 110 and 5 <= w <= 0.42 * h and not tissue[sl].any():
            parens.append((sl[0].start, sl[0].stop, sl[1].start, sl[1].stop))
    drop = np.zeros((H, W), bool)
    for a in parens:
        for b in parens:
            if b[2] > a[3] and b[2] - a[3] < 90 and abs(a[0] - b[0]) < 18 and abs(a[1] - b[1]) < 18:
                drop[a[0] - 2:a[1] + 2, a[2] - 2:b[3] + 2] = True

    def gap(m, cy, cx):
        y0, y1, x0, x1 = box[m]
        dx, dy = max(x0 - cx, 0, cx - x1), max(y0 - cy, 0, cy - y1)
        return dx * dx + dy * dy

    panels = []
    for m in order:
        y0, y1, x0, x1 = box[m]
        sel = lab == m
        for j in range(1, n + 1):
            if j in mains:
                continue
            ys, xs = objs[j - 1]
            if ys.stop - ys.start >= 58 or xs.stop - xs.start > 250:
                continue                                   # panel letters, insets
            if drop[ys, xs][lab[ys, xs] == j].mean() > 0.5:
                continue
            if ys.start < y0 - 70 or ys.stop > y1 + 70 or xs.start < x0 - 110 or xs.stop > x1 + 110:
                continue
            cy, cx = (ys.start + ys.stop) / 2, (xs.start + xs.stop) / 2
            if min(mains, key=lambda mm: gap(mm, cy, cx)) != m:
                continue
            sel[ys, xs] |= lab[ys, xs] == j
        ys, xs = np.nonzero(sel)
        Y0, Y1, X0, X1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        crop = im[Y0:Y1, X0:X1].copy()
        crop[~sel[Y0:Y1, X0:X1]] = 255
        panels.append(cv2.copyMakeBorder(crop, 12, 12, 12, 12, cv2.BORDER_CONSTANT,
                                         value=(255, 255, 255)))
    return panels


def drawing_side(h, w, top, bottom):
    """Pixels right of the symmetry line (the drawing), with a small margin."""
    rows = (np.arange(h) + .5) / h
    xl = (top + (bottom - top) * rows) * w
    return (np.arange(w) + .5)[None, :] > xl[:, None] + 1.5


def trace_areas(img, top, bottom):
    """[mask] of the closed white areas of the drawing, numbered from 1 in order."""
    import cv2
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    white = ((gray >= WHITE) & (hsv[..., 1] < 40) & drawing_side(h, w, top, bottom)).astype(np.uint8)
    white = cv2.erode(white, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(white, connectivity=4)
    out = []
    for i in range(1, n):
        x, y, bw, bh, a = st[i]
        if a < MIN_AREA * h * w or x <= 1 or y <= 1 or x + bw >= w - 1 or y + bh >= h - 1:
            continue                       # specks, and the paper around the section
        out.append(cv2.dilate((lab == i).astype(np.uint8), np.ones((3, 3), np.uint8)))
    return out


def outlines(mask):
    """[[(x, y) as fractions]] for each connected piece of `mask`, largest first."""
    import cv2
    h, w = mask.shape
    cs, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    eps = SIMPLIFY * (h * h + w * w) ** .5
    out = []
    for c in sorted(cs, key=cv2.contourArea, reverse=True):
        p = cv2.approxPolyDP(c, eps, True)[:, 0, :]
        if len(p) >= 3:
            out.append([(round(float(x) / w, 5), round(float(y) / h, 5)) for x, y in p])
    return out


def join_same_name(masks):
    """One mask for pieces of one name: pieces within JOIN_PX are closed together."""
    import cv2
    union = np.zeros_like(masks[0])
    for m in masks:
        union |= m
    if len(masks) == 1:
        return union
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (JOIN_PX, JOIN_PX))
    closed = cv2.morphologyEx(union, cv2.MORPH_CLOSE, k)
    return closed | union


def _rows(path, keys):
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        missing = [k for k in keys if k not in (rd.fieldnames or [])]
        if missing:
            raise SystemExit("%s lacks column(s) %s" % (path, ", ".join(missing)))
        return list(rd)


def read_source(src_dir):
    """(plates_source rows, {plate_id: {area: region}}) from the decisions folder."""
    plates = _rows(os.path.join(src_dir, "plates_source.csv"), SOURCE_KEYS)
    names = {}
    for r in _rows(os.path.join(src_dir, "region_names.csv"), NAME_KEYS):
        names.setdefault(r["plate_id"], {})[int(r["area"])] = r["region"].strip()
    return plates, names


def plate_polygons(img, plate, named):
    """[polygon dict] for one plate: named areas, same names joined."""
    top, bottom = float(plate["midline_top_frac"]), float(plate["midline_bottom_frac"])
    areas = trace_areas(img, top, bottom)
    unknown = sorted(a for a in named if not 1 <= a <= len(areas))
    if unknown:
        raise SystemExit("%s: region_names.csv names area(s) %s but only %d were traced"
                         % (plate["plate_id"], unknown, len(areas)))
    by_name = {}
    for a in sorted(named):
        if named[a]:
            by_name.setdefault(named[a], []).append(areas[a - 1])
    status = "reviewed" if str(plate.get("names_checked", "")).strip() == "1" else "auto"
    polys = []
    for name in sorted(by_name, key=lambda nm: min(a for a in named if named[a] == nm)):
        for v in outlines(join_same_name(by_name[name])):
            polys.append({"roi_number": len(polys) + 1, "region": name, "status": status,
                          "label_conf": 1.0, "v": v})
    return polys


def build(pdf, out_dir, src_dir=SOURCE_DIR):
    import cv2
    import atlas_polygons as AP
    plates, names = read_source(src_dir)
    figs = figure_images(pdf)
    panels = {}
    for fig, _, rows in FIGURES:
        for i, p in enumerate(cut_panels(figs[fig], fig, rows)):
            panels["fig%s%s" % (fig, "abcdefghijkl"[i])] = p
    os.makedirs(out_dir, exist_ok=True)
    rows, polys = [], {}
    for p in plates:
        img = panels.get(p["panel"])
        if img is None:
            raise SystemExit("%s: panel %s was not found in the PDF" % (p["plate_id"], p["panel"]))
        pid = p["plate_id"]
        f = pid + ".png"
        path = os.path.join(out_dir, f)
        if not os.path.exists(path):         # never rewrite a shipped plate: its bytes are its fingerprint
            cv2.imwrite(path, img)
        img = cv2.imread(path, cv2.IMREAD_COLOR)
        h, w = img.shape[:2]
        polys[pid] = plate_polygons(img, p, names.get(pid, {}))
        top, bottom = float(p["midline_top_frac"]), float(p["midline_bottom_frac"])
        rows.append({"plate_id": pid, "page": "", "image_file": f, "px_w": w, "px_h": h,
                     "n_seeds": 0, "regions": p["labels"], "source_figure": p["figure"],
                     "midline_frac": "%.4f" % ((top + bottom) / 2),
                     "midline_top_frac": "%.4f" % top, "midline_bottom_frac": "%.4f" % bottom})
        print("%s  %s  %dx%d  %d outlines" % (pid, p["figure"], w, h, len(polys[pid])))
    with open(os.path.join(out_dir, "plates.csv"), "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=PLATE_KEYS, lineterminator="\n")
        wr.writeheader()
        wr.writerows(rows)
    AP.write_polygons(os.path.join(out_dir, "polygons.csv"), polys)
    with open(os.path.join(out_dir, "seeds.csv"), "w", newline="", encoding="utf-8") as fh:
        fh.write("plate_id,page,plate_seq,region,region_raw,is_unknown,colour_hex,"
                 "from_raster,x_px,y_px,x_frac,y_frac\n")
    return rows, polys


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pdf", help="the article's PDF (Leao-Reis et al. 2025, doi:10.1002/ar.70095)")
    ap.add_argument("--out", help="plate-set folder (default: <repo>/atlas/plates_teleocichla)")
    ap.add_argument("--source", help="decisions folder (default: <repo>/atlas/teleocichla2025)")
    a = ap.parse_args(argv)
    rows, polys = build(a.pdf, a.out or DEFAULT_OUT, a.source or SOURCE_DIR)
    print("%d plates, %d outlines" % (len(rows), sum(len(v) for v in polys.values())))


if __name__ == "__main__":
    main()
