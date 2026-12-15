"""Editing a study's copy of an atlas, and bringing it up to date.

The engine behind two things a person sees:

  - the Atlas curator (`04y_atlas_curator.py` builds the page, the app hosts
    it): rename outlines, draw new ones, reshape or delete them - or, on a dot
    atlas such as the salmon one, rename, place, move or delete dots. The page
    sends its edited plates back as one payload; `apply_edits` backs the set
    up, writes it, and logs every change to `changes.csv`
    (atlas_polygons.CHANGES), which is how drawn ROIs follow a rename and get
    marked when their outline changed.
  - Export corrections (`export_corrections`): one zip of the edited CSVs and
    the change list, to send so the atlas shipped with the app gets the fixes.
  - Update atlas (`set_status`, `diff_sets`, `update_set`): a study keeps its
    own copy of a built-in set, copied once (ls_atlas.seed_from_bundle) and
    never refreshed behind its back. This compares that copy with the set the
    app ships (`atlas_version.json` beside the shipped CSVs records the digests
    of every shipped version) and, when asked, refreshes the CSVs after a
    backup. Plate images are never written: curation fingerprints are digests
    of their bytes.

Plain standard library; imported by path like the other shared modules.
"""

import csv
import datetime
import hashlib
import io
import json
import os
import shutil
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
import importlib.util as _ilu  # noqa: E402

_spec = _ilu.spec_from_file_location("_atlas_polygons_edit", os.path.join(HERE, "atlas_polygons.py"))
AP = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(AP)

BACKUPS = "_backups"
CHECKS = "plate_checks.csv"
CHECK_KEYS = ["plate_id", "checked", "ok_names"]
VERSION_FILE = "atlas_version.json"
# The CSVs that make a set; images never change here.
SET_CSVS = ("plates.csv", "polygons.csv", "seeds.csv")
REPO_ATLAS = os.path.join(os.path.dirname(HERE), "atlas")


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def _read_rows(path):
    if not os.path.exists(path):
        return [], []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rd = csv.DictReader(fh)
        return list(rd.fieldnames or []), [dict(r) for r in rd]


def _write_rows(path, keys, rows):
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def kind_of(plate_dir):
    """'polygons' when the set has outlines, else 'seeds' (a dot atlas)."""
    return "polygons" if os.path.exists(os.path.join(plate_dir, "polygons.csv")) else "seeds"


def backup(plate_dir, label=""):
    """Copy the set's CSVs (never its images) to <atlas>/_backups/<set>_<stamp>[_label]/."""
    plate_dir = os.path.normpath(plate_dir)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    dest = os.path.join(os.path.dirname(plate_dir), BACKUPS,
                        "%s_%s%s" % (os.path.basename(plate_dir), stamp, ("_" + label) if label else ""))
    n = 1
    base = dest
    while os.path.exists(dest):
        n += 1
        dest = "%s-%d" % (base, n)
    os.makedirs(dest)
    for name in SET_CSVS + (AP.CHANGES, CHECKS):
        src = os.path.join(plate_dir, name)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(dest, name))
    return dest


# ---- what the page is given --------------------------------------------------

def _legends(set_name, plates):
    """{plate_id: {abbreviation: definition}} from the book's legend where one
    ships (Wullimann by section level, Teleocichla's abbreviations for every
    plate); {} otherwise, and the page then suggests the set's own names."""
    out = {}
    if set_name == "plates_wullimann":
        _k, rows = _read_rows(os.path.join(REPO_ATLAS, "wullimann1996", "legends.csv"))
        alias = AP.region_aliases(set_name)
        by_level = {}
        for r in rows:
            ab = alias.get(r.get("abbreviation", ""), r.get("abbreviation", ""))
            by_level.setdefault(str(r.get("cross_section", "")), {})[ab] = (r.get("definition") or "").strip()
        for p in plates:
            out[p["plate_id"]] = by_level.get(str(p.get("section_level", "")), {})
    elif set_name == "plates_teleocichla":
        _k, rows = _read_rows(os.path.join(REPO_ATLAS, "teleocichla2025", "abbreviations.csv"))
        allab = {r["abbreviation"]: r.get("definition", "") for r in rows if r.get("abbreviation")}
        for p in plates:
            out[p["plate_id"]] = allab
    return out


def _checks(plate_dir):
    _k, rows = _read_rows(os.path.join(plate_dir, CHECKS))
    return {r["plate_id"]: {"checked": r.get("checked") == "1",
                            "ok": [x for x in (r.get("ok_names") or "").split("|") if x]} for r in rows}


def _seed_rows_by_plate(plate_dir):
    keys, rows = _read_rows(os.path.join(plate_dir, "seeds.csv"))
    by = {}
    for r in rows:
        by.setdefault(r["plate_id"], []).append(r)
    return keys, by


def page_data(plate_dir):
    """Everything the Atlas curator page shows for one set, as JSON-ready data."""
    set_name = os.path.basename(os.path.normpath(plate_dir))
    _k, plates = _read_rows(os.path.join(plate_dir, "plates.csv"))
    kind = kind_of(plate_dir)
    polys = AP.read_polygons(os.path.join(plate_dir, "polygons.csv")) if kind == "polygons" else {}
    if kind == "polygons" and any(q["poly_id"] is None for qs in polys.values() for q in qs):
        AP.ensure_poly_ids(polys)        # ids for this page; written on the first save
    _sk, seeds = _seed_rows_by_plate(plate_dir) if kind == "seeds" else ([], {})
    legends = _legends(set_name, plates)
    checks = _checks(plate_dir)
    out = []
    for p in plates:
        pid = p["plate_id"]
        mid = AP.midline(p)
        row = {"id": pid, "img": p["image_file"], "w": int(float(p["px_w"])), "h": int(float(p["px_h"])),
               "mid": list(mid) if isinstance(mid, tuple) else mid,
               "level": p.get("section_level") or p.get("level") or "",
               "legend": legends.get(pid, {}),
               "checked": checks.get(pid, {}).get("checked", False),
               "ok": checks.get(pid, {}).get("ok", [])}
        if kind == "polygons":
            row["outlines"] = [{"id": q["poly_id"], "name": q["region"], "status": q["status"],
                                "v": [[round(x, 5), round(y, 5)] for x, y in q["v"]]}
                               for q in polys.get(pid, [])]
        else:
            row["dots"] = [{"id": i, "name": r.get("region", ""),
                            "x": float(r.get("x_frac") or 0), "y": float(r.get("y_frac") or 0)}
                           for i, r in enumerate(seeds.get(pid, []))]
        out.append(row)
    return {"set": set_name, "kind": kind, "plates": out, "aliases": AP.region_aliases(set_name)}


# ---- saving the page's edits ---------------------------------------------------

def _area(v):
    a = 0.0
    for i in range(len(v)):
        x1, y1 = v[i]
        x2, y2 = v[(i + 1) % len(v)]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2


def _same_v(a, b):
    return len(a) == len(b) and all(abs(p[0] - q[0]) < 1e-5 and abs(p[1] - q[1]) < 1e-5 for p, q in zip(a, b))


def _top_ids(plate_dir, polys):
    """{plate_id: highest id ever used}, from the file AND the change list, so a
    deleted outline's id is never handed to a new one."""
    top = {}
    for pid, qs in polys.items():
        top[pid] = max([q.get("poly_id") or 0 for q in qs] or [0])
    for r in AP.read_changes(plate_dir):
        try:
            top[r["plate_id"]] = max(top.get(r["plate_id"], 0), int(r.get("poly_id") or 0))
        except ValueError:
            pass
    return top


def _apply_outlines(plate_dir, plates_in, stamp):
    path = os.path.join(plate_dir, "polygons.csv")
    cur = AP.read_polygons(path)
    AP.ensure_poly_ids(cur)
    top = _top_ids(plate_dir, cur)
    log = []
    for pid, edit in plates_in.items():
        old = {q["poly_id"]: q for q in cur.get(pid, [])}
        new = []
        seen = set()
        for o in edit.get("outlines") or []:
            v = [[float(x), float(y)] for x, y in o.get("v") or []]
            if len(v) < 3:
                raise ValueError("plate %s: an outline needs at least 3 corners" % pid)
            if any(not (-0.01 <= x <= 1.01 and -0.01 <= y <= 1.01) for x, y in v):
                raise ValueError("plate %s: a corner is off the plate" % pid)
            name = (o.get("name") or "").strip()
            oid = o.get("id")
            q = old.get(oid) if oid is not None else None
            if q is None:
                top[pid] = top.get(pid, 0) + 1
                q = {"poly_id": top[pid], "label_conf": 0.0}
                log.append({"plate_id": pid, "poly_id": q["poly_id"], "kind": "add", "new_name": name})
            else:
                if q["region"] != name:
                    log.append({"plate_id": pid, "poly_id": q["poly_id"], "kind": "rename",
                                "old_name": q["region"], "new_name": name})
                if not _same_v(q["v"], v):
                    a0, a1 = _area(q["v"]), _area(v)
                    log.append({"plate_id": pid, "poly_id": q["poly_id"], "kind": "reshape",
                                "old_name": q["region"], "new_name": name,
                                "detail": "%.3f" % (((a1 - a0) / a0) if a0 else 1.0)})
            seen.add(q["poly_id"])
            # A person named it here: reviewed. An outline left as it was keeps its status
            # (an `auto` one stays out of the ROI curator, as before).
            same = q.get("region") == name and name
            status = (q.get("status") or "reviewed") if same else ("reviewed" if name else "unassigned")
            new.append({"poly_id": q["poly_id"], "region": name, "v": v, "roi_number": 0,
                        "status": status,
                        "label_conf": q.get("label_conf", 0.0)})
        for oid, q in old.items():
            if oid not in seen:
                log.append({"plate_id": pid, "poly_id": oid, "kind": "delete", "old_name": q["region"]})
        AP.renumber(new)
        cur[pid] = new
    if log:
        AP.write_polygons(path, cur)
    return log


def _apply_dots(plate_dir, plates_in, stamp):
    path = os.path.join(plate_dir, "seeds.csv")
    keys, by = _seed_rows_by_plate(plate_dir)
    _pk, plates = _read_rows(os.path.join(plate_dir, "plates.csv"))
    size = {p["plate_id"]: (float(p["px_w"]), float(p["px_h"])) for p in plates}
    colour = {}
    for rows in by.values():
        for r in rows:
            if r.get("colour_hex"):
                colour.setdefault(r.get("region", ""), r["colour_hex"])
    log = []
    for pid, edit in plates_in.items():
        old = by.get(pid, [])
        w, h = size.get(pid, (1.0, 1.0))
        new, seen, renamed = [], set(), set()
        for d in edit.get("dots") or []:
            x, y = float(d["x"]), float(d["y"])
            if not (0 <= x <= 1 and 0 <= y <= 1):
                raise ValueError("plate %s: a dot is off the plate" % pid)
            name = (d.get("name") or "").strip()
            if not name:
                raise ValueError("plate %s: every dot needs a region name" % pid)
            i = d.get("id")
            if i is not None and 0 <= int(i) < len(old):
                r = dict(old[int(i)])
                seen.add(int(i))
                if r.get("region") != name and (r.get("region"), name) not in renamed:
                    renamed.add((r.get("region"), name))
                    log.append({"plate_id": pid, "kind": "rename", "old_name": r.get("region", ""),
                                "new_name": name})
                if abs(float(r.get("x_frac") or 0) - x) > 1e-6 or abs(float(r.get("y_frac") or 0) - y) > 1e-6:
                    log.append({"plate_id": pid, "kind": "dot-move", "old_name": r.get("region", ""),
                                "new_name": name})
            else:
                base = old[0] if old else {}
                r = {k: "" for k in keys}
                r.update({"plate_id": pid, "page": base.get("page", ""), "plate_seq": base.get("plate_seq", ""),
                          "region_raw": name, "is_unknown": "0", "from_raster": "0",
                          "colour_hex": colour.get(name, "#888888")})
                log.append({"plate_id": pid, "kind": "dot-add", "new_name": name})
            r["region"] = name
            r["x_frac"], r["y_frac"] = "%.6f" % x, "%.6f" % y
            if "x_px" in keys:
                r["x_px"], r["y_px"] = "%.1f" % (x * w), "%.1f" % (y * h)
            new.append(r)
        for i, r in enumerate(old):
            if i not in seen:
                log.append({"plate_id": pid, "kind": "dot-delete", "old_name": r.get("region", "")})
        by[pid] = new
    if log:
        order = [p["plate_id"] for p in plates]
        rows = [r for pid in order for r in by.get(pid, [])]
        rows += [r for pid, rs in by.items() if pid not in order for r in rs]
        _write_rows(path, keys, rows)
    return log


def _refresh_regions_column(plate_dir, touched):
    """Add any new region name to plates.csv `regions` (the book's legend list
    some stages read). Names are only added: the column also lists legend
    entries that were never outlined."""
    path = os.path.join(plate_dir, "plates.csv")
    keys, rows = _read_rows(path)
    if "regions" not in keys:
        return
    names = AP._names_now(plate_dir)
    changed = False
    for r in rows:
        if r["plate_id"] not in touched:
            continue
        have = [a for a in (r.get("regions") or "").split("|") if a]
        add = sorted(n for n in names.get(r["plate_id"], set()) if n not in have)
        if add:
            r["regions"] = "|".join(have + add)
            changed = True
    if changed:
        _write_rows(path, keys, rows)


def _write_checks(plate_dir, checks):
    cur = _checks(plate_dir)
    for pid, c in (checks or {}).items():
        cur[pid] = {"checked": bool(c.get("checked")), "ok": [str(x) for x in c.get("ok") or []]}
    rows = [{"plate_id": pid, "checked": "1" if c["checked"] else "0", "ok_names": "|".join(c["ok"])}
            for pid, c in sorted(cur.items())]
    _write_rows(os.path.join(plate_dir, CHECKS), CHECK_KEYS, rows)


def apply_edits(plate_dir, payload):
    """Write the page's edits into the set; returns a summary dict.

    `payload` = {"plates": {plate_id: {"outlines": [{id, name, v}]} or
    {"dots": [{id, name, x, y}]}}, "checks": {plate_id: {checked, ok}}}. Only
    plates in "plates" are touched; each is replaced by what the page holds,
    and the differences are logged (rename, add, delete, reshape, dot-*).
    The set's CSVs are backed up first. Images are never touched.
    """
    payload = json.loads(payload) if isinstance(payload, str) else payload
    plates_in = payload.get("plates") or {}
    checks = payload.get("checks") or {}
    if not plates_in and not checks:
        return {"changes": 0, "renamed": [], "marked": 0, "backup": ""}
    known = {r["plate_id"] for r in _read_rows(os.path.join(plate_dir, "plates.csv"))[1]}
    unknown = sorted(set(plates_in) - known)
    if unknown:
        raise ValueError("no such plate in this set: %s" % ", ".join(unknown))
    stamp = _now()
    where = backup(plate_dir, "before_edit")
    if kind_of(plate_dir) == "polygons":
        log = _apply_outlines(plate_dir, plates_in, stamp)
    else:
        log = _apply_dots(plate_dir, plates_in, stamp)
    for r in log:
        r["time"] = stamp
    AP.log_changes(plate_dir, log)
    _refresh_regions_column(plate_dir, set(plates_in))
    _write_checks(plate_dir, checks)
    renamed = sorted({(r["plate_id"], r["old_name"], r["new_name"]) for r in log if r["kind"] == "rename"})
    marked = sum(1 for r in log if r["kind"] in ("delete", "dot-move", "dot-delete")
                 or (r["kind"] == "reshape" and abs(float(r["detail"])) >= AP.RESHAPE_MARK))
    return {"changes": len(log), "renamed": [list(x) for x in renamed], "marked": marked, "backup": where}


# ---- export corrections ----------------------------------------------------------

def export_corrections(plate_dir, zip_path, app_version=""):
    """One zip with the set's CSVs, its change list and plate checks, and a
    README - what the maintainer needs to bring the fixes into the shipped set.
    No images, no study data. Returns the number of files written into it."""
    set_name = os.path.basename(os.path.normpath(plate_dir))
    n = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for name in SET_CSVS + (AP.CHANGES, CHECKS):
            src = os.path.join(plate_dir, name)
            if os.path.exists(src):
                z.write(src, "%s/%s" % (set_name, name))
                n += 1
        z.writestr("README.txt",
                   "Atlas corrections for the plate set %s (app %s), exported %s.\n\n"
                   "Apply with:  python scripts/ls_atlas_edit.py apply-corrections THIS.zip\n"
                   "It checks the files and copies the CSVs into atlas/%s/ (images are not "
                   "included and never change).\n" % (set_name, app_version or "?", _now(), set_name))
    return n


def apply_corrections(zip_path, repo_atlas=REPO_ATLAS):
    """Maintainer side of `export_corrections`: check the zip's CSVs and copy
    them into the shipped set. Returns the set name. Raises ValueError on a
    zip that does not fit the shipped set."""
    with zipfile.ZipFile(zip_path) as z:
        # Only `<set>/<one of SET_CSVS>`: the change list and checks stay with the
        # study (a shipped set holding a change list would make every new study
        # start "edited"), and a path can never leave the shipped atlas folder.
        names = [n for n in z.namelist() if n.count("/") == 1 and n.split("/")[1] in SET_CSVS]
        sets = {n.split("/")[0] for n in names}
        if len(sets) != 1 or not all(x and x not in (".", "..") and "\\" not in x for x in sets):
            raise ValueError("the zip should hold one plate set, it holds %r" % sorted(sets))
        set_name = sets.pop()
        dest = os.path.join(repo_atlas, set_name)
        if not os.path.isdir(dest):
            raise ValueError("no shipped set called %s" % set_name)
        data = {n.split("/", 1)[1]: z.read(n).decode("utf-8") for n in names}
    ship_ids = {r["plate_id"] for r in _read_rows(os.path.join(dest, "plates.csv"))[1]}
    got = {r["plate_id"] for r in csv.DictReader(io.StringIO(data.get("plates.csv", "")))}
    if got and got != ship_ids:
        raise ValueError("the zip's plates differ from the shipped set's")
    for name, text in data.items():
        with open(os.path.join(dest, name), "w", newline="", encoding="utf-8") as fh:
            fh.write(text)
    return set_name


# ---- Update atlas ------------------------------------------------------------------

def digest(plate_dir):
    """One digest over the set's CSVs (plates + outlines or dots), line endings
    normalised; what `atlas_version.json` records per shipped version."""
    h = hashlib.sha256()
    for name in SET_CSVS:
        path = os.path.join(plate_dir, name)
        if os.path.exists(path):
            with open(path, "rb") as fh:
                h.update(name.encode() + b"\0" + fh.read().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()[:16]


def shipped_version(set_name, repo_atlas=REPO_ATLAS):
    path = os.path.join(repo_atlas, set_name, VERSION_FILE)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def set_status(study_dir, repo_atlas=REPO_ATLAS):
    """How a study's copy stands against the shipped set:
    'current' (same CSVs), 'older' (an earlier shipped version, untouched),
    'edited' (edited here, or from a source this app never shipped),
    'none' (no shipped set of that name, or no copy yet)."""
    set_name = os.path.basename(os.path.normpath(study_dir))
    ship = os.path.join(repo_atlas, set_name)
    if not os.path.isdir(study_dir) or not os.path.isdir(ship):
        return "none"
    mine = digest(study_dir)
    if mine == digest(ship):
        return "current"
    v = shipped_version(set_name, repo_atlas) or {}
    if mine in (v.get("history") or []) and not own_edits(study_dir):
        return "older"
    return "edited"


def own_edits(study_dir):
    """The plates this study changed itself (the change list, less what an
    Update atlas logged), in plate order."""
    return sorted({r["plate_id"] for r in AP.read_changes(study_dir)
                   if r.get("plate_id") and r.get("detail") != "update"})


def update_overview(study_dir, repo_atlas=REPO_ATLAS):
    """(status, text for the Update atlas window (HTML), plates the study edited)."""
    import html
    status = set_status(study_dir, repo_atlas)
    mine = own_edits(study_dir)
    set_name = os.path.basename(os.path.normpath(study_dir))
    if status == "none":
        return status, ("The app ships no atlas called <b>%s</b>, so there is nothing to "
                        "update it from." % html.escape(set_name)), mine
    if status == "current":
        return status, "This study's copy of the atlas is up to date.", mine
    ver = (shipped_version(set_name, repo_atlas) or {}).get("version", "")
    diff = diff_sets(study_dir, os.path.join(repo_atlas, set_name))
    lines = []
    for pid, d in diff.items():
        bits = ["%s &rarr; %s" % (html.escape(o), html.escape(n)) for o, n in d["renamed"]]
        bits += ["new %s" % html.escape(n) for n in d["added"]]
        bits += ["%s removed" % html.escape(n) for n in d["removed"]]
        bits += ["%s reshaped" % html.escape(n) for n in d["reshaped"]]
        own = " <i>(you changed this plate)</i>" if pid in mine else ""
        lines.append("<li><b>%s</b>: %s%s</li>" % (html.escape(pid), ", ".join(bits), own))
    head = ("The app has a newer version of this atlas%s." % (" (%s)" % html.escape(ver) if ver else "")
            if status == "older" else
            "This study's copy differs from the atlas the app ships%s, and it has corrections "
            "of its own." % (" (%s)" % html.escape(ver) if ver else ""))
    tail = ("<p>Drawn ROIs on a renamed region count under the new name from the next "
            "Measure; ROIs on a removed or reshaped outline are marked for a look in the "
            "ROI curator. Nothing already measured changes.</p>")
    return status, "<p>%s</p><ul>%s</ul>%s" % (head, "".join(lines[:40]) + (
        "<li>… and %d more plates</li>" % (len(lines) - 40) if len(lines) > 40 else ""), tail), mine


def _plate_regions(plate_dir):
    """{plate_id: {key: (name, payload)}} for diffing: outlines by id (or a
    geometry key when ids are missing), dots by region."""
    out = {}
    if kind_of(plate_dir) == "polygons":
        for pid, qs in AP.read_polygons(os.path.join(plate_dir, "polygons.csv")).items():
            out[pid] = {("id", q["poly_id"]) if q["poly_id"] is not None else ("v", AP.encode_vertices(q["v"])):
                        (q["region"], q["v"]) for q in qs}
    else:
        _k, by = _seed_rows_by_plate(plate_dir)
        for pid, rows in by.items():
            m = {}
            for r in rows:
                m.setdefault(("r", r["region"]), (r["region"], []))[1].append(
                    (float(r["x_frac"] or 0), float(r["y_frac"] or 0)))
            out[pid] = m
    return out


def _iou(a, b, n=48):
    """Overlap of two outlines (fractions), by a coarse grid: enough to pair an
    old outline with its new self."""
    xs = [p[0] for p in a + b]
    ys = [p[1] for p in a + b]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    inter = union = 0
    for i in range(n):
        for j in range(n):
            x = x0 + (i + .5) * (x1 - x0) / n
            y = y0 + (j + .5) * (y1 - y0) / n
            ia, ib = AP._inside(x, y, a), AP._inside(x, y, b)
            inter += ia and ib
            union += ia or ib
    return inter / union if union else 0.0


def _pair_outlines(old, new):
    """[(old key or None, new key or None)] pairing old outlines with new ones:
    by id where both have one and it is plausibly the same outline (same name,
    or overlapping: two copies edited apart can give one id to different
    outlines), else by best overlap (>= 0.5)."""
    pairs, left = [], dict(new)
    for k, (name, v) in old.items():
        if (k in left and k[0] == "id"
                and (left[k][0] == name or _iou(v, left[k][1]) >= 0.3)):
            pairs.append((k, k))
            left.pop(k)
            continue
        best, score = None, 0.5
        for k2, (n2, v2) in left.items():
            s = _iou(v, v2)
            if s >= score:
                best, score = k2, s
        pairs.append((k, best))
        if best is not None:
            left.pop(best)
    pairs += [(None, k) for k in left]
    return pairs


def diff_sets(old_dir, new_dir):
    """{plate_id: {"renamed": [(old, new)], "added": [names], "removed": [names],
    "reshaped": [names]}} for the plates that differ."""
    a, b = _plate_regions(old_dir), _plate_regions(new_dir)
    polygons = kind_of(new_dir) == "polygons"
    alias = AP.region_aliases(os.path.basename(os.path.normpath(new_dir)))
    out = {}
    for pid in sorted(set(a) | set(b)):
        o, n = a.get(pid, {}), b.get(pid, {})
        d = {"renamed": [], "added": [], "removed": [], "reshaped": []}
        if polygons:
            for ko, kn in _pair_outlines(o, n):
                if ko is None:
                    d["added"].append(n[kn][0])
                elif kn is None:
                    d["removed"].append(o[ko][0])
                else:
                    on, ov = o[ko]
                    nn, nv = n[kn]
                    if alias.get(on, on) != nn:
                        d["renamed"].append((on, nn))
                    elif not _same_v(ov, nv):
                        d["reshaped"].append(nn)
        else:
            for k in set(o) | set(n):
                if k not in n:
                    d["removed"].append(k[1])
                elif k not in o:
                    d["added"].append(k[1])
                elif sorted(o[k][1]) != sorted(n[k][1]):
                    d["reshaped"].append(k[1])
        if any(d.values()):
            out[pid] = d
    return out


def update_set(study_dir, keep_mine=(), repo_atlas=REPO_ATLAS):
    """Refresh a study's copy from the shipped set, after a backup. Plates in
    `keep_mine` keep the study's own outlines/dots. Returns a summary dict.

    Only CSVs are replaced; a plate image the study lacks is copied, one whose
    bytes differ from the shipped one is never overwritten (that plate is kept
    as the study has it and reported). Renames the update brings are written
    to the change list, so ROIs drawn under the old names count under the new
    ones from the next Measure; removed and reshaped outlines are logged so
    their drawn ROIs are marked for a check.
    """
    set_name = os.path.basename(os.path.normpath(study_dir))
    ship = os.path.join(repo_atlas, set_name)
    keep = set(keep_mine)
    _k, ship_plates = _read_rows(os.path.join(ship, "plates.csv"))
    refused = []
    for p in ship_plates:
        src, dst = os.path.join(ship, p["image_file"]), os.path.join(study_dir, p["image_file"])
        if not os.path.exists(dst):
            shutil.copy2(src, dst)
        elif _file_digest(src) != _file_digest(dst):
            refused.append(p["plate_id"])
    keep |= set(refused)
    diff = diff_sets(study_dir, ship)
    where = backup(study_dir, "before_update")
    stamp = _now()
    kind = kind_of(ship)
    if kind == "polygons":
        mine = AP.read_polygons(os.path.join(study_dir, "polygons.csv"))
        theirs = AP.read_polygons(os.path.join(ship, "polygons.csv"))
        merged = {pid: (mine.get(pid, []) if pid in keep else theirs.get(pid, []))
                  for pid in set(mine) | set(theirs)}
        AP.write_polygons(os.path.join(study_dir, "polygons.csv"), merged)
    else:
        keys, mine = _seed_rows_by_plate(study_dir)
        skeys, theirs = _seed_rows_by_plate(ship)
        order = [p["plate_id"] for p in ship_plates]
        rows = []
        for pid in order + [x for x in mine if x not in order]:
            rows += mine.get(pid, []) if pid in keep else theirs.get(pid, [])
        _write_rows(os.path.join(study_dir, "seeds.csv"), skeys or keys, rows)
    # plates.csv: the shipped one (the plate list and midlines), unless a kept
    # plate is missing from it.
    shutil.copy2(os.path.join(ship, "plates.csv"), os.path.join(study_dir, "plates.csv"))
    log = []
    for pid, d in diff.items():
        if pid in keep:
            continue
        log += [{"time": stamp, "plate_id": pid, "kind": "rename", "old_name": o, "new_name": n,
                 "detail": "update"} for o, n in d["renamed"]]
        log += [{"time": stamp, "plate_id": pid, "kind": "delete", "old_name": n, "detail": "update"}
                for n in d["removed"]]
        log += [{"time": stamp, "plate_id": pid, "kind": "reshape", "old_name": n, "new_name": n,
                 "detail": "update"} for n in d["reshaped"]]
        log += [{"time": stamp, "plate_id": pid, "kind": "add", "new_name": n, "detail": "update"}
                for n in d["added"]]
    log.append({"time": stamp, "plate_id": "", "kind": "update",
                "detail": "from shipped %s" % ((shipped_version(set_name, repo_atlas) or {}).get("version", "?"))})
    AP.log_changes(study_dir, log)
    return {"backup": where, "plates_updated": sorted(p for p in diff if p not in keep),
            "kept": sorted(keep & set(diff)), "images_refused": refused}


def _file_digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_version_file(set_dir, version, history):
    """Maintainer: record this shipped set's digest and every earlier one."""
    d = digest(set_dir)
    hist = [h for h in history if h != d]
    with open(os.path.join(set_dir, VERSION_FILE), "w", encoding="utf-8") as fh:
        json.dump({"version": version, "digest": d, "history": hist}, fh, indent=1)
        fh.write("\n")
    return d



# ---- the Atlas curator page --------------------------------------------------

PAGE = os.path.join(HERE, "atlas_curator_page.html")
PAGE_NAME = "atlas_curator.html"


def page_payload(plate_dir, cfg):
    """page_data plus what only the study's atlas entry says (mirror, sides, title)."""
    import ls_atlas as AT
    data = page_data(plate_dir)
    try:
        ent = AT.entry(cfg)
    except Exception:  # noqa: BLE001 - a page without the mirror is still a page
        ent = None
    same = ent is not None and os.path.basename(
        os.path.normpath(getattr(ent, "set_dir", "") or "")) == data["set"]
    data["mirror"] = bool(same and getattr(ent, "micrograph_half", False))
    data["drawing_side"] = ("right" if same and getattr(ent, "micrograph_side", "right") == "left"
                            else "left")
    data["title"] = (getattr(ent, "label", "") if ent is not None else "") or data["set"]
    data["img_dir"] = data["set"] + "/"
    return data


def build_page(plate_dir, cfg, out=None):
    """Write the Atlas curator page (default `<set>/../atlas_curator.html`); returns its path.
    Images are referenced, never copied."""
    import ls_io as IO
    out = out or os.path.join(os.path.dirname(os.path.normpath(plate_dir)), PAGE_NAME)
    data = page_payload(plate_dir, cfg)
    if os.path.dirname(os.path.abspath(out)) != os.path.dirname(os.path.normpath(os.path.abspath(plate_dir))):
        # A page written elsewhere (a test build) points at the set by absolute path.
        data["img_dir"] = os.path.abspath(plate_dir).replace("\\", "/") + "/"
    with open(PAGE, encoding="utf-8") as fh:
        page = IO.fill(fh.read(), {"__DATA__": data})
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(page)
    os.replace(tmp, out)
    return out


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Atlas edits: apply a corrections zip, or check a set.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("apply-corrections", help="copy an exported corrections zip into atlas/<set>/")
    a.add_argument("zip")
    s = sub.add_parser("status", help="how a study's atlas copy stands against the shipped set")
    s.add_argument("study_set_dir")
    args = ap.parse_args(argv)
    if args.cmd == "apply-corrections":
        print("applied to atlas/%s/ - now run scripts/atlas_versions.py" % apply_corrections(args.zip))
    else:
        print(set_status(args.study_set_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
