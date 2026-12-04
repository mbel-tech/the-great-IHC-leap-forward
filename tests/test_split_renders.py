"""Pictures drawn straight from the CZI blank the other half of a cut scene.

A half of a scene cut in two (ls_split) is measured on its parent's CZI scene,
so the scene-sized pictures - 06i's whole-scene rendering and 04u's whole
section - read the full scene rectangle. On a half, the other section must be
black, exactly as never-scanned tiles are; on a scene that was never cut,
nothing changes.

04o and 01l already blank outside the tissue silhouette read from the half's
own overview, in which the other section is already 0 (01.write_halves).

Run:  python tests/test_split_renders.py
"""

import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from _fixture import use_temp_study, load_stage  # noqa: E402

STUDY = use_temp_study()
OV6 = load_stage("06i_detection_overlays.py")
PIC = load_stage("04u_roi_pictures.py")
import ls_split as SP  # noqa: E402

fails = 0


def chk(label, got, want=True):
    global fails
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {label:62} {'' if ok else f'{got!r} != {want!r}'}")
    if not ok:
        fails += 1


PARENT = "AN01_s01a_sc00"
RX, RY, RW, RH = 1000, 2000, 400, 300            # scene rectangle, CZI px
SP.save(STUDY.out_root, {"version": 1, "cuts": {PARENT: {
    "line_overview_px": [[0, 15], [40, 15]], "overview_size": [40, 30],
    "halves": [PARENT + "-1", PARENT + "-2"]}}})

print("--- the band mask ---")
m = SP.czi_band_mask(SP.load(STUDY.out_root), PARENT + "-1", (RX, RY, RW, RH),
                     RX, RY, RW, RH)
chk("half 1 keeps the upper rows", (bool(m[:149].all()), bool(m[151:].any())), (True, False))
m2 = SP.czi_band_mask(SP.load(STUDY.out_root), PARENT + "-2", (RX, RY, RW, RH),
                      RX, RY + 100, RW, 100)
chk("a band of half 2", (bool(m2[:49].any()), bool(m2[51:].all())), (False, True))
chk("an uncut scene has no mask",
    SP.czi_band_mask(SP.load(STUDY.out_root), PARENT, (RX, RY, RW, RH), RX, RY, RW, RH), None)


class _Doc:
    def read(self, roi, plane, scene, zoom):
        return np.full((roi[3], roi[2]), 1000, np.uint16)[None]


def g_row(uid):
    return {"scene_uid": uid, "scene_index": "0", "scene_x": RX, "scene_y": RY,
            "scene_w": RW, "scene_h": RH, "m00": 1, "m01": 0, "m02": RX,
            "m10": 0, "m11": 1, "m12": RY}


print("--- 06i whole-scene rendering ---")
for uid in (PARENT + "-1", PARENT + "-2", PARENT):
    path = os.path.join(STUDY.root, uid + ".png")
    OV6.draw_scene(_Doc(), g_row(uid), OV6.D5.MARKERS[0] if hasattr(OV6.D5, "MARKERS")
                   else "Marker1", [], {}, {}, 0, 2000, path, ["x"], tissue=None)
    a = np.asarray(Image.open(path).convert("L"))
    pic = a[a.shape[0] - RH:]                    # below the strip
    upper, lower = int(pic[:140].max()), int(pic[160:].max())
    want = {PARENT + "-1": (True, False), PARENT + "-2": (False, True),
            PARENT: (True, True)}[uid]
    chk(f"{uid}: upper / lower drawn", (upper > 0, lower > 0), want)

print("--- 04u whole section ---")
band = np.full((RH, RW, 3), 200, np.uint8)
PIC.blank_other_half(band, PARENT + "-2", (RX, RY, RW, RH), RX, RY)
chk("half 2's picture is black above the line",
    (int(band[:140].max()), int(band[160:].min())), (0, 200))
band = np.full((RH, RW, 3), 200, np.uint8)
PIC.blank_other_half(band, PARENT, (RX, RY, RW, RH), RX, RY)
chk("an uncut scene's picture is untouched", int(band.min()), 200)

print("--- 01l scene pictures ---")
SR = load_stage("01l_scene_renders.py")
pic = np.full((30, 40), 9, np.uint8)
chk("01l blanks a half", (SR.blank_half(PARENT + "-1", (pic,)), int(pic[20:].max()),
                          int(pic[:10].min())), (True, 0, 9))
pic = np.full((30, 40), 9, np.uint8)
chk("01l leaves an uncut scene", (SR.blank_half(PARENT, (pic,)), int(pic.min())), (False, 9))

print()
print("ALL PASS" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
