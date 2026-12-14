"""The app's Apply cuts: what it runs, and when the curator bar offers it.

A cut drawn with the curator's Scissors is only an ask in the key
ls_roi_curator_v1_cuts until 04y makes it. Apply cuts runs 04y and then the
preparation stages that work per section - pairing onward, whichever this
study uses - and rebuilds the curator page and the tissue outlines, so the
halves appear as sections of their own. The button shows only while the key
holds an ask 04y has not carried out.

Run:  python tests/test_split_app.py
"""
import json
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, os.path.join(REPO, "app"))
sys.path.insert(0, os.path.join(REPO, "tests"))

import state as ST  # noqa: E402
import workflow as W  # noqa: E402
import ls_split as SP  # noqa: E402

FAILED = 0


def check(what, got, want=True):
    global FAILED
    ok = got == want
    FAILED += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {what:66s} {got!r}" + ("" if ok else f"  (wanted {want!r})"))


class Names:
    def __init__(self, out_root, markers, layout):
        self.out_root, self.markers, self.layout = out_root, list(markers), layout

    def path(self, artifact, marker):
        return os.path.join(self.out_root, "reformatted", f"{artifact}_{marker}.csv")

    analysis_set_path = lambda self, marker: os.path.join(  # noqa: E731
        self.out_root, "reformatted", f"{marker}_analysis_set.csv")

    def legacy_path(self, artifact, marker):
        return None


def study(root, markers=("AF568",), layout="multiplex", **steps):
    cfg = {"out_root": root, "steps": steps}
    return W.Study(root, Names(root, markers, layout), cfg)


print("--- the keys are kept with the project ---")
check("the asks are a curator key", SP.CURATOR_KEY in ST.KEYS)
check("the backups are a curator key", SP.BACKUP_KEY in ST.KEYS)
check("...a quiet one", SP.BACKUP_KEY in ST.QUIET_KEYS)

print("--- what Apply cuts runs ---")
with tempfile.TemporaryDirectory() as root:
    one = W.split_chain(study(root))
    check("starts with 04y", one[0], "split_scenes")
    check("ends with the curator page and the outlines", one[-2:], ["roi_curator", "tissue_outlines"])
    check("a one-marker study pairs nothing", [s for s in one if s in ("pair", "propagate_perk")], [])
    check("the section images are rebuilt", "reformat_pcna" in one)
    two = W.split_chain(study(root, ("AF568", "AF488"), "paired",
                              mask_artifacts=True, censor_clipped=True))
    check("a paired study pairs again", "pair" in two and "propagate_perk" in two)
    check("...in the Prepare order", two.index("pair") < two.index("reformat_pcna")
          < two.index("propagate_perk") < two.index("roi_curator"))
    check("a switched-on step runs", "artifact_pcna" in two)
    off = W.split_chain(study(root, ("AF568", "AF488"), "paired", mask_artifacts=False))
    check("a switched-off step does not", "artifact_pcna" in off, False)
    check("nothing that reads the slides again",
          [s for s in two if s in ("manifest", "overviews", "saturation_raw", "verify")], [])

print("--- when the bar offers it ---")
with tempfile.TemporaryDirectory() as root:
    import ls_curation as CU  # noqa: E402
    me = CU.study_id(root)

    def asks(v):
        os.makedirs(os.path.join(root, "curation"), exist_ok=True)
        with open(os.path.join(root, "curation", SP.CURATOR_KEY + ".json"), "w",
                  encoding="utf-8") as fh:
            fh.write(json.dumps({"_studies": {me: v}}))

    check("no key: nothing to apply", W.cuts_pending(root), False)
    asks({"AN1_s01a_sc01": {"ask": "cut", "clicks": [[0, 1], [256, 1]]}})
    check("a cut not made yet", W.cuts_pending(root), True)
    SP.save(root, {"version": 1, "cuts": {"AN1_s01a_sc01": {
        "clicks": [[0.0, 1.0], [256.0, 1.0]], "halves": ["AN1_s01a_sc01-1", "AN1_s01a_sc01-2"],
        "line_overview_px": [[0, 1], [9, 1]], "overview_size": [9, 9]}}})
    check("the same cut made: nothing to apply", W.cuts_pending(root), False)
    def page_has(uids):
        with open(os.path.join(root, "curation", "curator_sections.json"), "w",
                  encoding="utf-8") as fh:
            json.dump({"version": 1, "sections": [{"uid": u, "marker": "AF568"}
                                                  for u in uids]}, fh)
    page_has(["AN1_s01a_sc01"])
    check("made, but the page was never rebuilt with the halves", W.cuts_pending(root), True)
    page_has(["AN1_s01a_sc01-1", "AN1_s01a_sc01-2"])
    check("made and on the page: nothing", W.cuts_pending(root), False)
    asks({"AN1_s01a_sc01": {"ask": "join"}})
    check("a join of a cut scene", W.cuts_pending(root), True)
    SP.save(root, {"version": 1, "cuts": {}})
    check("a join already made: nothing", W.cuts_pending(root), False)
    asks({"AN1_s01a_sc02": {"ask": "cut", "clicks": [[0, 1], [256, 1]]}})
    SP.save(root, {"version": 1, "cuts": {}, "refused": {"AN1_s01a_sc02": {"why": "x"}}})
    check("a cut refused: still offered (it can be tried again)", W.cuts_pending(root), True)

print("--- a cut confirmed in the page starts the run by itself ---")
with tempfile.TemporaryDirectory() as root:
    me = CU.study_id(root)
    def asks2(v):
        os.makedirs(os.path.join(root, "curation"), exist_ok=True)
        with open(os.path.join(root, "curation", SP.CURATOR_KEY + ".json"), "w",
                  encoding="utf-8") as fh:
            fh.write(json.dumps({"_studies": {me: v}}))
    go, seen = W.auto_cuts(root, None)
    check("nothing asked: no run", go, False)
    asks2({"AN1_s01a_sc01": {"ask": "cut", "clicks": [[0, 1], [256, 1]]}})
    go, seen = W.auto_cuts(root, seen)
    check("a new cut: run", go, True)
    go, seen = W.auto_cuts(root, seen)
    check("the same asks saved again: not twice", go, False)
    SP.save(root, {"version": 1, "cuts": {}, "refused": {"AN1_s01a_sc01": {"why": "x"}}})
    go, seen = W.auto_cuts(root, seen)
    check("refused: not retried by itself (Apply cuts is still offered)", go, False)
    asks2({})
    go, seen = W.auto_cuts(root, seen)
    check("Undo cut: no run", go, False)
    asks2({"AN1_s01a_sc02": {"ask": "join"}})
    go, seen = W.auto_cuts(root, seen)
    check("a join is left to Apply cuts", go, False)

print("--- the button ---")
try:
    from PySide6.QtWidgets import QApplication  # noqa: E402
    app = QApplication.instance() or QApplication([])
    import curator_view as CV  # noqa: E402
except ImportError as exc:
    print("SKIP the button (%s)" % exc)
else:
    with tempfile.TemporaryDirectory() as root:
        view = CV.CuratorView(None, root)
        got = []
        view.cuts_requested.connect(lambda: got.append(1))
        view.set_cuts(False)
        check("hidden with nothing to apply", view.cuts_btn.isVisibleTo(view), False)
        view.set_cuts(True)
        check("shown with a cut to make", view.cuts_btn.isVisibleTo(view), True)
        view.cuts_btn.click()
        check("pressing it asks for the run", got, [1])

print()
print("ALL PASS" if not FAILED else f"{FAILED} FAILED")
sys.exit(1 if FAILED else 0)
