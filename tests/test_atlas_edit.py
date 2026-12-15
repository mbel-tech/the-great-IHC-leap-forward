"""The Atlas curator's engine (ls_atlas_edit) and what reads its change list.

Pinned here:
  - saving a page's edits logs rename/add/delete/reshape, backs up first,
    never reuses an outline id, never touches images;
  - per-plate renames: drawn ROIs follow a rename (RenameBook), except where
    the old name is still on the plate (two outlines once shared it);
  - a reshape under 10% of the area marks nothing; a delete marks its region;
  - dot atlases: rename, add, move, delete dots;
  - Export corrections round-trips into a shipped set;
  - Update atlas: current / older / edited, the per-plate diff, keep mine,
    renames logged, an image whose bytes differ is never overwritten.

Run:  python tests/test_atlas_edit.py
"""

import csv
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "scripts"))

import atlas_polygons as AP  # noqa: E402
import ls_atlas_edit as E  # noqa: E402
import _plainrun  # noqa: E402

SQ = lambda x, s=0.1: [[x, .2], [x + s, .2], [x + s, .2 + s], [x, .2 + s]]  # noqa: E731


def _set(root, name="plates_x", kind="polygons"):
    d = os.path.join(str(root), "atlas", name)
    os.makedirs(d)
    with open(os.path.join(d, "plates.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["plate_id", "image_file", "px_w", "px_h", "regions", "midline_frac"])
        w.writerow(["p1", "p1.png", 100, 50, "Dm|Dl", 0.5])
        w.writerow(["p2", "p2.png", 100, 50, "Vv", 0.5])
    for p in ("p1", "p2"):
        with open(os.path.join(d, p + ".png"), "wb") as fh:
            fh.write(b"img-" + p.encode())
    if kind == "polygons":
        AP.write_polygons(os.path.join(d, "polygons.csv"), {
            "p1": [{"roi_number": 1, "region": "Dm", "status": "reviewed", "v": SQ(.1)},
                   {"roi_number": 2, "region": "Vl", "status": "reviewed", "v": SQ(.25)},
                   {"roi_number": 3, "region": "Vl", "status": "reviewed", "v": SQ(.4, .05)}],
            "p2": [{"roi_number": 1, "region": "Vv", "status": "reviewed", "v": SQ(.1)}]})
    else:
        with open(os.path.join(d, "seeds.csv"), "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["plate_id", "page", "plate_seq", "region", "region_raw", "is_unknown",
                        "colour_hex", "from_raster", "x_px", "y_px", "x_frac", "y_frac"])
            w.writerow(["p1", 1, 1, "Dl", "Dl", 0, "#ffff00", 0, 10, 10, .1, .2])
            w.writerow(["p1", 1, 1, "Dl", "Dl", 0, "#ffff00", 0, 20, 10, .2, .2])
            w.writerow(["p1", 1, 1, "Dm", "Dm", 0, "#00ff00", 0, 30, 10, .3, .2])
            w.writerow(["p2", 1, 2, "Vv", "Vv", 0, "#0000ff", 0, 30, 10, .3, .2])
    return d


def _outlines(d, pid):
    return E.page_data(d)["plates"][[p["id"] for p in E.page_data(d)["plates"]].index(pid)]["outlines"]


def test_page_data_has_ids_and_legend_fallback(tmp_path):
    d = _set(tmp_path)
    data = E.page_data(d)
    assert data["kind"] == "polygons"
    assert [o["id"] for o in data["plates"][0]["outlines"]] == [1, 2, 3]
    assert data["plates"][0]["legend"] == {}


def test_rename_add_delete_reshape_logged(tmp_path):
    d = _set(tmp_path)
    outs = _outlines(d, "p1")
    outs[0]["name"] = "Dd"                                   # rename Dm -> Dd
    outs[1]["v"] = SQ(.25, .2)                               # reshape Vl x4 area
    del outs[2]                                              # delete the small Vl
    outs.append({"id": None, "name": "Dl", "v": SQ(.6)})     # add
    res = E.apply_edits(d, {"plates": {"p1": {"outlines": outs}}})
    kinds = sorted(r["kind"] for r in AP.read_changes(d))
    assert kinds == ["add", "delete", "rename", "reshape"]
    assert res["renamed"] == [["p1", "Dm", "Dd"]]
    ids = sorted(q["poly_id"] for q in AP.read_polygons(os.path.join(d, "polygons.csv"))["p1"])
    assert ids == [1, 2, 4], ids                              # 3 deleted, never reused
    assert os.path.isdir(res["backup"]) and "_backups" in res["backup"]
    assert open(os.path.join(d, "p1.png"), "rb").read() == b"img-p1"
    plates = list(csv.DictReader(open(os.path.join(d, "plates.csv"))))
    assert plates[0]["regions"].split("|")[:2] == ["Dm", "Dl"] and "Dd" in plates[0]["regions"]


def test_deleted_id_not_reused_after_second_save(tmp_path):
    d = _set(tmp_path)
    outs = _outlines(d, "p1")[:2]
    E.apply_edits(d, {"plates": {"p1": {"outlines": outs}}})
    outs = _outlines(d, "p1") + [{"id": None, "name": "X", "v": SQ(.7)}]
    E.apply_edits(d, {"plates": {"p1": {"outlines": outs}}})
    assert max(q["poly_id"] for q in AP.read_polygons(os.path.join(d, "polygons.csv"))["p1"]) == 4


def test_renames_follow_unless_old_name_still_there(tmp_path):
    d = _set(tmp_path)
    outs = _outlines(d, "p1")
    outs[0]["name"] = "Dd"
    outs[1]["name"] = "Dl"                                   # one of two Vl -> Dl
    E.apply_edits(d, {"plates": {"p1": {"outlines": outs}}})
    assert AP.plate_renames(d) == {"p1": {"Dm": "Dd"}}       # Vl still on the plate
    book = AP.RenameBook(str(tmp_path))
    assert book.name("plates_x", "p1", "Dm") == "Dd"
    assert book.name("plates_x", "p1", "Vl") == "Vl"
    assert book.name("plates_x", "p2", "Dm") == "Dm"


def test_rename_chain(tmp_path):
    d = _set(tmp_path)
    for new in ("A", "B"):
        outs = _outlines(d, "p2")
        outs[0]["name"] = new
        E.apply_edits(d, {"plates": {"p2": {"outlines": outs}}})
    assert AP.plate_renames(d)["p2"] == {"Vv": "B"}


def test_rename_chains_follow_the_outline_not_the_name(tmp_path):
    d = _set(tmp_path)
    outs = _outlines(d, "p1")                      # Dm, Vl, Vl
    outs[0]["name"] = "Zz"                         # outline 1: Dm -> Zz
    E.apply_edits(d, {"plates": {"p1": {"outlines": outs}}})
    outs = _outlines(d, "p1")
    outs[1]["name"] = "Dm"                         # another outline takes the old name
    E.apply_edits(d, {"plates": {"p1": {"outlines": outs}}})
    outs = _outlines(d, "p1")
    outs[1]["name"] = "Qq"                         # ...and is renamed again
    E.apply_edits(d, {"plates": {"p1": {"outlines": outs}}})
    # Drawn under Dm = outline 1, which is Zz now (not Qq).
    assert AP.plate_renames(d)["p1"]["Dm"] == "Zz"


def test_one_name_renamed_two_ways_is_left_alone(tmp_path):
    d = _set(tmp_path)
    outs = _outlines(d, "p1")
    outs[1]["name"], outs[2]["name"] = "Dl", "Vx"  # both Vl outlines renamed differently
    E.apply_edits(d, {"plates": {"p1": {"outlines": outs}}})
    assert "Vl" not in AP.plate_renames(d).get("p1", {})


def test_small_reshape_marks_nothing_delete_marks(tmp_path):
    d = _set(tmp_path)
    outs = _outlines(d, "p1")
    outs[0]["v"] = [[x + .001, y] for x, y in outs[0]["v"]]  # moved, same area
    E.apply_edits(d, {"plates": {"p1": {"outlines": outs}}})
    assert AP.changed_regions(d) == {}
    E.apply_edits(d, {"plates": {"p1": {"outlines": _outlines(d, "p1")[1:]}}})
    assert list(AP.changed_regions(d)["p1"]) == ["Dm"]


def test_dots(tmp_path):
    d = _set(tmp_path, "plates_s", "seeds")
    data = E.page_data(d)
    assert data["kind"] == "seeds"
    dots = data["plates"][0]["dots"]
    for x in dots:
        if x["name"] == "Dl":
            x["name"] = "DL"
    dots[2]["x"] = .35                                       # move Dm
    dots.append({"id": None, "name": "Dc", "x": .5, "y": .5})
    res = E.apply_edits(d, {"plates": {"p1": {"dots": dots}}})
    kinds = sorted(r["kind"] for r in AP.read_changes(d))
    assert kinds == ["dot-add", "dot-move", "rename"], kinds
    rows = [r for r in csv.DictReader(open(os.path.join(d, "seeds.csv"))) if r["plate_id"] == "p1"]
    assert [r["region"] for r in rows] == ["DL", "DL", "Dm", "Dc"]
    assert rows[2]["x_px"] == "35.0"
    assert AP.plate_renames(d) == {"p1": {"Dl": "DL"}}
    assert res["marked"] == 1


def test_checks_saved(tmp_path):
    d = _set(tmp_path)
    E.apply_edits(d, {"checks": {"p1": {"checked": True, "ok": ["2"]}}})
    data = E.page_data(d)
    assert data["plates"][0]["checked"] is True and data["plates"][0]["ok"] == ["2"]


def test_export_and_apply_corrections(tmp_path):
    study = _set(tmp_path / "study")
    ship_root = str(tmp_path / "repo_atlas")
    shutil.copytree(study, os.path.join(ship_root, "plates_x"))
    outs = _outlines(study, "p2")
    outs[0]["name"] = "Vd"
    E.apply_edits(study, {"plates": {"p2": {"outlines": outs}}})
    z = str(tmp_path / "fix.zip")
    assert E.export_corrections(study, z, "9.9") >= 3
    assert E.apply_corrections(z, ship_root) == "plates_x"
    names = [q["region"] for q in AP.read_polygons(os.path.join(ship_root, "plates_x", "polygons.csv"))["p2"]]
    assert names == ["Vd"]
    assert not os.path.exists(os.path.join(ship_root, "plates_x", AP.CHANGES))
    bad = str(tmp_path / "bad.zip")
    import zipfile
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../polygons.csv", "x")
    try:
        E.apply_corrections(bad, ship_root)
        raise AssertionError("a path outside the set was accepted")
    except ValueError:
        pass


def test_update_atlas(tmp_path):
    ship_root = str(tmp_path / "repo_atlas")
    ship = _set(tmp_path / "ship")
    shutil.move(ship, os.path.join(ship_root, "plates_x"))
    ship = os.path.join(ship_root, "plates_x")
    study = _set(tmp_path / "study")
    assert E.set_status(study, ship_root) == "current"
    old = E.digest(ship)
    # The maintainer fixes the shipped set: plate 1's Dm was really Dd, plate 2 gets a Dl.
    polys = AP.read_polygons(os.path.join(ship, "polygons.csv"))
    polys["p1"][0]["region"] = "Dd"
    polys["p2"].append({"roi_number": 2, "region": "Dl", "status": "reviewed", "v": SQ(.6)})
    AP.write_polygons(os.path.join(ship, "polygons.csv"), polys)
    E.write_version_file(ship, "2", [old])
    assert E.set_status(study, ship_root) == "older"
    diff = E.diff_sets(study, ship)
    assert diff == {"p1": {"renamed": [("Dm", "Dd")], "added": [], "removed": [], "reshaped": []},
                    "p2": {"renamed": [], "added": ["Dl"], "removed": [], "reshaped": []}}
    res = E.update_set(study, keep_mine=["p2"], repo_atlas=ship_root)
    assert res["plates_updated"] == ["p1"] and res["kept"] == ["p2"]
    got = AP.read_polygons(os.path.join(study, "polygons.csv"))
    assert [q["region"] for q in got["p1"]][0] == "Dd"
    assert [q["region"] for q in got["p2"]] == ["Vv"]
    assert AP.plate_renames(study) == {"p1": {"Dm": "Dd"}}
    assert E.set_status(study, ship_root) == "edited"


def test_same_id_on_different_outlines_is_not_a_rename(tmp_path):
    ship_root = str(tmp_path / "repo_atlas")
    ship = _set(tmp_path / "ship")
    shutil.move(ship, os.path.join(ship_root, "plates_x"))
    ship = os.path.join(ship_root, "plates_x")
    study = _set(tmp_path / "study")
    # The study adds X; the shipped set later adds Y elsewhere; both get id 2.
    outs = _outlines(study, "p2")
    outs.append({"id": None, "name": "X", "v": SQ(.6)})
    E.apply_edits(study, {"plates": {"p2": {"outlines": outs}}})
    polys = AP.read_polygons(os.path.join(ship, "polygons.csv"))
    polys["p2"].append({"roi_number": 2, "region": "Y", "status": "reviewed", "v": SQ(.05, .3)})
    AP.write_polygons(os.path.join(ship, "polygons.csv"), polys)
    d = E.diff_sets(study, ship)["p2"]
    assert d["renamed"] == [] and d["added"] == ["Y"] and d["removed"] == ["X"]


def test_untouched_auto_outline_keeps_status_and_unknown_plate_refused(tmp_path):
    d = _set(tmp_path)
    polys = AP.read_polygons(os.path.join(d, "polygons.csv"))
    polys["p1"][2]["status"] = "auto"
    AP.write_polygons(os.path.join(d, "polygons.csv"), polys)
    outs = _outlines(d, "p1")
    outs[0]["name"] = "Dd"
    E.apply_edits(d, {"plates": {"p1": {"outlines": outs}}})
    st = sorted(q["status"] for q in AP.read_polygons(os.path.join(d, "polygons.csv"))["p1"])
    assert st == ["auto", "reviewed", "reviewed"], st
    try:
        E.apply_edits(d, {"plates": {"zzz": {"outlines": []}}})
        raise AssertionError("an unknown plate was accepted")
    except ValueError:
        pass


def test_update_never_overwrites_a_different_image(tmp_path):
    ship_root = str(tmp_path / "repo_atlas")
    shutil.move(_set(tmp_path / "ship"), os.path.join(ship_root, "plates_x"))
    study = _set(tmp_path / "study")
    with open(os.path.join(study, "p1.png"), "wb") as fh:
        fh.write(b"study's own picture")
    res = E.update_set(study, repo_atlas=ship_root)
    assert res["images_refused"] == ["p1"]
    assert open(os.path.join(study, "p1.png"), "rb").read() == b"study's own picture"


def test_update_overview_and_own_edits(tmp_path):
    ship_root = str(tmp_path / "repo_atlas")
    ship = _set(tmp_path / "ship")
    shutil.move(ship, os.path.join(ship_root, "plates_x"))
    ship = os.path.join(ship_root, "plates_x")
    study = _set(tmp_path / "study")
    status, text, mine = E.update_overview(study, ship_root)
    assert status == "current" and mine == [] and "up to date" in text
    old = E.digest(ship)
    polys = AP.read_polygons(os.path.join(ship, "polygons.csv"))
    polys["p1"][0]["region"] = "Dd"
    AP.write_polygons(os.path.join(ship, "polygons.csv"), polys)
    E.write_version_file(ship, "2", [old])
    status, text, mine = E.update_overview(study, ship_root)
    assert status == "older" and mine == [] and "Dm" in text and "Dd" in text
    # The study corrects plate 2 itself: an edited copy, plate 2 is its own.
    outs = _outlines(study, "p2")
    outs[0]["name"] = "Vd"
    E.apply_edits(study, {"plates": {"p2": {"outlines": outs}}})
    status, text, mine = E.update_overview(study, ship_root)
    assert status == "edited" and mine == ["p2"]
    # An update's own log lines are not the study's edits.
    E.update_set(study, keep_mine=mine, repo_atlas=ship_root)
    assert E.own_edits(study) == ["p2"]


def test_shipped_sets_have_version_files():
    for name in ("plates_wullimann", "plates_teleocichla", "plates_final", "plates"):
        v = E.shipped_version(name)
        assert v and v["digest"] == E.digest(os.path.join(REPO, "atlas", name)), name


if __name__ == "__main__":
    _plainrun.main(globals())
