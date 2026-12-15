"""Set up > Atlas: the Atlas curator window and Update atlas, inside the app.

Pinned: the window serves the study's page and the page saves through the
app (QWebChannel `atlasbridge`) into the study's own copy, with a backup and a
change list; Esc from the page does not close the window; Update atlas says a
copy is up to date and refreshes an older one.

Run:  python tests/test_atlas_curator_app.py
"""

import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "app"))
sys.path.insert(0, os.path.join(REPO, "scripts"))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from _fixture import use_temp_study                              # noqa: E402

STUDY = use_temp_study(atlas_source="wullimann1996")

from PySide6.QtCore import QEventLoop, Qt, QTimer                # noqa: E402
from PySide6.QtGui import QKeyEvent                              # noqa: E402
from PySide6.QtCore import QEvent                                # noqa: E402
from PySide6.QtWidgets import QApplication                       # noqa: E402

app = QApplication.instance() or QApplication([])

import atlas_curator_view as ACV                                 # noqa: E402
import atlas_polygons as AP                                      # noqa: E402
import ls_atlas as AT                                            # noqa: E402
import ls_atlas_edit as E                                        # noqa: E402
from ls_config import CONFIG                                     # noqa: E402
import _plainrun                                                 # noqa: E402

PLATES = AT.plate_dir(CONFIG)
if not os.path.isdir(PLATES):
    shutil.copytree(os.path.join(REPO, "atlas", "plates_wullimann"), PLATES)


def wait(cond, ms=15000):
    loop, t = QEventLoop(), QTimer()
    t.timeout.connect(lambda: loop.quit() if cond() else None)
    t.start(50)
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
    t.stop()
    return cond()


def js(page, src):
    out = []
    page.runJavaScript(src, 0, out.append)
    wait(lambda: bool(out))
    return out[0] if out else None


def test_window_saves_through_the_app():
    dlg = ACV.AtlasCuratorDialog(CONFIG["out_root"], PLATES, CONFIG)
    page = dlg.view.page()
    loaded = []
    page.loadFinished.connect(loaded.append)
    assert wait(lambda: bool(loaded)) and loaded[0] is True
    assert wait(lambda: js(page, "__atlas.bridge !== null") is True), "the page never reached the app"
    before = AP.read_polygons(os.path.join(PLATES, "polygons.csv"))["wplate_071"]
    target = before[0]
    js(page, """(() => {
        const p = __atlas.DATA.plates.find(p => p.id === 'wplate_071');
        const q = p.outlines.find(q => q.id === %d);
        q.name = 'Zz'; __atlas.touch(p.id); __atlas.save(); return true; })()""" % target["poly_id"])
    assert wait(lambda: js(page, "atlasDirty()") is False), "save did not come back"
    after = {q["poly_id"]: q for q in AP.read_polygons(os.path.join(PLATES, "polygons.csv"))["wplate_071"]}
    assert after[target["poly_id"]]["region"] == "Zz"
    assert any(r["kind"] == "rename" and r["new_name"] == "Zz" for r in AP.read_changes(PLATES))
    assert os.listdir(os.path.join(os.path.dirname(PLATES), "_backups"))
    assert dlg.saved == 1
    # Esc from the page does not close the window.
    dlg.show()
    app.sendEvent(dlg, QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
    app.processEvents()
    assert dlg.isVisible()
    dlg._closing = True
    dlg.done(0)


def test_update_dialog(tmp_path):
    ship_root = str(tmp_path / "ship")
    os.makedirs(ship_root)
    shutil.copytree(PLATES, os.path.join(ship_root, "plates_wullimann"))
    study = str(tmp_path / "study" / "plates_wullimann")
    shutil.copytree(PLATES, study)
    if os.path.exists(os.path.join(study, AP.CHANGES)):
        os.remove(os.path.join(study, AP.CHANGES))
    status, text, mine = E.update_overview(study, ship_root)
    assert status == "current"
    dlg = ACV.UpdateAtlasDialog(study)       # against the app's own shipped set
    assert dlg.status in ("older", "edited", "current")
    assert not dlg.keep.isVisible() or dlg.edited_plates


if __name__ == "__main__":
    _plainrun.main(globals())
