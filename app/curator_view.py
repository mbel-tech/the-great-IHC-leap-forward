"""Host the existing HTML curators inside the app window.

The curators are working tools with their own tested behaviour - guided mode,
autosave, undo, the numbered seed order. Nothing here reimplements any of that.
This is a frame around them, and it exists to solve exactly two problems that
appear the moment a page moves from a browser into an embedded view.

**Serve over http, never file://.** A `file://` page cannot read its own images
back: every local image taints the canvas, so `toBlob()` throws and `fetch()` is
refused. It also cannot reach the plate images at all, since they are referenced
as `../atlas/<set>/...`, above the page's own directory. Serving `out_root` as
the document root makes both go away and costs one thread.

*What this is NOT still working around.* An early version split the DAPI channel
with `getImageData`, whose SecurityError killed `drawSec` partway and left two
empty panels; that was fixed in the page itself, by compositing instead of
reading pixels back, and the curator has not called `getImageData` since. So
from disk the page is fully usable for landmarking, ROI placement, rotation, the
filters and all three CSV exports. The one capability that genuinely needs http
is the **Shotgun deck**, which has to read bitmaps back to build a .pptx - the
page checks `location.protocol` and disables the button with a reason rather
than failing at the click.

`scripts/serve_curators.py` is this same server without the app, for a browser
that wants the same terms.

**Catch the download.** Export builds a Blob and clicks an `<a download>`. A
browser saves it; QtWebEngine raises `downloadRequested` and, with nothing
attached, silently discards it. Export would appear to do nothing at all.
"""

import functools
import http.server
import json
import os
import re
import socketserver
import threading

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (
    QWebEngineDownloadRequest, QWebEnginePage, QWebEngineScript, QWebEngineProfile)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QFileDialog, QLabel, QMessageBox, QPushButton, QSizePolicy, QVBoxLayout, QHBoxLayout, QWidget)

import citations as CIT
import export_backup as EB
import state as ST
import theme as T
import icons as IC  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


@functools.lru_cache(maxsize=1)
def _tutorial_js():
    """The tutorial's hooks for the curator page (tutorial_curator.js beside this file)."""
    with open(os.path.join(HERE, "tutorial_curator.js"), encoding="utf-8") as fh:
        return fh.read()

# A curator export is named `<what>_DD.MM.YYYY_HH.MM.<ext>`. Matched strictly -
# a loose pattern would pull the date out of an ordinary filename and file it
# somewhere the operator never asked for.
_STAMP_RE = re.compile(r"_(\d{2}\.\d{2}\.\d{4}_\d{2}\.\d{2})(?:\.[A-Za-z0-9]+)?$")


#: The failing "key" a download that could not be written stands for (`_failing_keys`).
EXPORT_KEY = "(export)"


def _export_stamp(name):
    """The DD.MM.YYYY_HH.MM stamp a curator export carries, or None."""
    m = _STAMP_RE.search(name)
    return m.group(1) if m else None


def _export_root(out_root):
    """Where stamped exports are filed. `config.export_dir`, else out_root/exports.

    This used to find config.json by guessing its own location - beside the app
    from source, beside the executable when frozen - and ignored LS_CONFIG
    entirely. That was merely fragile while there was one config at a known
    path; with named studies it is wrong, because the active study is not
    beside the app at all. It asks ls_config now, which is the same answer 04l
    and 05a get, so the page and the handler that catches its downloads cannot
    disagree about where an export went.
    """
    try:
        import ls_config as LC
        return LC.export_dir()
    except BaseException:                                   # noqa: BLE001
        # A download must still land somewhere if config cannot be read at all.
        return os.path.join(out_root, "exports")


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    """Static files, without logging every tile request to the console."""

    def log_message(self, fmt, *args):
        pass


class LocalServer:
    """Serve out_root on an ephemeral loopback port for the lifetime of the app."""

    def __init__(self, root):
        self.root = root
        handler = functools.partial(_QuietHandler, directory=root)
        # Port 0 lets the OS pick, so two copies of the app do not collide.
        self._srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
        self._srv.daemon_threads = True
        self.port = self._srv.server_address[1]
        self._thread = threading.Thread(target=self._srv.serve_forever, daemon=True)
        self._thread.start()

    def url_for(self, rel):
        return QUrl(f"http://127.0.0.1:{self.port}/{rel.replace(os.sep, '/')}")

    def stop(self):
        try:
            self._srv.shutdown()
            self._srv.server_close()
        except Exception:                                   # noqa: BLE001
            pass


def outside(url, port=None):
    """True for a web link that leaves the app's own local server.

    Only http and https count: blob: and data: are the page's own exports
    (handled as downloads), about: and file: are not links anyone clicks."""
    if url.scheme() not in ("http", "https"):
        return False
    if url.host() in ("127.0.0.1", "localhost"):
        return port is not None and url.port() != port
    return True


class CuratorPage(QWebEnginePage):
    """The curator's page: a link that leaves it opens in the system browser.

    Left to QWebEnginePage's defaults, a plain link to doi.org would navigate
    the curator itself away - unsaved curation and all, and the save guard
    reads any navigation as a new page load - and a target="_blank" link would
    do nothing, as there is no window to open it in. Here an outside link is
    handed to citations.open_link (https only, the same allowlist as the (i)
    cards) and the page stays where it is.
    """

    def __init__(self, profile, parent=None, port=None):
        super().__init__(profile, parent)
        self.port = port
        #: Every outside URL handed on, for a test to read.
        self.opened = []
        self._popups = []

    def _open_outside(self, url):
        self.opened.append(url.toString())
        CIT.open_link(url)

    def acceptNavigationRequest(self, url, kind, is_main_frame):
        if (kind == QWebEnginePage.NavigationType.NavigationTypeLinkClicked
                and outside(url, self.port)):
            self._open_outside(url)
            return False
        return super().acceptNavigationRequest(url, kind, is_main_frame)

    def createWindow(self, _type):
        """target="_blank" and window.open: a throwaway page whose first URL goes
        to the system browser; it is never shown."""
        page = QWebEnginePage(self.profile(), self)
        self._popups.append(page)

        def go(url, p=page):
            if url.isEmpty():
                return
            if outside(url, self.port):
                self._open_outside(url)
            if p in self._popups:
                self._popups.remove(p)
            p.deleteLater()

        page.urlChanged.connect(go)
        return page


class CuratorView(QWidget):
    """One curator page, with a reload and a note of where exports land."""

    logged = Signal(str)
    #: The full path of each export that finished downloading.
    exported = Signal(str)
    #: The Done button was pressed.
    done_requested = Signal()
    #: "Share with the dataset" was pressed (the window asks before sending).
    share_requested = Signal()
    #: "ROI pictures (favourites)" was pressed.
    pictures_requested = Signal()
    #: "Apply cuts" was pressed: make the cuts and joins the Scissors asked for.
    cuts_requested = Signal()
    #: A curator key reached disk (its name), for the screen to follow.
    key_saved = Signal(str)
    #: A folder on this computer the exports were saved to, because the output
    #: folder could not be written. The window records it in the study.
    backup_chosen = Signal(str)

    def __init__(self, server, out_root, parent=None, project_source=None):
        super().__init__(parent)
        self.server = server
        self.out_root = out_root
        self.rel = None
        # `project_source` returns the open project, so curation is saved into the
        # project file rather than only into loose files.
        self.store = ST.CurationStore(out_root, project_source)
        # Outlives each Bridge refresh_seed makes: which page load may still save what.
        self.guard = ST.SaveGuard()

        self.view = QWebEngineView(self)
        # Outside links open in the system browser; the curator never navigates
        # away (CuratorPage). Same profile as the view's own page, so storage,
        # scripts and downloads are what they were.
        self.view.setPage(CuratorPage(self.view.page().profile(), self.view,
                                      port=getattr(server, "port", None)))
        self.title = QLabel("", self)
        self.title.setStyleSheet(f"{T.QUIET};padding:2px 6px")

        reload_btn = QPushButton("Reload", self)
        IC.decorate(reload_btn, "refresh")
        reload_btn.clicked.connect(self.view.reload)
        # No "Open in browser" here any more. It opened this page on the app's
        # local server, whose port changes every run, in a browser that does not
        # mirror its storage to disk - so work done there never reached the
        # curation files and was gone with the next port. Nothing depended on
        # it; serve_curators and "Bring in browser exports" are the browser route.
        # The page is one screen of controls above two canvases. Inside the app
        # window on a laptop it gets about 840 x 320 px, which its header alone
        # fills, so the canvases vanish and the last row of buttons is cut off.
        # Its own maximised window gives it the whole screen.
        self.window_btn = QPushButton("Own window", self)
        IC.decorate(self.window_btn, "open_in_new")
        self.window_btn.setCheckable(True)
        self.window_btn.setToolTip("Open the page in its own full-size window; "
                                   "close that window to put it back here")
        self.window_btn.toggled.connect(self._own_window)
        self._home = None
        # Shown only for a curator with a next phase (set_done). It sits in this
        # bar rather than on the screen around it so it moves with the page into
        # its own window.
        self.done_btn = QPushButton("", self)
        IC.decorate(self.done_btn, "task_alt")
        self.done_btn.setObjectName("curatorDone")
        T.mark(self.done_btn, kind="primary")
        self.done_btn.setVisible(False)
        self.done_btn.clicked.connect(self.done_requested.emit)
        # Only in a study that saves training examples (set_share). In the bar,
        # like Done, so it goes with the page into its own window.
        self.share_btn = QPushButton("Share with the dataset", self)
        IC.decorate(self.share_btn, "share")
        self.share_btn.setObjectName("curatorShare")
        self.share_btn.setVisible(False)
        self.share_btn.clicked.connect(self.share_requested.emit)
        # The ROI curator only (set_pictures). Draws the favourites of the
        # newest export with their ROIs outlined, for articles (stage 04u).
        self.pictures_btn = QPushButton("ROI pictures (favourites)", self)
        IC.decorate(self.pictures_btn, "photo_library")
        self.pictures_btn.setObjectName("curatorPictures")
        self.pictures_btn.setVisible(False)
        self.pictures_btn.setToolTip(
            "Draw the FAVOURITE sections only (marked f) with their ROIs outlined, at "
            "full scan resolution, for an article or poster. Uses your newest export: "
            "press Done: export first to include changes made since. What is drawn: "
            "Set up > ROI pictures for articles.")
        self.pictures_btn.clicked.connect(self.pictures_requested.emit)
        # The ROI curator only, and only while the page holds a cut or a join not
        # made yet (set_cuts). Runs 04y and the preparation stages after it.
        self.cuts_btn = QPushButton("Apply cuts", self)
        IC.decorate(self.cuts_btn, "content_cut")
        self.cuts_btn.setObjectName("curatorCuts")
        T.mark(self.cuts_btn, kind="primary")
        self.cuts_btn.setVisible(False)
        self.cuts_btn.setToolTip(
            "Cut the sections you drew a Scissors line on into two (and join back any "
            "you asked to), then make their pictures again so each half is a section "
            "of its own here. Takes a few minutes; the page reloads at the end.")
        self.cuts_btn.clicked.connect(self.cuts_requested.emit)

        # A curation save that failed. It stays up until a save succeeds, in this widget so it
        # goes with the page into its own window: the operator is looking at the page, not at
        # the log drawer, and every decision made while it shows is in the page only.
        self.save_warning = QLabel("", self)
        self.save_warning.setWordWrap(True)
        self.save_warning.setStyleSheet(
            f"background:{T.DANGER};color:#ffffff;font-weight:600;padding:6px 8px")
        self.save_warning.setVisible(False)
        # Beside the warning, only while saves to DISK fail (not for the page's own
        # storage, nor for a page set aside after an import): the exports would fail
        # the same way, so they go to a folder on this computer instead.
        self.backup_btn = QPushButton("Save exports on this computer…", self)
        IC.decorate(self.backup_btn, "download")
        self.backup_btn.setObjectName("curatorBackup")
        self.backup_btn.setToolTip(
            "Export the page's decisions to a folder on this computer instead of the "
            "output folder, which cannot be written now. The folder is recorded in the "
            "study, and \"Bring in browser exports\" imports from it.")
        self.backup_btn.setVisible(False)
        self.backup_btn.clicked.connect(self.save_elsewhere)
        # The folder chosen with it, for this study. While disk saves fail, every export
        # goes there; once they reach disk again exports go back to the usual place.
        self.backup_dir = None
        self._disk_failing = False
        self._disk_keys = set()             # keys in _failing_keys by a failed DISK write
        self._save_failing = False
        # Which keys are failing now. A save of ANOTHER key succeeding says nothing about
        # them - the 60 s snapshot reaching disk does not mean the curation does - so the
        # warning goes only when every failing key has saved again.
        self._failing_keys = set()
        self._quiet_disk_failed = set()     # quiet keys in _failing_keys by a failed disk write
        # Page loads already warned that they started from an older copy (one box each).
        self._stale_loads = set()

        bar = QHBoxLayout()
        # The title may shrink to nothing, and the buttons wrap onto a second
        # line on a narrow window (a laptop at 125 %): side by side they made
        # the window wider than the screen.
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.title.setMinimumWidth(0)
        bar.addWidget(self.title)
        from widgets import FlowLayout
        buttons = FlowLayout(right=True)
        for b in (self.cuts_btn, self.pictures_btn, self.share_btn, self.done_btn,
                  self.window_btn, reload_btn):
            buttons.addWidget(b)
        bar.addLayout(buttons, 1)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(bar)
        warn_row = QHBoxLayout()
        warn_row.setSpacing(6)
        warn_row.addWidget(self.save_warning, 1)
        warn_row.addWidget(self.backup_btn)
        lay.addLayout(warn_row)
        lay.addWidget(self.view, 1)

        prof = self.view.page().profile()
        prof.downloadRequested.connect(self._on_download)
        self._install_state_bridge()
        # The tutorial's pointer and answer-key outlines, put back after every load.
        self._tut_point = self._tut_key = ""
        self.view.loadFinished.connect(self._run_tutorial)

    # ---- the tutorial --------------------------------------------------------

    def point(self, selector, text):
        self._tut_point = f"tutorialPoint({json.dumps(selector)}, {json.dumps(text)});"
        self._run_tutorial()

    def clear_point(self):
        if self._tut_point:
            self._tut_point = ""
            self._run_tutorial("tutorialClear();")

    def show_key(self, uid, polys, frame=0):
        self._tut_key = (f"tutorialShowKey({json.dumps(uid)}, {json.dumps(polys)}, "
                         f"{json.dumps(frame or 0)});")
        self._run_tutorial()

    def clear_key(self):
        if self._tut_key:
            self._tut_key = ""
            self._run_tutorial("tutorialClearKey();")

    def _run_tutorial(self, extra=""):
        calls = (extra if isinstance(extra, str) else "") + self._tut_point + self._tut_key
        if calls:
            self.view.page().runJavaScript(_tutorial_js() + "\n" + calls)

    # ---- own window -------------------------------------------------------

    def _own_window(self, on):
        """Move this view into a maximised window of its own, or back home.

        The same widget moves, not a copy, so the page, its unsaved state and
        the bridge that saves it all stay as they are.
        """
        if on and self._home is None:
            parent = self.parentWidget()
            layout = parent.layout() if parent is not None else None
            if layout is None:
                self.window_btn.setChecked(False)
                return
            self._home = (layout, layout.indexOf(self))
            layout.removeWidget(self)
            self.setParent(None)
            self.setWindowTitle(self.title.text() or "Annotation")
            self.window_btn.setText("Back to the app")
            self.showMaximized()
        elif not on and self._home is not None:
            layout, index = self._home
            self._home = None
            self.hide()
            layout.insertWidget(index, self, 1)
            self.window_btn.setText("Own window")
            self.show()

    def closeEvent(self, e):
        # Closing the separate window puts the curator back rather than losing it.
        if self._home is not None:
            e.ignore()
            self.window_btn.setChecked(False)
            return
        super().closeEvent(e)

    def set_share(self, visible, reason=None):
        """Show "Share with the dataset"; greyed, with `reason` as its tooltip,
        when it cannot send now."""
        self.share_btn.setVisible(bool(visible))
        self.share_btn.setEnabled(reason is None)
        self.share_btn.setToolTip(reason or (
            "Send the training examples saved since the last share to the shared "
            "dataset. You are asked first; its owner reviews them before they are added."))

    def set_cuts(self, visible):
        """Show "Apply cuts" (the ROI curator, with a cut or join to make)."""
        self.cuts_btn.setVisible(bool(visible))

    def set_pictures(self, visible):
        """Show "ROI pictures (favourites)" (the ROI curator only)."""
        self.pictures_btn.setVisible(bool(visible))

    def set_done(self, label, tip=""):
        """Offer the Done button with this label, or hide it for an empty one."""
        self.done_btn.setText(label)
        self.done_btn.setToolTip(tip)
        self.done_btn.setVisible(bool(label))

    def put_back(self):
        """Return from its own window, if it is in one."""
        self.window_btn.setChecked(False)

    def run_export(self, on_started):
        """Press the page's own Export, so its usual files are written.

        `on_started(bool)` says whether the page had an Export to press: a page
        that is not built yet, or not loaded, has none.
        """
        self.view.page().runJavaScript(
            "typeof exportCsv === 'function' ? (exportCsv(), true) : false",
            0, lambda ok: on_started(bool(ok)))

    # ---- curation state ---------------------------------------------------

    def _install_state_bridge(self):
        """Seed the page's storage from disk, and mirror its writes back.

        The seeding script has to run at DocumentCreation - before the page's own
        script reads localStorage - or the curator starts empty and then
        overwrites the file with that emptiness on the first save.

        qwebchannel.js is Qt's own, loaded from the resource bundle rather than
        shipped as a copy, so it cannot drift from the QWebChannel on this side.
        """
        page = self.view.page()
        self.bridge = ST.Bridge(self.store, on_save=self._saved, on_error=self._save_failed,
                                guard=self.guard, on_aside=self._set_aside,
                                on_page_error=self._page_store_failed,
                                on_behind=self._reseed, on_stale=self._stale_page)
        # Whose curation a page loaded from this seed shows; `project_changed` needs it once
        # the store already answers with the next project.
        self.seeded_project = self.store._project()
        self.channel = QWebChannel(page)
        self.channel.registerObject("lsbridge", self.bridge)
        page.setWebChannel(self.channel)
        self._insert_seed_script()

    def _insert_seed_script(self):
        """(Re)insert the script every load of the page runs first: qwebchannel.js and the seed."""
        page = self.view.page()
        for sc in page.scripts().find("ls_state_bridge"):
            page.scripts().remove(sc)
        from PySide6.QtCore import QFile, QIODevice
        f = QFile(":/qtwebchannel/qwebchannel.js")
        qwc = ""
        if f.open(QIODevice.ReadOnly):
            qwc = bytes(f.readAll()).decode("utf-8")
            f.close()

        src = qwc + "\n" + ST.seed_script(self.store, self.guard)
        sc = QWebEngineScript()
        sc.setName("ls_state_bridge")
        sc.setInjectionPoint(QWebEngineScript.DocumentCreation)
        sc.setWorldId(QWebEngineScript.MainWorld)
        sc.setRunsOnSubFrames(False)
        sc.setSourceCode(src)
        page.scripts().insert(sc)

    def _reseed(self):
        """The file is ahead of the page's storage (`ST.SaveGuard.behind`), or caught up again.

        Only the script is rebuilt, not the bridge: the page on screen is still saving
        through this one. The next load - Reload, the page's own reload, any navigation -
        then starts from the file as it is now.
        """
        self._insert_seed_script()

    def _saved(self, key, n):
        self.logged.emit(f"saved   {key}  ({n/1024:.1f} KB)")
        self.key_saved.emit(key)
        self._failing_keys.discard(key)
        # A failed disk write of a key saved only when its own control is used (the
        # radius, the ROI choice, the added ROIs) would otherwise hold the warning up
        # until that control is used again, through any amount of curation that reaches
        # disk: a save that succeeds shows the disk is writable again.
        self._failing_keys -= self._quiet_disk_failed
        self._quiet_disk_failed.clear()
        # Exports keep going to this computer only while a DISK write is still failing
        # (a key whose disk save failed, or an export), not for the page's own storage.
        self._disk_keys &= self._failing_keys
        self._disk_failing = bool(self._disk_keys) or EXPORT_KEY in self._failing_keys
        self.backup_btn.setVisible(self._disk_failing and self.save_warning.isVisible())
        self._clear_if_saved("annotation saves are reaching disk again")

    def _clear_if_saved(self, line):
        """Take the warning down once nothing is failing any more."""
        if self._save_failing and not self._failing_keys:
            self._save_failing = False
            self._disk_failing = False
            self._disk_keys.clear()
            self.save_warning.setVisible(False)
            self.backup_btn.setVisible(False)
            self.logged.emit(line)

    def _page_store_failed(self, key, message):
        """The file has the save, the page's own storage does not: the same warning, said so."""
        self._save_failed(key, message, lead="Annotation is NOT SAVED in the annotation page's own "
                          "storage - the file on disk has it. ", disk=False)

    def _stale_page(self, load, key, message):
        """A load that started from an older copy than the file: its saves go aside.

        Its own lead and its own box - not the page-storage one, whose "the file on disk has
        it" is the opposite of true here - once per load, even inside a streak of failures,
        because this is the moment the operator must stop working on the page.
        """
        self.logged.emit(f"NOT SAVED  {message}")
        self._failing_keys.add(key)
        self._save_failing = True
        self.save_warning.setText("Annotation is NOT SAVED - this page's decisions are being set "
                                  "aside, not written to the file. " + message)
        self.save_warning.setVisible(True)
        self.backup_btn.setVisible(self._disk_failing)
        if load not in self._stale_loads:
            self._stale_loads.add(load)
            box = QMessageBox(QMessageBox.Warning, "Annotation not saved",
                              message + "\n\nThe warning above the page stays until a "
                              "save reaches the file again.", QMessageBox.Ok, self)
            box.setAttribute(Qt.WA_DeleteOnClose)
            box.open()

    def _save_failed(self, key, message, lead="Annotation is NOT being saved to disk - "
                     "decisions made now are in this page only. ", disk=True):
        """Show a failed save now, and keep showing it until one succeeds.

        The strip and the log line repeat for every failure; the message box comes once per
        run of failures, since the curators save on every click and a box per click would
        stop the work the operator is trying to save.
        """
        self.logged.emit(f"NOT SAVED  {message}")
        self._failing_keys.add(key)
        if key in ST.QUIET_KEYS:
            self._quiet_disk_failed.add(key)
        if disk:
            self._disk_keys.add(key)
            self._disk_failing = True
        self.save_warning.setText(lead + message + self._backup_words())
        self.save_warning.setVisible(True)
        self.backup_btn.setVisible(self._disk_failing)
        if not self._save_failing:
            self._save_failing = True
            box = QMessageBox(QMessageBox.Warning, "Annotation not saved",
                              message + "\n\nThe warning above the page stays until a "
                              "save succeeds. Fix the cause, then make any decision to "
                              "save again.", QMessageBox.Ok, self)
            box.setAttribute(Qt.WA_DeleteOnClose)
            # Not exec(): a modal loop inside the page's save call would stall the page.
            box.open()

    # ---- exports to a folder on this computer ------------------------------

    def _backup_words(self):
        if self.backup_dir and self._disk_failing:
            return f" Exports go to {self.backup_dir} until saves reach disk again."
        return ""

    def _study_name(self):
        try:
            project = self.store._project()
            cfg = getattr(project, "cfg", None) or {}
            return (cfg.get("study") or {}).get("name") or os.path.basename(self.out_root)
        except Exception:                                   # noqa: BLE001
            return os.path.basename(self.out_root or "") or "study"

    def _choose_folder(self, suggested):
        """Ask for the folder, starting at `suggested` (a seam: the tests answer it)."""
        return QFileDialog.getExistingDirectory(
            self, "Save the page's exports on this computer", suggested)

    def _confirm(self, title, text):
        """Yes or no (a seam: the tests answer it)."""
        return QMessageBox.question(self, title, text) == QMessageBox.Yes

    def save_elsewhere(self):
        """Export to a folder on this computer, and record it. True when an export started.

        Offered beside the red warning while saves to disk fail. The folder offered is
        on the computer's own disk (EB.suggest), not on the drive the output folder is
        on, which is the likely reason the saves fail.
        """
        try:
            import ls_config as LC
            home = LC.app_home()
        except Exception:                                   # noqa: BLE001
            home = None
        try:
            import ls_curation
            token = ls_curation.study_token(self.out_root)
        except Exception:                                   # noqa: BLE001
            token = None
        suggested = self._recorded_backup() or EB.suggest(self.out_root, self._study_name(),
                                                  app_home=home, token=token)
        made = not os.path.isdir(suggested)
        try:
            os.makedirs(suggested, exist_ok=True)
        except OSError:
            made = False
        folder = self._choose_folder(suggested)
        if made and os.path.normcase(os.path.abspath(folder or "")) != \
                os.path.normcase(os.path.abspath(suggested)):
            try:
                os.rmdir(suggested)       # offered, not taken, and still empty
            except OSError:
                pass
        if not folder:
            return False
        folder = os.path.abspath(folder)
        why = EB.writable(folder)
        if why:
            QMessageBox.warning(self, "Cannot save there",
                                f"{folder} cannot be written ({why}). Choose another folder.")
            return False
        if EB.on_outputs_drive(folder, self.out_root) and not self._confirm(
                "Same drive as the output folder",
                f"{folder} is on the same drive as the output folder, which is failing to "
                "save. A folder on this computer's own disk (Documents) is safer. Use it "
                "anyway?"):
            return False
        self.backup_dir = folder
        self.logged.emit(f"annotation exports go to {folder} while the output folder cannot "
                         "be written; \"Bring in browser exports\" imports them from there")
        self.backup_chosen.emit(folder)
        if self.save_warning.isVisible() and self._disk_failing:
            text = self.save_warning.text()
            cut = text.find(" Exports go to ")
            self.save_warning.setText((text if cut < 0 else text[:cut]) + self._backup_words())
        self.run_export(lambda ok: ok or self.logged.emit(
            "could not export: the annotation page is not loaded - press Export in it once "
            "it is"))
        return True

    def _recorded_backup(self):
        """The folder chosen now, else the one recorded for this study, else None."""
        if self.backup_dir:
            return self.backup_dir
        try:
            import ls_config as LC
            return LC.backup_dir()
        except BaseException:                               # noqa: BLE001
            return None

    def export_target(self, name):
        """The folder a download called `name` is saved into, and whether it is the backup.

        A stamped export goes to its own folder under export_dir; anything else
        beside the page. While saves to disk fail and a folder on this computer
        was chosen, a stamped export goes under that instead. If the usual
        folder cannot be made, the recorded backup folder takes it, so the
        export is not lost with nothing said.
        """
        stamp = _export_stamp(name)
        if stamp:
            normal = os.path.join(_export_root(self.out_root), stamp)
            if self.backup_dir and self._disk_failing:
                return os.path.join(self.backup_dir, stamp), True
        else:
            normal = os.path.join(self.out_root, os.path.dirname(self.rel or "reformatted/"))
        try:
            os.makedirs(normal, exist_ok=True)
            return normal, False
        except OSError as exc:
            backup = self._recorded_backup() if stamp else None
            if not backup:
                raise
            self.logged.emit(f"cannot write {normal} ({exc.strerror or exc}) - "
                             f"saving {name} to {backup} instead")
            return os.path.join(backup, stamp), True

    def refresh_seed(self):
        """Rebuild the injected script so a later import is picked up on reload."""
        page = self.view.page()
        for sc in page.scripts().find("ls_state_bridge"):
            page.scripts().remove(sc)
        self._install_state_bridge()

    def _set_aside(self, key, path):
        self.logged.emit(f"not saved over the import: {key} from the page open before it, "
                         f"kept in {path}")

    def hold(self, keys):
        """Keep the page's saves of `keys` back while an import that runs as a stage writes them.

        Otherwise a save landing after 04q wrote its file would quietly put the old state
        back. They wait in memory: `release` if the import wrote nothing, `curation_replaced`
        if it did.
        """
        self.guard.holding = set(keys)

    def release(self):
        """The import wrote nothing: what was held back is saved after all."""
        held, self.guard.held, self.guard.holding = self.guard.held, {}, set()
        for key, text in held.items():
            self.bridge.save(key, text)

    def curation_replaced(self, keys, aside=None):
        """The store holds an import of `keys` now: show it, and keep the open page off it.

        The page on screen predates the import and would save its old state straight back
        over it (see `ST.SaveGuard`). So it is retired - anything it still sends for these
        keys, and anything held back during the import, is kept under `aside` instead - and
        reloaded with the import seeded over its localStorage.
        """
        keys = [k for k in keys if k in ST.KEYS]
        if not keys:
            return
        self.guard.replaced(keys, aside)
        held, self.guard.held, self.guard.holding = self.guard.held, {}, set()
        for key, text in held.items():
            if key in keys:
                try:
                    self._set_aside(key, self.store.set_aside(self.guard.aside, key, text))
                except Exception as e:                      # noqa: BLE001
                    # It is in the page still, but the page is about to be reloaded.
                    self._save_failed(key, ST.save_error_text(self.store, key, e))
            else:
                self.bridge.save(key, text)
        self.refresh_seed()
        if self.rel:
            self.show_page(self.rel, self.title.text())

    def project_changed(self):
        """Another project is open now: keep the page that shows the old one out of it.

        Called before anything is rebased, while out_root and `seeded_project` are still the
        old project's. That page holds the old curation in memory and in localStorage and
        saves it again - on every decision, every 60 s, on unload - and the store already
        answers with the new project, so each save would land there. So its loads are retired
        to a store of their own, the old project's (see `ST.SaveGuard.retired`), and the next
        load is seeded with the new project's curation over the old, every key.
        """
        project = self.seeded_project
        self.guard.retired[self.guard.gen] = ST.CurationStore(self.out_root, lambda: project)
        self.guard.replaced(ST.KEYS)

    # ---- downloads --------------------------------------------------------

    def _on_download(self, item: QWebEngineDownloadRequest):
        """Send Export to where it belongs, and say where it went.

        Accepting without a directory would drop the file in the profile's
        default download path, which is not anywhere the pipeline reads. The
        page's own folder is where its consumers look: the ROI curator's three
        CSVs in reformatted/, the plate reframer's plate_boxes.csv in atlas/.

        A name ending in a `DD.MM.YYYY_HH.MM` stamp is one export of a set that
        belongs together, and it goes into a folder of that name under
        `config.export_dir` instead. QtWebEngine has no File System Access API,
        so the page cannot make that folder itself in here - it puts the stamp
        in the name and this rebuilds the folder from it, which is what gets the
        app and a browser to the same layout.
        """
        name = item.downloadFileName() or "export.csv"
        try:
            target, backup = self.export_target(name)
            os.makedirs(target, exist_ok=True)
        except OSError as exc:
            item.cancel()
            # Held up until an export completes: a curation save reaching disk says
            # nothing about the exports folder, which can be elsewhere.
            stamped = bool(_export_stamp(name))
            self._failing_keys.add(EXPORT_KEY)
            self._save_failing = True
            self._disk_failing = self._disk_failing or stamped
            self.logged.emit(f"export of {name} NOT SAVED: {exc.strerror or exc}"
                             + (". Use \"Save exports on this computer\" above the page."
                                if stamped else ""))
            self.save_warning.setText(f"Export NOT SAVED - {name} could not be written "
                                      f"({exc.strerror or exc})."
                                      + (" Save the exports on this computer instead."
                                         if stamped else ""))
            self.save_warning.setVisible(True)
            self.backup_btn.setVisible(self._disk_failing)
            return
        item.setDownloadDirectory(target)
        item.setDownloadFileName(name)
        item.accept()

        def finished():
            # isFinishedChanged also fires for a cancelled or failed download,
            # and "exported" would then name a file that is not there.
            done = QWebEngineDownloadRequest.DownloadState.DownloadCompleted
            if item.state() == done:
                if EXPORT_KEY in self._failing_keys:
                    self._failing_keys.discard(EXPORT_KEY)
                    self._clear_if_saved("exports are reaching disk again")
                self.logged.emit(f"exported  {os.path.join(target, name)}"
                                 + ("  (backup folder on this computer)" if backup else ""))
                self.exported.emit(os.path.join(target, name))
            else:
                self.logged.emit(f"export of {name} did not complete ({item.state().name})")
        item.isFinishedChanged.connect(finished)

    def rebase(self, server, out_root):
        """Point at a different out_root after Settings changed it."""
        self.server = server
        self.out_root = out_root
        self.backup_dir = None              # another study's folder is not this one's
        self.store.dir = os.path.join(out_root, "curation")
        self.store.out_root = out_root
        self.refresh_seed()
        if self.rel:
            self.show_page(self.rel, self.title.text())

    # ---- loading ----------------------------------------------------------

    def show_page(self, rel, label=""):
        self.rel = rel
        self.title.setText(label or rel)
        path = os.path.join(self.out_root, rel)
        if not os.path.exists(path):
            self.view.setHtml(
                f"<body style='background:{T.BG};color:{T.TEXT};font:14px system-ui;"
                "padding:24px'><h2>Not built yet</h2>"
                f"<p><code>{rel}</code> does not exist. Run the stage that "
                "generates it, then reload.</p></body>")
            return
        self.view.setUrl(self.server.url_for(rel))
