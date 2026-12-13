"""Merged-nuclei flag: which ROIs hold many detections that look like two or
more nuclei segmented as one. Warn only; 06a writes the result as two trailing
columns and nothing else in its table depends on it.

A detection looks merged when EITHER it is larger than `area_factor` times the
marker's median nucleus area, OR (when 06l's nucleus_features.csv is there) its
solidity is below `solidity_min` - a pinched outline. With no features file
the area test stands alone. The ROI is flagged when the fraction of its
detections that look merged is above `frac_flag`.

Pure functions, no I/O, so the arithmetic is testable on its own.
"""

import statistics


def _truthy_shaped(value):
    """`nucleus_shaped` as 06a reads it: absent or blank means nuclear."""
    if value is None or value == "":
        return True
    return str(value).strip().lower() not in ("0", "false", "no")


def _truthy_flag(value):
    return str(value).strip().lower() in ("1", "true", "yes")


def marker_median_area(rows):
    """{marker: median area_um2} over nucleus-shaped, uncensored rows."""
    by = {}
    for r in rows:
        if _truthy_flag(r.get("censored", 0)) or not _truthy_shaped(r.get("nucleus_shaped")):
            continue
        try:
            a = float(r["area_um2"])
        except (KeyError, TypeError, ValueError):
            continue
        by.setdefault(r.get("marker", ""), []).append(a)
    return {m: float(statistics.median(v)) for m, v in by.items() if v}


def roi_merge_fraction(nuclei, median_area, solidity, area_factor, solidity_min):
    """Share of `nuclei` ({nucleus_id, area_um2}) that look merged, or None
    with no nuclei or no median to compare against.

    `solidity` is {nucleus_id: solidity} or None; a nucleus with no entry is
    judged on area alone.
    """
    if not nuclei or not median_area or median_area <= 0:
        return None
    big = area_factor * median_area
    n = 0
    for r in nuclei:
        if float(r["area_um2"]) > big:
            n += 1
            continue
        s = solidity.get(r.get("nucleus_id")) if solidity else None
        if s is not None and s < solidity_min:
            n += 1
    return n / len(nuclei)


def merge_flag(frac, frac_flag):
    """"1" when the fraction is above the threshold, "0" below or at it, "" with none."""
    if frac is None:
        return ""
    return "1" if frac > frac_flag + 1e-12 else "0"


def merge_columns(nuclei, median_area, solidity, area_factor, solidity_min,
                  frac_flag, enabled):
    """The two 06a column values for one ROI; blank when off or nothing to judge."""
    blank = {"qc_merge_frac": "", "qc_merge_flag": ""}
    if not enabled:
        return blank
    frac = roi_merge_fraction(nuclei, median_area, solidity, area_factor, solidity_min)
    if frac is None:
        return blank
    return {"qc_merge_frac": f"{round(frac, 4)}", "qc_merge_flag": merge_flag(frac, frac_flag)}
