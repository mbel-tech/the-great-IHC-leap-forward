"""Importers and an interpolated plate.

The ROI curator exports a plate it suggested between two anchor sections as an
ordinary assignment (plate columns filled, status plate_only) flagged with
`plate_interpolated` = 1. Both importers (04q and the app's Bring in) must read
such a row WITHOUT its plate - otherwise bringing an export back in turns every
suggestion into a hand-made anchor that no longer follows the anchors around
it - while keeping everything else on the row, and must read an export from
before the column existed exactly as before.

Run:  python tests/test_interp_import.py
"""

import importlib.util
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "app"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ls_atlas as AT                                          # noqa: E402
from _fixture import temp_study                                # noqa: E402

HEAD = ("scene_uid,animal,marker,subset,section_order,plate_set,plate_id,plate_index,"
        "plate_fp,plate_px,plate_verified,plate_has_seeds,n_landmarks,n_background,"
        "transform,status,favorite,view_rotation_deg,excluded,difficult,not_carried")
ANCHOR = ("AN14_s01a_sc00,AN14,AF568,all,1,plates_final,plate_009,8,edd3b3e74d7f,"
          "1409x1134,ok,1,0,0,,plate_only,0,0.0,0,0,0")
SUGGEST = ("AN14_s01a_sc01,AN14,AF568,all,2,plates_final,plate_010,9,aaaaaaaaaaaa,"
           "1400x1100,ok,1,0,0,,plate_only,1,0.0,0,0,0")

fails = 0


def chk(label, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(("PASS " if ok else "FAIL ") + label + ("" if ok else f"   got {got!r} want {want!r}"))


def write(d, text):
    p = os.path.join(d, "roi_plates.csv")
    with open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    return p


def load_04q():
    spec = importlib.util.spec_from_file_location(
        "q04", os.path.join(ROOT, "scripts", "04q_import_curation.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ---- the helper -------------------------------------------------------------
row = {"plate_id": "plate_010", "plate_index": "9", "plate_fp": "x", "plate_px": "1x1",
       "plate_verified": "ok", "favorite": "1", "plate_interpolated": "1"}
out = AT.without_suggestion(row)
chk("an interpolated row loses its plate", out["plate_id"], "")
chk("...every plate column", [out[k] for k in AT.PLATE_COLUMNS], [""] * 5)
chk("...keeps the favourite", out["favorite"], "1")
chk("...and the caller's row is not changed", row["plate_id"], "plate_010")
old = {"plate_id": "plate_010", "favorite": "1"}
chk("a row from before the column is returned as it is", AT.without_suggestion(old) is old, True)
flag0 = dict(old, plate_interpolated="0")
chk("a row flagged 0 keeps its plate", AT.without_suggestion(flag0)["plate_id"], "plate_010")

with temp_study() as _st, tempfile.TemporaryDirectory() as d:
    import import_exports as IE

    # ---- the app's Bring in ----------------------------------------------------
    p = write(d, HEAD + ",plate_interpolated\n" + ANCHOR + ",0\n" + SUGGEST + ",1\n")
    S, _, _ = IE.rebuild(p, k=1.0)
    chk("Bring in: the anchor is a decision", S["AN14_s01a_sc00"]["assigned"], True)
    chk("Bring in: ...on its plate", S["AN14_s01a_sc00"]["plate_id"], "plate_009")
    chk("Bring in: the suggestion is not", S["AN14_s01a_sc01"]["assigned"], False)
    chk("Bring in: ...names no plate", S["AN14_s01a_sc01"]["plate_id"], "")
    chk("Bring in: ...keeps its favourite", S["AN14_s01a_sc01"]["fav"], True)

    p_old = write(d, HEAD + "\n" + ANCHOR + "\n" + SUGGEST + "\n")
    S_old, _, _ = IE.rebuild(p_old, k=1.0)
    chk("Bring in: an old export reads as before",
        (S_old["AN14_s01a_sc01"]["assigned"], S_old["AN14_s01a_sc01"]["plate_id"]),
        (True, "plate_010"))

    # ---- 04q ---------------------------------------------------------------------
    Q = load_04q()
    p = write(d, HEAD + ",plate_interpolated\n" + ANCHOR + ",0\n" + SUGGEST + ",1\n")
    state, _skipped = Q.build(Q.load(p), [], [], lambda uid, m: 1.0)
    chk("04q: the anchor is a decision", state["AN14_s01a_sc00"]["assigned"], True)
    chk("04q: the suggestion is not", state["AN14_s01a_sc01"]["assigned"], False)
    chk("04q: ...names no plate", state["AN14_s01a_sc01"]["plate_id"], "")
    chk("04q: ...keeps its favourite", state["AN14_s01a_sc01"]["fav"], True)

# ---- a row with nothing but a suggestion is skipped ----------------------------
BARE = ("AN14_s01a_sc02,AN14,AF568,all,3,plates_final,plate_011,10,bbbbbbbbbbbb,"
        "1400x1100,ok,1,0,0,,plate_only,0,0.0,0,0,0")
chk("suggestion_only: a bare suggestion", AT.suggestion_only(
    dict(zip(HEAD.split(",") + ["plate_interpolated"], BARE.split(",") + ["1"]))), True)
chk("suggestion_only: a favourite with one is not", AT.suggestion_only(
    dict(zip(HEAD.split(",") + ["plate_interpolated"], SUGGEST.split(",") + ["1"]))), False)
with temp_study() as _st, tempfile.TemporaryDirectory() as d:
    import import_exports as IE
    p = write(d, HEAD + ",plate_interpolated\n" + ANCHOR + ",0\n" + BARE + ",1\n")
    S, _, _ = IE.rebuild(p, k=1.0)
    chk("Bring in: a bare suggestion makes no record, so --merge keeps stored work",
        "AN14_s01a_sc02" in S, False)
    Q = load_04q()
    state, _ = Q.build(Q.load(p), [], [], lambda uid, m: 1.0)
    chk("04q: likewise", "AN14_s01a_sc02" in state, False)

# ---- an interpolated plate the operator drew on ("<how>+kept") -----------------
# It counts as assigned in the curator; drawing on it keeps the plate AND the
# flag. An importer restores both: the plate as a plate, the flag as `interp`.
KEPT = ("AN14_s01a_sc03,AN14,AF568,all,4,plates_final,plate_012,11,cccccccccccc,"
        "1400x1100,ok,1,0,0,,plate_only,0,0.0,0,0,0")
kr = dict(zip(HEAD.split(",") + ["plate_interpolated", "interp_spacing"],
              KEPT.split(",") + ["1", "learned+kept"]))
chk("kept_suggestion: the spacing it was made with", AT.kept_suggestion(kr), "learned")
chk("kept_suggestion: a plain suggestion is not kept",
    AT.kept_suggestion(dict(kr, interp_spacing="learned")), None)
chk("kept_suggestion: an extrapolated one keeps its suffix",
    AT.kept_suggestion(dict(kr, interp_spacing="even+extrapolated+kept")), "even+extrapolated")
chk("a kept row is not suggestion-only", AT.suggestion_only(kr), False)
chk("...and keeps its plate", AT.without_suggestion(kr)["plate_id"], "plate_012")
with temp_study() as _st, tempfile.TemporaryDirectory() as d:
    import import_exports as IE
    p = write(d, HEAD + ",plate_interpolated,interp_spacing\n" + ANCHOR + ",0,\n"
              + KEPT + ",1,learned+kept\n")
    S, _, _ = IE.rebuild(p, k=1.0)
    k = S["AN14_s01a_sc03"]
    chk("Bring in: a kept plate is restored", (k["assigned"], k["plate_id"]), (True, "plate_012"))
    chk("Bring in: ...with its flag", k.get("interp"), "learned")
    chk("Bring in: the anchor has no flag", "interp" in S["AN14_s01a_sc00"], False)
    Q = load_04q()
    state, _ = Q.build(Q.load(p), [], [], lambda uid, m: 1.0)
    k = state["AN14_s01a_sc03"]
    chk("04q: a kept plate is restored", (k["assigned"], k["plate_id"]), (True, "plate_012"))
    chk("04q: ...with its flag", k.get("interp"), "learned")
    chk("04q: the anchor has no flag", "interp" in state["AN14_s01a_sc00"], False)

print("\nALL PASS" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
