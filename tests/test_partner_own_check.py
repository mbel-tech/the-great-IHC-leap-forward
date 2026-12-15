"""04i judges a scan on its own when 04f, not the operator, excluded its partner.

04f looks at one scan's picture - its focus, what its scan box caught - and the
paired scan has its own. Copying 04f's proposals across the pairing dropped
scans that were fine (user's call, 2026-12-15: judge them on their own). What
this pins, on a synthetic paired study:

  * partner excluded by 04f ("auto"), this scan fine  -> no exclusion row;
  * partner excluded by 04f, this scan fails 04f's check itself -> excluded,
    reason "own check: ...";
  * partner excluded by 04f, this scan's overview unreadable -> partner's call
    stands, as before;
  * partner excluded by the operator -> transferred, as before;
  * a re-run drops an old transferred row for a scan that now passes.

Run:  python tests/test_partner_own_check.py
"""

import contextlib
import csv
import io
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from _fixture import temp_study, load_stage  # noqa: E402

fails = 0


def chk(label, got, want):
    global fails
    ok = str(got) == str(want)
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {label:<62} {got!r}" + ("" if ok else f"   want {want!r}"))


def _wcsv(path, rows, cols):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def _overview(path, radius_px):
    """A dark frame with one bright disc: tissue of a known size."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    n = 1200
    yy, xx = np.mgrid[:n, :n]
    img = np.full((n, n), 6, np.uint8)
    img[(yy - n / 2) ** 2 + (xx - n / 2) ** 2 < radius_px ** 2] = 170
    # Some texture, so the mask is tissue rather than a flat plate.
    rng = np.random.default_rng(0)
    img = np.clip(img.astype(int) + rng.integers(0, 12, img.shape), 0, 255)
    Image.fromarray(img.astype(np.uint8)).save(path)


with temp_study(acquisition={"layout": "paired", "markers": ["Mk1", "Mk2"]}):
    P4 = load_stage("04i_propagate_to_perk.py", name="lsstage_04i_own")
    SRC, TGT = "Mk2", "Mk1"
    # (source uid, target uid, source decision, target disc radius px or None
    #  for no overview, target focus)
    cases = {
        "fine":     ("AB12_1b-s0", "AB12_1a-s0", "auto",   400, 0.40),
        "speck":    ("AB12_1b-s1", "AB12_1a-s1", "auto",   30,  0.40),
        "blurred":  ("AB12_1b-s2", "AB12_1a-s2", "auto",   400, 0.03),
        "unread":   ("AB12_1b-s3", "AB12_1a-s3", "auto",   None, 0.40),
        "operator": ("AB12_1b-s4", "AB12_1a-s4", "manual", 400, 0.40),
    }
    _wcsv(P4.PAIRS_CSV,
          [{"section_uid": f"AB12_sec{i:03d}", "status": "matched",
            "mk1_scene_uid": t, "mk2_scene_uid": s}
           for i, (s, t, *_r) in enumerate(cases.values())],
          ["section_uid", "status", "mk1_scene_uid", "mk2_scene_uid"])
    _wcsv(os.path.join(P4.REFORMAT_DIR, "reformat_index.csv"), [],
          ["id", "kind", "angle"])
    _wcsv(os.path.join(P4.REFORMAT_DIR, "excluded_sections.csv"),
          [{"scene_uid": s, "decision": d, "reason": "partner's own reason"}
           for s, t, d, *_r in cases.values()],
          ["scene_uid", "decision", "reason"])
    focus_rows = []
    for s, t, d, radius, f in cases.values():
        focus_rows.append({"scene_uid": t, "animal": "AB12", "marker_channel": TGT,
                           "um_px": "5.20", "focus_score": f})
        if radius is not None:
            _overview(os.path.join(P4.OVERVIEW_DIR, "AB12", TGT, t + "_DAPI.png"), radius)
    _wcsv(os.path.join(P4.OUT_ROOT, "qc", "focus.csv"), focus_rows,
          ["scene_uid", "animal", "marker_channel", "um_px", "focus_score"])

    # An old file from before: every partner exclusion transferred.
    _wcsv(P4.OUT_CSV,
          [dict(perk_scene_uid=t, pcna_scene_uid=s, animal="AB12", extra_rotation=0,
                flip=0, excluded=1, align_iou="", final_iou_256="", flip_margin="",
                confidence="", reason="PCNA partner excluded by the operator",
                source="derived",
                derived_as=f"pcna_scene_uid={s};extra_rotation=0;flip=0;excluded=1")
           for s, t, *_r in cases.values()],
          P4.OVERRIDE_KEYS)

    out = io.StringIO()
    saved = sys.argv
    sys.argv = ["04i"]
    try:
        with contextlib.redirect_stdout(out):
            P4.main()
    finally:
        sys.argv = saved
    with open(P4.OUT_CSV, newline="", encoding="utf-8") as fh:
        rows = {r["perk_scene_uid"]: r for r in csv.DictReader(fh)}

    def excl(name):
        r = rows.get(cases[name][1])
        return (r or {}).get("excluded", "none")

    chk("own check passes: no exclusion row (old one dropped)", excl("fine"), "none")
    chk("own check finds no tissue: excluded", excl("speck"), "1")
    chk("...with its own reason",
        rows[cases["speck"][1]]["reason"].startswith(P4.OWN_REASON + "no tissue piece"),
        True)
    chk("own check finds no nuclear detail: excluded", excl("blurred"), "1")
    chk("...with its own reason",
        "no resolvable nuclear detail" in rows[cases["blurred"][1]]["reason"], True)
    chk("unreadable overview: the partner's call stands", excl("unread"), "1")
    chk("...as a transferred exclusion",
        rows[cases["unread"][1]]["reason"], "PCNA partner excluded by the operator")
    chk("operator's exclusion: transferred as before", excl("operator"), "1")
    chk("...as a transferred exclusion",
        rows[cases["operator"][1]]["reason"], "PCNA partner excluded by the operator")
    chk("the summary says what happened",
        "checked on its own : 3 (1 kept, 2 excluded, 1 unreadable" in out.getvalue(), True)

    # The function on its own.
    good = os.path.join(P4.OVERVIEW_DIR, "AB12", TGT, cases["fine"][1] + "_DAPI.png")
    chk("own_check: fine scan passes", P4.own_check(good, 5.2, 0.4), "")
    chk("own_check: no focus value judges tissue only", P4.own_check(good, 5.2, None), "")
    chk("own_check: missing file is None", P4.own_check(good + ".nope", 5.2, 0.4), None)

print()
print("ALL PASS" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
