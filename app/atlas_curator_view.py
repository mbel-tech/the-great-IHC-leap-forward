"""Set up > Atlas: "Correct atlas…" (the Atlas curator) and "Update atlas…".

Both work on the study's own copy of its atlas, `<out_root>/atlas/<set>`
(ls_atlas.plate_dir). All the work is in `scripts/ls_atlas_edit.py`; this file
is the frame around it, so the command line (`atlas_curator.py --apply`,
`ls_atlas_edit.py status`) and the app cannot disagree.

The Atlas curator page is served over the app's loopback server like the ROI
curator (a file:// page could not show the plate images above its own folder),
and talks back through a QWebChannel object, `atlasbridge`, with two calls:
`save(json)` writes the edits (backup + change list) and answers with the fresh
plates, and `exportCorrections()` asks where to put the corrections zip.
"""

import json
import os

from PySide6.QtCore import QObject, Qt, Slot
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineScript
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QLabel,
                               QMessageBox, QVBoxLayout)

import ls_atlas as AT
import ls_atlas_edit as E
from curator_view import CuratorPage, LocalServer
from widgets import QUIET
import window_fit  # noqa: E402

#: What to tell a person after a save; the ROI curator page carries the atlas inside it.
AFTER_SAVE = ("Atlas saved. Press Rebuild page on the ROI annotation page to see the new names "
              "and outlines there; drawn ROIs count under new names from the next Measure.")


def study_set(cfg):
    """The study's copy of its atlas, or None when there is none to edit."""
    try:
        d = AT.plate_dir(cfg)
    except Exception:                                       # noqa: BLE001
        return None
    return d if os.path.exists(os.path.join(d, "plates.csv")) else None


class AtlasBridge(QObject):
    """What the page may ask of the app."""

    def __init__(self, plate_dir, cfg, parent=None, on_saved=None, version=""):
        super().__init__(parent)
        self.plate_dir, self.cfg = plate_dir, cfg
        self.on_saved = on_saved
        self.version = version
        self.parent_widget = parent

    @Slot(str, result=str)
    def save(self, body):
        try:
            res = E.apply_edits(self.plate_dir, json.loads(body))
        except Exception as exc:                            # noqa: BLE001
            return json.dumps({"error": str(exc)})
        if self.on_saved:
            self.on_saved(res)
        return json.dumps({"changes": res["changes"], "marked": res["marked"],
                           "renamed": res["renamed"],
                           "data": E.page_payload(self.plate_dir, self.cfg)})

    @Slot(result=str)
    def exportCorrections(self):                            # noqa: N802 - the page's name
        set_name = os.path.basename(os.path.normpath(self.plate_dir))
        path, _f = QFileDialog.getSaveFileName(
            self.parent_widget, "Export atlas corrections",
            os.path.join(os.path.expanduser("~"), "%s_corrections.zip" % set_name),
            "Zip (*.zip)")
        if not path:
            return "Export cancelled."
        try:
            E.export_corrections(self.plate_dir, path, self.version)
        except Exception as exc:                            # noqa: BLE001
            return "Not exported: %s" % exc
        return "Corrections saved to %s. Send this file so the app's own atlas gets the fixes." % path


class AtlasCuratorDialog(QDialog):
    """The Atlas curator in its own window."""

    def __init__(self, out_root, plate_dir, cfg, parent=None, version="", log=None):
        super().__init__(parent)
        self.setWindowTitle("Atlas editor")
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.log = log or (lambda _t: None)
        self.saved = 0
        self._closing = False
        page_path = E.build_page(plate_dir, cfg)
        self.server = LocalServer(out_root)
        self.view = QWebEngineView(self)
        self.view.setPage(CuratorPage(self.view.page().profile(), self.view, port=self.server.port))
        self.bridge = AtlasBridge(plate_dir, cfg, self, on_saved=self._saved, version=version)
        self.channel = QWebChannel(self.view.page())
        self.channel.registerObject("atlasbridge", self.bridge)
        self.view.page().setWebChannel(self.channel)
        self._insert_qwebchannel()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.view)
        rel = os.path.relpath(page_path, out_root)
        self.view.setUrl(self.server.url_for(rel))
        window_fit.fit(self, 1366, 800)

    def _insert_qwebchannel(self):
        from PySide6.QtCore import QFile, QIODevice
        f = QFile(":/qtwebchannel/qwebchannel.js")
        if not f.open(QIODevice.ReadOnly):
            return
        src = bytes(f.readAll()).decode("utf-8")
        f.close()
        sc = QWebEngineScript()
        sc.setName("atlas_qwebchannel")
        sc.setInjectionPoint(QWebEngineScript.DocumentCreation)
        sc.setWorldId(QWebEngineScript.MainWorld)
        sc.setSourceCode(src)
        self.view.page().scripts().insert(sc)

    def _saved(self, res):
        self.saved += res["changes"]
        self.log("atlas corrected: %d change(s), %d drawn-ROI outline(s) marked for a check; "
                 "backup %s" % (res["changes"], res["marked"], res["backup"]))

    def done(self, r):
        if self._closing:
            self.server.stop()
            return super().done(r)
        self.view.page().runJavaScript(
            "typeof atlasDirty === 'function' ? atlasDirty() : false", 0,
            lambda dirty, r=r: self._close_if(bool(dirty), r))
        return None

    def _close_if(self, dirty, r):
        if dirty and QMessageBox.question(
                self, "Unsaved atlas changes",
                "The atlas has changes that are not saved. Close and lose them?",
                QMessageBox.Discard | QMessageBox.Cancel) != QMessageBox.Discard:
            return
        self._closing = True
        self.done(r)

    def keyPressEvent(self, e):
        # Esc belongs to the page (it closes the name box, leaves a mode); a key the
        # page did not use comes back here and must not close the window.
        if e.key() == Qt.Key_Escape:
            e.accept()
            return
        super().keyPressEvent(e)

    def closeEvent(self, e):
        if self._closing:
            return super().closeEvent(e)
        e.ignore()
        self.done(QDialog.Rejected)


class UpdateAtlasDialog(QDialog):
    """Compare the study's copy with the shipped set and refresh it, after a backup."""

    def __init__(self, plate_dir, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Update atlas")
        self.plate_dir = plate_dir
        self.result_summary = None
        lay = QVBoxLayout(self)
        self.status, text, self.edited_plates = E.update_overview(plate_dir)
        msg = QLabel(text)
        msg.setWordWrap(True)
        msg.setTextFormat(Qt.RichText)
        lay.addWidget(msg)
        self.keep = QCheckBox("Keep my own corrections on the plates I changed "
                              "(%d plate(s))" % len(self.edited_plates))
        self.keep.setChecked(True)
        self.keep.setVisible(bool(self.edited_plates) and self.status in ("older", "edited"))
        lay.addWidget(self.keep)
        note = QLabel("A backup of the current copy is made first (atlas/_backups). "
                      "Plate pictures are never changed.")
        note.setWordWrap(True)
        note.setStyleSheet(QUIET)
        lay.addWidget(note)
        can = self.status in ("older", "edited")
        box = QDialogButtonBox(QDialogButtonBox.Cancel if can else QDialogButtonBox.Close)
        if can:
            self.update_btn = box.addButton("Update", QDialogButtonBox.AcceptRole)
        box.accepted.connect(self.run)
        box.rejected.connect(self.reject)
        lay.addWidget(box)
        self.setMinimumWidth(520)

    def run(self):
        keep = self.edited_plates if self.keep.isChecked() else ()
        try:
            self.result_summary = E.update_set(self.plate_dir, keep_mine=keep)
        except Exception as exc:                            # noqa: BLE001
            QMessageBox.warning(self, "Update atlas", "Not updated: %s" % exc)
            return
        self.accept()
