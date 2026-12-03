"""Stage 1 - per-animal contact sheets and a browsable gallery.

Turns ~2,570 section overviews into a handful of pages you can actually flip
through, ordered rostro-caudal within each animal so a signal gradient along the
brain reads as a gradient across the page.

Because Stage 1 froze the display range across the whole dataset, brightness
differences between sections here are real differences in signal, not
auto-contrast artifacts. That is what makes the sheets worth looking at.

Sections flagged by QC (out of focus, saturated, almost no tissue) are marked
rather than dropped, so a gap in the series is never silently invented.

Run:  python 01d_contactsheets.py
      python 01d_contactsheets.py --kind MARK     # marker channel only
      python 01d_contactsheets.py --cols 6 --thumb 260
"""

import sys
import argparse
import csv
import html
import json
import os
from collections import defaultdict

from PIL import Image, ImageDraw, ImageFont

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
# ls_config resolves LS_CONFIG, applies the defaults and validates once for
# the whole process. Imported, not re-implemented: this block used to be four
# lines copy-pasted into every stage.
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402
import ls_naming as NM  # noqa: E402
import ls_progress as PG  # noqa: E402
import ls_reagent_controls as RC  # noqa: E402

OUT_ROOT = CONFIG["out_root"]
OVERVIEW_DIR = os.path.join(OUT_ROOT, "overviews")
SHEET_DIR = os.path.join(OUT_ROOT, "contactsheets")
QC_CSV = os.path.join(OUT_ROOT, "qc", "focus.csv")

# QC limits, expressed relative to the dataset so they adapt to the data rather
# than to a number picked in advance.
FOCUS_LOW_QUANTILE = 0.05
MIN_TISSUE_FRACTION = 0.01
MAX_SATURATED_FRACTION = 0.02

LABEL_H = 22
PAD = 6
HEADER_H = 46

# Display-only levels adjustment, applied identically to every thumbnail.
# The exported PNGs put background near 8-bit value 10, which the yellow marker
# channel renders as a washed olive field across the whole frame. Lifting the
# black point and applying a mild gamma makes tissue legible. It is a single
# fixed transform, so it does NOT reintroduce the per-image auto-contrast that
# would destroy cross-section comparability - two sections that differ in
# brightness still differ by the same amount afterwards.
BLACK_POINT = 12
GAMMA = 0.75
DISPLAY_LUT = [
    min(255, int(round(255.0 * (max(0, v - BLACK_POINT) / (255.0 - BLACK_POINT)) ** GAMMA)))
    for v in range(256)
]


def _font(size, bold=False):
    names = [r"C:\Windows\Fonts\arialbd.ttf"] if bold else [r"C:\Windows\Fonts\arial.ttf"]
    names.append(r"C:\Windows\Fonts\arial.ttf")
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


FONT_LABEL = _font(12)
FONT_HEADER = _font(19, bold=True)
FONT_FLAG = _font(12, bold=True)


def chosen_variants():
    """(animal, slide, marker) -> variant, from Stage 2's re-scan resolution.

    Five slides were scanned twice (LS45_8b/8c, LS45_9b/9c, LS61_2b/2c,
    LS61_4b/4c, LS85_7a/7b-). Each copy used to carry its own 1..N
    section_order, so including both interleaved two series into one sheet -
    which is exactly what the alternating sl1/sl8 labels revealed. 00 now
    numbers both copies inside their slide's places, so they no longer collide
    with another slide, but both are still the same sections: only the chosen
    one belongs on the sheet.
    """
    path = os.path.join(OUT_ROOT, "manifest", "variant_choices.csv")
    if not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8") as fh:
        return {
            (r["animal"], r["slide"], r["marker_channel"]): r["chosen_variant"]
            for r in csv.DictReader(fh)
        }


def load_qc():
    if not os.path.exists(QC_CSV):
        raise SystemExit(f"{QC_CSV} not found - run 01_overviews.groovy first.")
    with open(QC_CSV, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    picks = chosen_variants()
    if picks:
        before = len(rows)
        # A reagent control's scan is never a superseded re-scan of the stained
        # one it shares a slide with: 02 carries it as its own entry, so it
        # stays on the sheet (labelled) whatever variant the slide's pick names.
        lookup = RC.expand(CONFIG, rows)
        rows = [
            r for r in rows
            if picks.get((r["animal"], r["slide"], r["marker_channel"]), r["variant"]) == r["variant"]
            or is_reagent_control(r, lookup)
        ]
        if before != len(rows):
            print(f"  dropped {before - len(rows)} sections from superseded re-scans")
    for r in rows:
        for key in ("focus_score", "tissue_fraction", "tissue_area_mm2", "saturated_fraction"):
            try:
                r[key] = float(r[key])
            except (TypeError, ValueError):
                r[key] = 0.0
        r["saturated_fraction_raw"] = saturation(r)
        r["section_order"] = int(r["section_order"] or 0)
        r["slide"] = int(r["slide"] or 0)
    return rows


def quantile(values, q):
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round(q * (len(ordered) - 1)))))
    return ordered[idx]


def saturation(row):
    """The clipped fraction to judge a section on.

    focus.csv carries two: `saturated_fraction` is measured after the tile-field
    correction, `saturated_fraction_raw` before it. Clipping happens in the
    camera, before any correction exists, so the raw column is the one that
    says whether pixels were lost - the corrected one undercounts by about 2x,
    because flattening the field pulls clipped values back under the ceiling
    and they stop looking clipped. Older focus.csv files have only the
    corrected column, and a row from one still needs a number, so that is the
    fallback rather than an error. Accepts either strings from the CSV or
    floats already parsed.
    """
    for key in ("saturated_fraction_raw", "saturated_fraction"):
        v = row.get(key)
        if v is None or v == "":
            continue
        try:
            return float(v)
        except (TypeError, ValueError):
            continue
    return 0.0


def flag(row, focus_floor):
    """Short QC tag, or empty when the section is fine."""
    tags = []
    if row["tissue_fraction"] < MIN_TISSUE_FRACTION:
        tags.append("EMPTY")
    if row["focus_score"] < focus_floor:
        tags.append("BLUR?")
    if saturation(row) > MAX_SATURATED_FRACTION:
        tags.append("SAT")
    return "/".join(tags)


def is_reagent_control(row, lookup):
    """Whether this row's (scene, marker) is a confirmed reagent control (config)."""
    return RC.is_control(lookup or {}, row["scene_uid"], row["marker_channel"])


def caption(row, lookup=None):
    """The line under a thumbnail on the sheet. A reagent control says so, in
    place of its scene index, so it fits the thumbnail's width."""
    if is_reagent_control(row, lookup):
        return f"{row['section_order']:>3}  sl{row['slide']}  negative reagent control"
    return f"{row['section_order']:>3}  sl{row['slide']}  s{row['scene_index']}"


def gallery_caption(row, lookup, tag):
    """The same in the gallery cell, HTML-escaped."""
    words = f"{row['section_order']} sl{row['slide']}"
    if is_reagent_control(row, lookup):
        words += " negative reagent control"
    return html.escape(words + (" " + tag if tag else ""))


def thumb_path(row, kind):
    return os.path.join(
        OVERVIEW_DIR, row["animal"], row["marker_channel"], f"{row['scene_uid']}_{kind}.png"
    )


def sheet_order(lookup):
    """The sort key of a row on its animal's sheet and in the gallery: stained
    sections first, then the reagent controls, each by (section_order, slide).

    00 numbers a reagent control in a series of its own, so its section_order
    repeats the donor's; sorted on section_order alone the two would
    interleave. The sheet stays one per (animal, marker), under the same file
    names: the series key (ls_reagent_controls.series_animal) only orders it.
    """
    lookup = lookup or {}
    return lambda r: (RC.series_animal(r, lookup) != r["animal"],
                      r["section_order"], r["slide"])


def build_sheet(rows, animal, marker, kind, cols, thumb_w, out_dir, missing=None,
                lookup=None):
    """Paged montage of one animal's series in one marker.

    `missing`, a list, receives the scene_uid of every section focus.csv lists
    whose overview PNG is not on disk. They used to be left off the sheet
    without a word, which is the one thing this module promises not to do: a
    gap in the series must never be silently invented."""
    missing = missing if missing is not None else []
    rows = sorted(rows, key=sheet_order(lookup))
    focus_floor = quantile([r["focus_score"] for r in rows], FOCUS_LOW_QUANTILE)

    entries = []
    for r in rows:
        path = thumb_path(r, kind)
        if os.path.exists(path):
            entries.append((r, path))
        else:
            missing.append(r["scene_uid"])
    if not entries:
        return []

    # Page height follows the tallest thumbnail so portrait sections are not
    # squeezed and landscape ones do not leave a band of white.
    with Image.open(entries[0][1]) as probe:
        aspect = probe.height / probe.width
    thumb_h = int(round(thumb_w * aspect))
    per_page = cols * max(1, int(1400 / (thumb_h + LABEL_H + PAD)))

    written = []
    for page_no, start in enumerate(range(0, len(entries), per_page), start=1):
        chunk = entries[start:start + per_page]
        n_rows = -(-len(chunk) // cols)
        width = cols * (thumb_w + PAD) + PAD
        height = HEADER_H + n_rows * (thumb_h + LABEL_H + PAD) + PAD

        canvas = Image.new("RGB", (width, height), "white")
        draw = ImageDraw.Draw(canvas)
        draw.text(
            (PAD + 2, 10),
            f"{animal}   {marker}   {kind}   sections {chunk[0][0]['section_order']}"
            f"-{chunk[-1][0]['section_order']} of {entries[-1][0]['section_order']}"
            f"   (page {page_no})   rostro-caudal order, fixed display range",
            fill="black", font=FONT_HEADER,
        )

        for i, (row, path) in enumerate(chunk):
            cx = PAD + (i % cols) * (thumb_w + PAD)
            cy = HEADER_H + (i // cols) * (thumb_h + LABEL_H + PAD)
            try:
                with Image.open(path) as im:
                    im = im.convert("RGB").resize((thumb_w, thumb_h), Image.LANCZOS)
                    im = im.point(DISPLAY_LUT * 3)
                    canvas.paste(im, (cx, cy))
            except OSError:
                draw.rectangle([cx, cy, cx + thumb_w, cy + thumb_h], outline="#c00000")

            tag = flag(row, focus_floor)
            control = is_reagent_control(row, lookup)
            draw.text((cx + 2, cy + thumb_h + 3), caption(row, lookup),
                      fill="#a05a00" if control else "#303030", font=FONT_LABEL)
            if tag:
                # A reagent control's caption is full, so its tag goes on the picture.
                draw.text(
                    (cx + thumb_w - 4 - 7 * len(tag), cy + 3 if control else cy + thumb_h + 3),
                    tag, fill="#c00000", font=FONT_FLAG,
                )
                draw.rectangle(
                    [cx, cy, cx + thumb_w - 1, cy + thumb_h - 1], outline="#c00000", width=2
                )

        out = os.path.join(out_dir, f"{animal}_{marker}_{kind}_p{page_no:02d}.png")
        canvas.save(out)
        written.append(out)
    return written


def build_gallery(by_key, sheets, kind, lookup=None):
    """Single HTML index linking every sheet and every full-size overview."""
    parts = [
        "<meta charset='utf-8'><title>LS section gallery</title>",
        "<style>",
        "body{font:14px system-ui,sans-serif;margin:24px;background:#fafafa;color:#222}",
        "h1{font-size:20px}h2{font-size:16px;margin-top:28px;border-bottom:1px solid #ddd;padding-bottom:4px}",
        ".grid{display:flex;flex-wrap:wrap;gap:6px}",
        ".cell{width:150px;text-align:center;font-size:11px;color:#555}",
        ".cell img{width:150px;border:1px solid #ccc;background:#fff;display:block}",
        ".cell.flag img{border:2px solid #c00}",
        ".sheets a{display:inline-block;margin-right:10px}",
        "</style>",
        "<h1>LS whole-brain section gallery</h1>",
        f"<p>Display range frozen across the dataset, so brightness differences are real. "
        f"Showing <b>{kind}</b>. Red border = QC flag.</p>",
    ]

    for (animal, marker) in sorted(by_key, key=lambda k: (NM.natural_key(k[0]), k[1])):
        rows = sorted(by_key[(animal, marker)], key=sheet_order(lookup))
        focus_floor = quantile([r["focus_score"] for r in rows], FOCUS_LOW_QUANTILE)
        parts.append(f"<h2>{html.escape(animal)} &mdash; {html.escape(marker)} "
                     f"({len(rows)} sections)</h2>")

        mine = [s for s in sheets if os.path.basename(s).startswith(f"{animal}_{marker}_{kind}")]
        if mine:
            parts.append("<p class='sheets'>contact sheets: " + " ".join(
                f"<a href='{html.escape(os.path.basename(s))}'>page {i + 1}</a>"
                for i, s in enumerate(sorted(mine))
            ) + "</p>")

        parts.append("<div class='grid'>")
        for r in rows:
            rel = os.path.relpath(thumb_path(r, kind), SHEET_DIR).replace("\\", "/")
            tag = flag(r, focus_floor)
            parts.append(
                f"<div class='cell{' flag' if tag else ''}'>"
                f"<a href='{html.escape(rel)}'><img loading='lazy' src='{html.escape(rel)}'></a>"
                f"{gallery_caption(r, lookup, tag)}</div>"
            )
        parts.append("</div>")

    out = os.path.join(SHEET_DIR, "gallery.html")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(parts))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default="RGB", choices=["RGB", "MARK", "DAPI"])
    ap.add_argument("--cols", type=int, default=8)
    ap.add_argument("--thumb", type=int, default=200)
    args = ap.parse_args()

    os.makedirs(SHEET_DIR, exist_ok=True)
    rows = load_qc()
    print(f"{len(rows)} sections in focus.csv")

    lookup = RC.expand(CONFIG, rows)
    by_key = defaultdict(list)
    for r in rows:
        by_key[(r["animal"], r["marker_channel"])].append(r)

    sheets = []
    missing = []
    for n_done, ((animal, marker), group) in enumerate(
            sorted(by_key.items(), key=lambda kv: (NM.natural_key(kv[0][0]), kv[0][1]))):
        PG.report(n_done, len(by_key), "animals and markers")
        written = build_sheet(group, animal, marker, args.kind, args.cols, args.thumb,
                              SHEET_DIR, missing, lookup)
        sheets.extend(written)
        print(f"  {animal:<7} {marker:<6} {len(group):>4} sections -> {len(written)} page(s)")

    gallery = build_gallery(by_key, sheets, args.kind, lookup)

    flagged = 0
    for (animal, marker), group in by_key.items():
        floor = quantile([r["focus_score"] for r in group], FOCUS_LOW_QUANTILE)
        flagged += sum(1 for r in group if flag(r, floor))

    print()
    print("=" * 72)
    print(f"contact sheet pages : {len(sheets)}")
    print(f"QC-flagged sections : {flagged} of {len(rows)}")
    print(f"gallery             : {gallery}")
    print("=" * 72)
    if missing:
        print(f"{len(missing)} of {len(rows)} section(s) left off the sheets: no "
              f"{args.kind} overview on disk (first: {', '.join(missing[:5])}) "
              f"- re-run 01_overviews")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
