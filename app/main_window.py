"""The application shell: a step bar down the left, one screen at a time on the right.

Deliberately a thin frame. What the pipeline is lives in `stages.py`; how it is
laid out for the operator, and explained, lives in `workflow.py`; running one
stage lives in `runner.py`; the screens themselves in `screens.py`. This file
decides what is on screen, and runs the queue of stages the screens ask for.

The previous layout - every stage in one list, in the order of the methods
figure - is still here as View > All stages.
"""

import json
import os
import time

from PySide6.QtCore import QObject, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidgetItem, QMainWindow,
    QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QStackedWidget, QSystemTrayIcon,
    QTextBrowser, QVBoxLayout, QWidget)

import citations as CIT
import ls_citations as LCIT
import ls_project as LP
import progress as PR
import stages as S
import state as ST
import theme as T
import workflow as W
from crash_log import crash_log_path
from curator_view import CuratorView, LocalServer
from import_slides import ImportScreen
from project_session import ProjectSession, now_iso, resolve_copy
from runner import Runner
import run_marker as RM
from study_picker import reveal
import updates as UP
from update_ui import Updater
from screens import CurateScreen, HomeScreen, SetupScreen, StageListScreen
from widgets import COLOUR, QUIET, ScreenHeader, StepList, UnblindDialog
import window_fit  # noqa: E402
import icons as IC  # noqa: E402

#: The step list's icons (the owner's picks; Project's house sits in its circle).
STEP_ICONS = {"home": "home", "setup": "tune", "prepare": "conveyor_belt",
              "curate": "draw", "measure": "straighten", "results": "bar_chart"}
ADVANCED_ICONS = {"all": "list_alt", "instrument": "biotech"}


def _badge(i):
    """The step's number; Project has its house icon instead (the old ⌂ without the font)."""
    return str(i) if i else ("" if IC.ready() else "\u2302")


# The project's own pages, by the same repository name the updater checks for
# releases. The guide is read from docs/ beside the code when it is there (a
# source checkout); an installed copy ships app/ and scripts/ but not docs/, so
# it opens the copy on GitHub instead.
GUIDE_URL = f"https://github.com/{UP.REPO_SLUG}/blob/main/docs/guides/user-guide.md"
WIKI_URL = f"https://github.com/{UP.REPO_SLUG}/wiki"


def _curation_outputs(stage):
    """The curation keys a stage writes (`curation/<key>.json` in its outputs): 04q's import."""
    # Some outputs are path objects (stages.Art) rather than strings; none of those is curation.
    return [os.path.splitext(os.path.basename(o))[0] for o in (stage.outputs or [])
            if isinstance(o, str) and o.replace("\\", "/").startswith("curation/")
            and o.endswith(".json")]


class _Job(QObject):
    """Runs one stage off the GUI thread."""
    line = Signal(str)
    finished = Signal(object)

    def __init__(self, runner, stage):
        super().__init__()
        self.runner, self.stage = runner, stage

    def run(self):
        res = self.runner.run(self.stage, on_line=self.line.emit)
        self.finished.emit(res)


class ActivityDrawer(QFrame):
    """The strip along the bottom: what is running, its last line, and the full log."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("drawer")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 4, 10, 4)
        # A slides drive that has been gone for a while (show_drive_lost).
        self.banner = QLabel("")
        self.banner.setObjectName("driveBanner")
        self.banner.setAccessibleName("Drive disconnected")
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet(
            f"background:{T.WARN_BG}; color:{T.WARN}; border:1px solid {T.WARN_LINE};"
            " border-radius:6px; padding:6px 8px; font-weight:600;")
        self.banner.setVisible(False)
        lay.addWidget(self.banner)
        # The Stop button as it was before a drop turned it into "Stop now":
        # (text, visible); None while no drop is flagged.
        self._stop_saved = None
        top = QHBoxLayout()
        self.state = QLabel("Idle")
        f = self.state.font()
        f.setBold(True)
        self.state.setFont(f)
        top.addWidget(self.state)
        self.last = QLabel("")
        self.last.setStyleSheet(QUIET)
        self.last.setMinimumWidth(100)
        top.addWidget(self.last, 1)
        # How far the running stage has got. Busy (sliding) until the stage
        # prints a count, then filled; see progress.py for what counts.
        self.bar = QProgressBar()
        self.bar.setObjectName("drawerProgress")
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(220)
        self.bar.setVisible(False)
        top.addWidget(self.bar)
        self.count = QLabel("")
        self.count.setStyleSheet(QUIET)
        self.count.setVisible(False)
        top.addWidget(self.count)
        self.time_left = PR.TimeLeft()
        self.stop_btn = QPushButton("Stop after this stage")
        IC.decorate(self.stop_btn, "stop_circle")
        self.stop_btn.setVisible(False)
        top.addWidget(self.stop_btn)
        # Stop the running stage itself, at its next safe point: before its
        # next slide, or its workers between sections. Nothing is killed and
        # what is finished is kept, so running it again carries on.
        self.stop_now_btn = QPushButton("Stop now")
        IC.decorate(self.stop_now_btn, "stop_circle")
        self.stop_now_btn.setToolTip(
            "Stop this stage at the next safe point (after the slide or section it is "
            "working on). What is finished is kept: run it again to carry on from there.")
        self.stop_now_btn.setVisible(False)
        top.addWidget(self.stop_now_btn)
        self.toggle = QPushButton("Show log")
        IC.decorate(self.toggle, "receipt_long")
        self.toggle.setCheckable(True)
        self.toggle.toggled.connect(self._toggle)
        top.addWidget(self.toggle)
        lay.addLayout(top)
        self.log = QPlainTextEdit()
        self.log.setObjectName("log")
        self.log.setReadOnly(True)
        self.log.setFont(T.font(12, mono=True))
        self.log.setMaximumBlockCount(20000)
        self.log.setMinimumHeight(180)
        self.log.setVisible(False)
        lay.addWidget(self.log)

    def _toggle(self, on):
        self.log.setVisible(on)
        self.toggle.setText("Hide log" if on else "Show log")

    # Monotonic, so a clock change during an hours-long detection does not
    # throw the estimate; a test swaps it for its own.
    clock = staticmethod(time.monotonic)

    def start_progress(self):
        """A stage has started: a busy bar until it reports a count."""
        self.bar.setRange(0, 0)
        self.bar.setVisible(True)
        self.count.setText("")
        self.count.setVisible(False)
        self.time_left = PR.TimeLeft()

    def show_progress(self, p):
        """Fill the bar; the words say the count and, once it can be told, the time left."""
        self.bar.setRange(0, p.total)
        self.bar.setValue(p.done)
        left = PR.left_words(self.time_left.update(p.done, p.total, self.clock()))
        self.count.setText(PR.words(p) + (f", {left}" if left else ""))
        self.count.setVisible(True)

    def stop_progress(self):
        self.bar.setVisible(False)
        self.count.setVisible(False)

    def drive_flagged(self):
        return self._stop_saved is not None

    def show_drive_lost(self, folder, label):
        """The amber banner, and Stop offered as "Stop now" while it is up."""
        self.banner.setText(PR.drive_lost_words(folder, label))
        self.banner.setVisible(True)
        if self._stop_saved is None:
            self._stop_saved = (self.stop_btn.text(), self.stop_btn.isVisibleTo(self),
                                self.stop_now_btn.isVisibleTo(self))
        # One Stop now on screen: during a drop it is the one that ends the wait.
        self.stop_now_btn.setVisible(False)
        self.stop_btn.setText("Stop now")
        self.stop_btn.setVisible(True)
        self.stop_btn.setEnabled(True)

    def clear_drive(self):
        """Take the banner down and put Stop back as it was. A no-op with none up."""
        self.banner.setVisible(False)
        if self._stop_saved is None:
            return
        text, visible, now_visible = self._stop_saved
        self._stop_saved = None
        self.stop_btn.setText(text)
        self.stop_btn.setVisible(visible)
        self.stop_now_btn.setVisible(now_visible)

    def append(self, text):
        self.log.appendPlainText(text)
        tail = (text or "").strip().splitlines()
        if tail:
            self.last.setText(tail[-1][:160])


class MainWindow(QMainWindow):
    # For the tutorial: a stage ended (id, ok), and a different study was opened.
    stage_finished = Signal(str, bool)
    study_opened = Signal(str)

    def __init__(self, repo_root, scripts_dir=None, config_path=None):
        super().__init__()
        self.repo_root = repo_root
        # Whichever study the picker settled on. Falls back to the module's
        # own resolution so the window can still be opened directly in a test.
        import ls_config as LC
        self.config_path = os.path.abspath(config_path or LC.resolve_path())
        # Frozen, the stages ship inside the bundle while config.json sits beside
        # the executable, so the two roots are not the same folder.
        self.scripts_dir = scripts_dir or os.path.join(repo_root, "scripts")
        self.runner = Runner(self.scripts_dir, self.config_path)
        # The open project: the study config plus the app's record of working on it.
        # Held in memory; stages read the saved file, so a run saves it first.
        project = LP.Project.open(self.config_path)
        # Before anything is rooted at out_root: a copied study folder must not
        # go on writing into the folder it was copied from without a word.
        resolve_copy(project, self)
        self.session = ProjectSession(project, self)
        self.session.log.connect(self._log)
        self.session.idle_for = self._idle_for     # Save As / a moved out_root wait for a running stage
        self._pending_log = []
        for key, _old, new in self.session.project.reanchored:
            self._pending_log.append(
                f"paths updated for this location: {key} -> {new} (File > Save to keep)")
        self.session.changed.connect(self._update_title)
        self.session.opened.connect(self._project_opened)
        # Read again after a conflict: the screens and the curator follow it as for a replaced file.
        self.session.reloaded.connect(lambda p: self._project_opened(p, again=True))
        self.session.saved.connect(self._project_saved)
        self.out_root = self._config()["out_root"]
        line = self.session.sync_curation(self)
        if line:
            self._pending_log.append(f"annotation: {line}")
        self.server = LocalServer(self.out_root)
        self._thread = None
        self._running = {}          # stage id -> running / queued / failed, this session
        self._queue = []
        self._queue_total = 0
        self._shortfalls = []
        self._stop_requested = False
        # Stop now pressed for the running stage (see _stop_now_safe).
        self._stopped_now = False
        # Set when the window was asked to close mid-run: it closes once the
        # running stage has finished, never while its thread is still writing.
        self._close_when_idle = False
        # A dropped slides drive: flagged (banner, notification, Stop now) once
        # it has been gone for _drive.after seconds; see _drive_line.
        self._drive = PR.DriveFlag()
        # The note in the output folder that a step runs here (run_marker), kept fresh.
        self._busy_timer = QTimer(self)
        self._busy_timer.setInterval(RM.HEARTBEAT * 1000)
        self._busy_timer.timeout.connect(self._busy_beat)
        self._drive_timer = QTimer(self)
        self._drive_timer.setSingleShot(True)
        self._drive_timer.timeout.connect(self._drive_due)
        self._tray = None               # made on the first notification
        self.tutorial = None            # the TutorialController while the tutorial runs

        # Most of whatever screen it opens on: a small laptop and a large
        # monitor both get a window that fits, and it stays resizable.
        window_fit.fill(self, 0.88)
        # ---- the screens ----------------------------------------------------
        self.curator = CuratorView(self.server, self.out_root,
                                   project_source=lambda: self.session.project)
        self.curator.logged.connect(self._log)
        self.curator.backup_chosen.connect(self._record_backup_dir)
        self.importer = ImportScreen(self.session, self.runner)
        self.importer.logged.connect(self._log)
        self.importer.imported.connect(self.refresh)

        self.home = HomeScreen()
        self.home.goto.connect(self.goto)
        self.home.action.connect(self._home_action)
        self.setup = SetupScreen(self.repo_root, self.importer, self.session)
        self.setup.applied.connect(self.refresh)
        self.setup.logged.connect(self._log)
        self.setup.options_changed.connect(self._options_changed)
        self.curate = CurateScreen(self.curator)
        self.lists = {sid: StageListScreen(W.SCREENS[sid])
                      for sid in ("prepare", "measure", "results", "instrument", "all")}

        self.stack = QStackedWidget()
        self.pages = {"home": self.home, "setup": self.setup, "curate": self.curate}
        self.pages.update(self.lists)
        for sid in ("home", "setup", "prepare", "curate", "measure", "results",
                    "instrument", "all"):
            self.stack.addWidget(self.pages[sid])
        for scr in [self.curate] + list(self.lists.values()):
            scr.run_requested.connect(self.run_stages)
            scr.busy = lambda: self._thread is not None
            scr.options_changed.connect(self._options_changed)
            scr.goto.connect(self.goto)
        for scr in self.lists.values():
            scr.open_requested.connect(self.open_curator)
        self.lists["results"].cut_k_applied.connect(self._cut_k_applied)

        # ---- the step list ---------------------------------------------------
        # The six steps, then the two screens most people never need under
        # Advanced at the foot. Between 236 and 280 px: narrower and the
        # descriptions wrap to three lines, wider and the screens lose room.
        self.nav = StepList()
        for i, scr in enumerate(W.STEPS):
            it = QListWidgetItem(scr.title)
            it.setData(Qt.UserRole, scr.sid)
            self.nav.addItem(it)
            self.nav.set_step(i, title=scr.title, badge=_badge(i),
                              icon=STEP_ICONS.get(scr.sid, ""),
                              sub=scr.subtitle)
        self.nav.currentItemChanged.connect(self._nav_changed)
        steps = QFrame()
        steps.setObjectName("stepColumn")
        steps.setMinimumWidth(236)
        steps.setMaximumWidth(280)
        sl = QVBoxLayout(steps)
        sl.setContentsMargins(0, 8, 0, 10)
        sl.setSpacing(2)
        sl.addWidget(self.nav, 1)
        adv = QLabel("ADVANCED")
        adv.setObjectName("groupLabel")
        adv.setContentsMargins(16, 6, 0, 2)
        sl.addWidget(adv)
        self.advanced = {}
        for sid, label in (("all", "All stages"), ("instrument", "Instrument")):
            b = QPushButton(label)
            b.setObjectName("advButton")
            b.setCheckable(True)
            IC.decorate(b, ADVANCED_ICONS[sid])
            b.setToolTip(W.SCREENS[sid].intro)
            b.clicked.connect(lambda _=False, s=sid: self.goto(s))
            box = QHBoxLayout()
            box.setContentsMargins(6, 0, 6, 0)
            box.addWidget(b)
            sl.addLayout(box)
            self.advanced[sid] = b

        # ---- the activity drawer -------------------------------------------
        self.drawer = ActivityDrawer()
        self.drawer.stop_btn.clicked.connect(self._stop_clicked)
        self.drawer.stop_now_btn.clicked.connect(self._stop_now_safe)
        self.log = self.drawer.log

        body = QWidget()
        hb = QHBoxLayout(body)
        hb.setContentsMargins(0, 0, 0, 0)
        hb.setSpacing(0)
        hb.addWidget(steps)
        hb.addWidget(self.stack, 1)
        # Help menu, the "a new version is ready" bar and the check behind them.
        self.updater = Updater(self, UP.install_root())
        central = QWidget()
        vb = QVBoxLayout(central)
        vb.setContentsMargins(0, 0, 0, 0)
        vb.setSpacing(0)
        vb.addWidget(self.updater.banner)
        vb.addWidget(body, 1)
        vb.addWidget(self.drawer)
        self.setCentralWidget(central)

        self._build_status_bar()
        self._build_menu()
        self._update_title()
        self.nav.setCurrentRow(0)
        self.refresh()
        for line in self._pending_log:
            self._log(line)
        self._log(f"repo    {repo_root}")
        self._log(f"out     {self.out_root}")
        self._log(f"serving {self.out_root} on 127.0.0.1:{self.server.port}")
        # Written every start so it tracks the key list, and so it is sitting
        # next to the curators when someone needs it rather than being something
        # they have to be told to generate.
        try:
            ST.write_export_page(self.out_root)
        except OSError as e:
            self._log(f"could not write the state export page: {e}")
        held = ST.CurationStore(self.out_root, lambda: self.session.project).all_present()
        self._log("annotation state on disk: " + (", ".join(held) if held else "none yet"))
        # The study the app starts on never goes through _project_opened, so it is
        # asked the Shotgun question from here (see SetupScreen.offer_shotgun).
        QTimer.singleShot(0, self._offer_shotgun)

    # ---- status bar -------------------------------------------------------

    def _build_status_bar(self):
        """Study on the left, what is running in the middle, outputs on the right."""
        bar = self.statusBar()
        self.sb_study = QLabel("")
        self.sb_state = QLabel("Idle")
        self.sb_state.setAlignment(Qt.AlignCenter)
        self.sb_out = QLabel("")
        self.sb_out.setFont(T.font(12, mono=True))
        self.sb_out.setTextInteractionFlags(Qt.TextSelectableByMouse)
        for w in (self.sb_study, self.sb_state, self.sb_out):
            w.setContentsMargins(8, 0, 8, 0)
        bar.addWidget(self.sb_study)
        bar.addWidget(self.sb_state, 1)
        bar.addPermanentWidget(self.sb_out)
        self._set_run_state("Idle")

    def _set_run_state(self, text, state=None):
        """The status bar's middle: Idle in grey, or what runs in the running colour."""
        if not hasattr(self, "sb_state"):
            return
        self.sb_state.setText(text)
        self.sb_state.setStyleSheet(f"color:{COLOUR[state]}" if state else QUIET)

    # ---- menus ------------------------------------------------------------

    def _build_menu(self):
        """Kept on self deliberately.

        addMenu returns a QMenu that Python owns; without a reference here the
        wrapper is collected and the underlying C++ menu goes with it, so the
        menu bar ends up holding a deleted object. Same for the actions.
        """
        self._build_file_menu()
        self._actions = []

        self._view_menu = self.menuBar().addMenu("&View")
        for i, scr in enumerate(W.STEPS):
            act = self._view_menu.addAction(scr.title)
            act.setShortcut(QKeySequence(f"Ctrl+{i + 1}"))
            act.triggered.connect(lambda _=False, s=scr.sid: self.goto(s))
            self._actions.append(act)
        self._view_menu.addSeparator()
        act = self._view_menu.addAction("All stages")
        act.setToolTip("Every stage in one list, in the order of the methods figure")
        act.triggered.connect(lambda: self.goto("all"))
        self._actions.append(act)
        # The paragraph under each screen's title, folded away by default to
        # leave room for the work; its (i) always has it.
        act = self._view_menu.addAction("Screen introductions")
        act.setCheckable(True)
        act.setChecked(ScreenHeader.intros_on())
        act.setToolTip("Show the paragraph on what each screen is for under its title")
        act.toggled.connect(ScreenHeader.show_intros)
        self._actions.append(act)
        act = self._view_menu.addAction("Refresh status")
        act.setShortcut(QKeySequence("F5"))
        act.triggered.connect(self.refresh)
        self._actions.append(act)

        self._tools_menu = self.menuBar().addMenu("&Tools")
        for label, slot in (("Instrument", lambda: self.goto("instrument")),
                            ("All settings…", self._settings),
                            ("Switch study…", self._studies)):
            act = self._tools_menu.addAction(label)
            act.triggered.connect(slot)
            self._actions.append(act)
        self._migrate_menu = self._tools_menu.addMenu("Migrate browser annotations")
        for label, slot in (("Import ROI annotations…", self._import_state),
                            ("Where is my annotation state?", self._explain_state)):
            act = self._migrate_menu.addAction(label)
            act.triggered.connect(slot)
            self._actions.append(act)
        self._build_help_menu()
        # A guide: link in an (i) card opens the guide here, at its section.
        CIT.GUIDE_OPENER = self.open_guide_at

    def _build_help_menu(self):
        """Help: where to read more, where the logs are, and the slide check.

        The updater owns the menu (Check for updates, Undo, About); these go
        above its entries. The CZI self-test is the Prepare stage itself, run
        exactly as its own Run button runs it, so there is no second copy of it.
        """
        menu = self.updater.build_menu(self.menuBar())
        first = self.updater.check_action
        for label, tip, slot in (
                ("Tutorial…", "Learn the app on a small demo study, step by step",
                 self.start_tutorial),
                ("User guide", "The complete guide to every screen and stage", self._open_guide),
                ("Wiki", "Short, question-led pages on GitHub", self._open_wiki),
                ("References", "The published methods behind each step and setting, "
                 "with their DOIs", self._show_references),
                (None, None, None),
                ("Show the activity log", "What every stage printed, this session",
                 self._show_log),
                ("Open the log folder", "Where the crash log is written if the app stops",
                 self._open_log_folder),
                ("Problem reports…", "Reports of crashes and errors kept on this computer: "
                 "look at them, send one to the maintainer or save it to a file",
                 self.show_problem_reports),
                ("Send a problem report…", "Tell the maintainer about a problem in your own "
                 "words, with this computer's facts (no study data)", self.new_problem_report),
                ("Run the CZI self-test", "Stage 00d: checks the slide files for faults "
                 "that would make every measurement wrong", self._run_selftest),
                (None, None, None)):
            if label is None:
                menu.insertSeparator(first)
                continue
            act = QAction(label, menu)
            act.setToolTip(tip)
            act.triggered.connect(slot)
            menu.insertAction(first, act)
            self._actions.append(act)
        menu.setToolTipsVisible(True)

    def _open_guide(self):
        """The user guide beside the code, rendered here; else the online copy."""
        self.open_guide_at("user-guide.md")

    def open_guide_at(self, name, anchor=""):
        """docs/guides/<name> beside the code, rendered here and scrolled to the
        heading `anchor` names; else the online copy at that anchor."""
        path = os.path.join(self.repo_root, "docs", "guides", name)
        if not os.path.isfile(path):
            QDesktopServices.openUrl(QUrl(GUIDE_URL if name == "user-guide.md" and not anchor
                                          else CIT.guide_url(name, anchor)))
            return
        # Not modal, and kept on self, so it can stay open beside the screen it
        # explains. setSource reads the .md as Markdown and resolves the
        # guide's own pictures (img/...) relative to the file.
        if getattr(self, "_guide", None) is None:
            self._guide = QDialog(self)
            window_fit.fit(self._guide, 900, 760)
            self._guide.browser = QTextBrowser(self._guide)
            self._guide.browser.setOpenExternalLinks(True)
            QVBoxLayout(self._guide).addWidget(self._guide.browser)
        self._guide.setWindowTitle("User guide" if name == "user-guide.md"
                                   else name.rsplit(".", 1)[0].replace("-", " ").capitalize())
        browser = self._guide.browser
        browser.setSource(QUrl.fromLocalFile(path))
        self._guide.show()
        self._guide.raise_()
        if anchor:
            self._scroll_guide_to(browser, LCIT.guide_heading(name, anchor))

    @staticmethod
    def _scroll_guide_to(browser, heading):
        """Bring a heading to the top of the guide viewer.

        Qt's Markdown reader keeps no anchors (scrollToAnchor finds nothing), so
        this looks for the heading's own words and takes the first match that is
        a heading, not a mention of it in the text."""
        if not heading:
            return
        words = heading.replace("`", "").replace("*", "").strip()
        doc = browser.document()
        cursor = doc.find(words, 0)
        while not cursor.isNull() and cursor.block().blockFormat().headingLevel() == 0:
            cursor = doc.find(words, cursor)
        if cursor.isNull():
            return
        browser.setTextCursor(cursor)
        bar = browser.verticalScrollBar()
        bar.setValue(bar.value() + browser.cursorRect(cursor).top())

    def show_problem_reports(self, select=None):
        """Help > Problem reports (app/report_dialog.py)."""
        import report_dialog as RD
        RD.ProblemReportsDialog(self, RD.context_for(self.runner.config_path),
                                select=select if isinstance(select, str) else None).exec()
        self.notice_problem_reports()

    def new_problem_report(self):
        """Help > Send a problem report: a report of the computer's facts, for a note."""
        import problem_report as PRP
        import report_dialog as RD
        import report_queue as RQ
        path = RQ.save(PRP.manual_report(RD.context_for(self.runner.config_path)))
        self.show_problem_reports(select=path)
        data = RQ._read(path) if path else None
        if data is not None and data.get("consented") is not True:
            RQ.remove(path)             # opened but not sent: leave nothing behind

    def notice_problem_reports(self):
        """A button in the status bar while reports wait that were not looked at.

        Never a dialog: a report is offered, not pushed, and never during a
        run (called at start and after a stage ends). With "Always send" on,
        waiting reports are sent in the background instead.
        """
        try:
            import report_dialog as RD
            import report_send as RS
            if RS.always_send() and RS.can_send():
                self.send_reports_in_background()
            n = RD.unseen_count()
        except Exception:                                   # noqa: BLE001
            return
        btn = getattr(self, "_report_btn", None)
        if btn is None:
            from PySide6.QtWidgets import QPushButton
            btn = self._report_btn = QPushButton("")
            btn.setFlat(True)
            btn.setToolTip("Look at the report, then send it, save it or delete it")
            btn.clicked.connect(lambda: self.show_problem_reports())
            self.statusBar().addPermanentWidget(btn)
        btn.setText("A problem report is ready: Review" if n == 1 else
                    f"{n} problem reports are ready: Review")
        btn.setVisible(bool(n))

    def send_reports_in_background(self):
        """Send what the person agreed to send (app/report_send.py), off this thread."""
        import threading
        import report_dialog as RD
        import report_send as RS
        if not RS.can_send() or getattr(self, "_sending_reports", False):
            return
        self._sending_reports = True
        ctx = RD.context_for(self.runner.config_path)

        def work():
            try:
                RS.send_waiting(ctx)
            except Exception:                               # noqa: BLE001
                pass
            finally:
                self._sending_reports = False
        threading.Thread(target=work, daemon=True, name="report-send").start()

    def _show_references(self):
        """Help > References: every paper in the registry, with where it is used."""
        if getattr(self, "_refs", None) is None:
            self._refs = QDialog(self)
            self._refs.setObjectName("referencesDialog")
            self._refs.setWindowTitle("References")
            window_fit.fit(self._refs, 760, 700)
            self._refs.browser = QTextBrowser(self._refs)
            self._refs.browser.setObjectName("referencesBrowser")
            # Links go through the same allowlist as the (i) cards.
            self._refs.browser.setOpenLinks(False)
            self._refs.browser.anchorClicked.connect(CIT.open_link)
            QVBoxLayout(self._refs).addWidget(self._refs.browser)
        self._refs.browser.setHtml(CIT.references_html())
        self._refs.show()
        self._refs.raise_()

    def _open_wiki(self):
        QDesktopServices.openUrl(QUrl(WIKI_URL))

    def _show_log(self):
        self.drawer.toggle.setChecked(True)

    def _open_log_folder(self):
        """The crash log's folder, from the same helper that writes it (made if missing)."""
        log = crash_log_path()
        if log:
            reveal(os.path.dirname(log))

    def _run_selftest(self):
        self.goto("prepare")
        self.run_stages(["czi_selftest"])

    def _build_file_menu(self):
        """New / Open / Open Recent / Save / Save As / Revert - the project's own verbs."""
        self._file_menu = self.menuBar().addMenu("&File")
        self._file_actions = {}

        def add(key, label, slot, shortcut=None):
            act = self._file_menu.addAction(label)
            if shortcut:
                act.setShortcut(shortcut)
            act.triggered.connect(slot)
            self._file_actions[key] = act
            return act

        add("new", "&New project...", lambda: self._idle_for("start a new project")
            and self.session.new_project(self.repo_root, self), "Ctrl+N")
        add("open", "&Open project...", lambda: self._idle_for("open another project")
            and self.session.open_project(self, repo_root=self.repo_root), "Ctrl+O")
        self._recent_menu = self._file_menu.addMenu("Open &Recent")
        self._file_menu.aboutToShow.connect(self._fill_recent)
        self._file_menu.addSeparator()
        add("save", "&Save", lambda: self.session.save(self), "Ctrl+S")
        add("save_as", "Save &As...", lambda: self.session.save_as(self), "Ctrl+Shift+S")
        add("revert", "&Revert", self._revert)
        self._file_menu.addSeparator()
        add("history", "Project &history...", self._history)
        add("copy", "Export a &copy...", lambda: self.session.export_copy(self))
        self._file_menu.addSeparator()
        add("export_settings", "&Export settings...", self._export_settings)
        add("import_settings", "&Import settings...", self._import_settings)
        self._fill_recent()

    def _export_settings(self):
        from settings_transfer import export_settings
        export_settings(self.session, self)

    def _import_settings(self):
        from settings_transfer import import_settings
        if self._idle_for("import settings") and import_settings(self.session, self):
            self.setup.build()
            self.refresh()

    def _revert(self):
        self.session.revert(self)
        self.setup.build()
        self.refresh()

    def _history(self):
        from project_history import ProjectHistory
        ProjectHistory(self.session, self).exec()

    # ---- the tutorial -------------------------------------------------------

    def _tutorial_started(self):
        import tutorial_pack as TP
        return bool(TP.Progress.load(os.path.join(TP.tutorial_home(), "output")).current)

    def _choose_pack(self):
        """Ask for the demo pack; remembered only once it opens (see start_tutorial)."""
        QMessageBox.information(
            self, "Demo study",
            "The tutorial needs its demo study, which is not installed with this copy of "
            "the app. It is shared privately within the lab: ask whoever set up the app "
            "for the download link. If you have it (a folder holding pack.json, or the "
            ".zip as downloaded), choose it next.")
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose the demo study for the tutorial", os.path.expanduser("~"),
            "Demo study (*.zip pack.json)")
        if not path:
            return None
        if os.path.basename(path) == "pack.json":
            path = os.path.dirname(path)
        return path

    def _open_pack(self):
        """The demo pack, opened; None if there is none or it would not open (already said)."""
        import tutorial_pack as TP
        path = TP.find_pack(self.repo_root)
        if path:
            try:
                return TP.open_pack(path)
            except (TP.PackError, OSError) as exc:
                if TP.settings().get("pack") != path:
                    QMessageBox.warning(self, "Demo study", str(exc))
                    return None
                # Chosen earlier and no good now: forget it, or it is refused on every start.
                TP.save_settings({"pack": None})
        path = self._choose_pack()
        if not path:
            return None
        try:
            pack = TP.open_pack(path)
        except (TP.PackError, OSError) as exc:
            QMessageBox.warning(self, "Demo study", str(exc))
            return None
        TP.save_settings({"pack": path})
        return pack

    def start_tutorial(self, fresh=False):
        """Open the tutorial study (made from the demo pack if need be) and show the panel."""
        import tutorial as TU
        import tutorial_pack as TP
        if not self._idle_for("start the tutorial"):
            return False
        pack = self._open_pack()
        if pack is None:
            return False
        home = TP.tutorial_home()
        study = os.path.join(home, "output", "study.json")
        installed = False
        try:
            if fresh or not os.path.isfile(study):
                # A folder without its study file is a damaged copy: start it again.
                study = TP.install(pack, home, fresh=True)
                installed = True
        except (OSError, TP.PackError) as exc:
            QMessageBox.warning(self, "Could not make the tutorial study", str(exc))
            return False
        before = self.config_path
        here = os.path.normcase(os.path.abspath(study))
        if os.path.normcase(os.path.abspath(before)) != here:
            if not self.session.open_project(self, study):
                return False
        elif installed:
            if self.tutorial is not None:
                # Before the reload, or it hears the study open and saves its old place
                # into the fresh study.
                self._drop_tutorial()
            self._reload_project(study)
        if self.tutorial is not None:
            self._drop_tutorial()
        self.tutorial = TU.TutorialController(self, pack, study)
        if os.path.normcase(os.path.abspath(before)) != here:
            self.tutorial.progress.previous_study = before
        self.tutorial.start()
        self.tutorial.panel.leave.clicked.connect(self.leave_tutorial)
        self.tutorial.panel.start_over.clicked.connect(self._start_tutorial_over)
        self.refresh()
        return True

    def _reload_project(self, study):
        """The open study's file was replaced underneath it (Start over): open it again.

        Opening the same path is otherwise a no-op, which would keep the old study in
        memory: its curation, and a save that conflicts with the new file.
        """
        try:
            project = LP.Project.open(study)
        except LP.ProjectError as exc:
            QMessageBox.warning(self, "Could not open the tutorial study", str(exc))
            return
        self.session.set_project(project)
        self._project_opened(study, again=True)

    def _start_tutorial_over(self):
        if QMessageBox.question(self, "Start the tutorial over",
                                "Throw away this tutorial study and begin again with a "
                                "fresh copy? Your own studies are not touched.",
                                QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) == QMessageBox.Yes:
            previous = self.tutorial.progress.previous_study if self.tutorial else ""
            if self.start_tutorial(fresh=True) and previous:
                self.tutorial.progress.previous_study = previous
                self.tutorial.progress.save()

    def _drop_tutorial(self):
        t, self.tutorial = self.tutorial, None
        t.stop()
        if t.panel is not None:
            self.removeDockWidget(t.panel)
            t.panel.deleteLater()
        if t.bubble is not None:
            t.bubble.deleteLater()
        t.deleteLater()

    def leave_tutorial(self):
        """Hide the tutorial and reopen the study that was open before it. Its place is kept."""
        if self.tutorial is None or not self._idle_for("leave the tutorial"):
            return False
        previous = self.tutorial.progress.previous_study
        self.tutorial.progress.save()
        self._drop_tutorial()
        if previous and os.path.isfile(previous):
            self.session.open_project(self, previous)
        self.refresh()
        return True

    def _offer_tutorial_once(self):
        """On the very first start, offer the tutorial once."""
        import tutorial_pack as TP
        if TP.settings().get("offered"):
            return
        # A copy with no demo study could only answer Yes with a file picker; the offer
        # waits for a copy that has one.
        if not TP.find_pack(self.repo_root):
            return
        TP.save_settings({"offered": True})
        if QMessageBox.question(
                self, "Take the tutorial?",
                "New to The Great IHC Leap Forward? The tutorial walks you through a whole "
                "study on a small demo slide, step by step. You can also start it any time "
                "from the Project screen or the Help menu.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) == QMessageBox.Yes:
            self.start_tutorial()

    def _home_action(self, key):
        if key in ("switch", "open", "new") and not self._idle_for("open another project"):
            return
        if key == "tutorial":
            self.start_tutorial()
        elif key == "switch":
            self._studies()
        elif key == "open":
            self.session.open_project(self, repo_root=self.repo_root)
        elif key == "new":
            self.session.new_project(self.repo_root, self)
        elif key == "copy":
            self.session.export_copy(self)
        elif key == "history":
            self._history()

    def _fill_recent(self):
        import ls_config as LC
        self._recent_menu.clear()
        self._recent_actions = []
        paths = LC.recent_projects()
        for path in paths:
            act = self._recent_menu.addAction(os.path.basename(path))
            act.setToolTip(path)
            act.triggered.connect(lambda _=False, p=path: self._idle_for("open another project")
                                  and self.session.open_project(self, p))
            self._recent_actions.append(act)
        self._recent_menu.setEnabled(bool(paths))
        ro = self.session.project.read_only
        self._file_actions["save"].setEnabled(not ro)
        self._file_actions["import_settings"].setEnabled(not ro)
        self._file_actions["revert"].setEnabled(self.session.dirty)

    def _update_title(self):
        self.setWindowTitle("The Great IHC Leap Forward  -  " + self.session.title())
        if hasattr(self, "_file_actions"):
            self._fill_recent()

    # ---- project changes ----------------------------------------------------

    def _project_opened(self, path, again=False):
        """A different project file is now open: point the stages and the screens at it.

        `again`: the same file, opened afresh because it was replaced (see _reload_project).
        """
        if not path or (not again and os.path.normcase(os.path.abspath(path))
                        == os.path.normcase(self.config_path)):
            return
        # First, while the curator is still rooted at the old project: the session already
        # holds the new one, and the page on screen would save the old curation into it.
        self.curator.project_changed()
        self.config_path = os.path.abspath(path)
        self.runner.rebind(self.config_path)
        self.setup.build()
        # Before the curator is reloaded, so it starts from what the sync settles on rather
        # than from what it replaced - and then saves that back over it.
        line = self.session.sync_curation(self)
        self._rebase()
        if line:
            self._log(f"annotation: {line}")
        self._log(f"project is now {self.config_path}")
        self.study_opened.emit(self.config_path)
        # The one place a different study becomes the open one. A study made before the
        # Shotgun question existed, or a blinded copy, is asked it here (once).
        QTimer.singleShot(0, self._offer_shotgun)

    def _offer_shotgun(self):
        """Put the Shotgun question to the study just opened, if it has never answered it.

        Not while the tutorial runs - its study has a workbook, and a window that will
        not close would sit on top of the first step - and not while a stage is
        running, since an answer changes the study the stage was started on.
        """
        if self.tutorial is None and self._thread is None:
            # First, and by itself: its answer can put stages out of date.
            self.setup.offer_steps(self.study())
            self._write_backup_key()
            self.setup.offer_shotgun()

    # ---- curator exports saved on this computer ------------------------------

    BACKUP_KEY = "curator_backup_dir"

    def _record_backup_dir(self, folder):
        """Keep the folder the curator's exports went to instead of the output folder.

        settings.json first: it is on this computer, and the study file is in the
        output folder, which is what cannot be written. Then the study's own
        `curator_backup_dir`, saved now if nothing else was unsaved - a failed save
        says so itself and leaves the change in memory for the next one.
        """
        import ls_config as LC
        project = self.session.project
        try:
            LC.remember_backup_dir(self.out_root, folder)
        except Exception as exc:                            # noqa: BLE001
            self._log(f"could not note {folder} in the app's settings: {exc}")
        if project is None or project.read_only:
            return
        was_dirty = project.dirty
        if not project.set(self.BACKUP_KEY, folder, by="ROI annotation: exports saved on "
                           "this computer"):
            return
        self._log(f"study: {self.BACKUP_KEY} = {folder}")
        if not was_dirty and project.path:
            self.session.save(self)
        else:
            self.session.touch()

    def _write_backup_key(self):
        """A study just opened: write what an older one does not say, and save it.

        `curator_backup_dir`, if absent: empty, unless settings.json holds a folder
        this output folder's exports were saved to while the study file could not
        be written - then that folder. Older apps read it as an unknown setting and
        carry on. And `project.output_folders`, where the study writes (see
        `_note_output_folders`). Saved at once when nothing else was unsaved.
        """
        import ls_config as LC
        project = self.session.project
        if project is None or project.read_only:
            return
        was_dirty = project.dirty
        changed = False
        if self.BACKUP_KEY not in project.cfg:
            try:
                value = LC.backup_dir(project.cfg)
            except Exception:                               # noqa: BLE001
                value = None
            project.set(self.BACKUP_KEY, value, by="Annotation exports backup: written on open")
            self._log("study file: added curator_backup_dir"
                      + (f" = {value}" if value else " (empty)"))
            changed = True
        changed = self._note_output_folders() or changed
        if not changed:
            return
        if not was_dirty and project.path:
            self.session.save(self)
        else:
            self.session.touch()

    def _note_output_folders(self):
        """Record every folder the study writes into in the study file. True when it changed.

        In the `project` block, which no stage reads and a settings export never
        carries: a record of where things went, not a setting, so a study whose
        drive letter changes keeps working from out_root as before.
        """
        project = self.session.project
        if project is None or project.read_only:
            return False
        try:
            folders = W.output_folders(project.cfg)
        except Exception as exc:                            # noqa: BLE001
            self._log(f"could not list the study's output folders: {exc}")
            return False
        if not folders or not project.note_output_folders(folders):
            return False
        self._log(f"study file: recorded {len(folders)} output folders")
        return True

    def _project_saved(self):
        """After a save the stages see the new settings; re-root only if out_root moved."""
        new_root = self._config()["out_root"]
        # A setting that names a folder may have changed: the record of where the
        # study writes follows it, saved now (the second save changes nothing more).
        project = self.session.project
        if project is not None and not project.read_only and not project.dirty \
                and self._note_output_folders():
            self.session.save(self)
            return
        line = self.session.sync_curation(self) if new_root != self.out_root else None
        if new_root != self.out_root:
            self._rebase()
            if line:
                self._log(f"annotation: {line}")
            self._log(f"saved - out_root {self.out_root}, serving on 127.0.0.1:{self.server.port}; "
                      "stage modules reload on next run")
        else:
            self.refresh()

    def _idle_for(self, action):
        """True if no stage is running; otherwise say why `action` has to wait.

        Opening another project rebinds the runner, the server and the
        curation store while the running stage is still writing into the old
        study's out_root. Refused here, before the session opens anything: by
        the time _project_opened hears of it, the project has already changed.
        """
        if self._thread is None:
            return True
        QMessageBox.information(self, "A step is running",
                                "A step is still running. Wait for it to finish, or press "
                                f"Stop after this stage, before you {action}.")
        return False

    def _studies(self):
        """Switch to another study, or make one."""
        from study_picker import StudyPicker
        if not self._idle_for("switch study"):
            return
        if not self.session.confirm_discard(self, "switch study"):
            return
        dlg = StudyPicker(self.repo_root, self)
        if dlg.exec() and dlg.chosen and os.path.normcase(dlg.chosen) != \
                os.path.normcase(self.config_path):
            self.session.open_project(self, dlg.chosen, confirmed=True)

    def _rebase(self):
        """Re-root everything that was pointed at the previous out_root."""
        self.out_root = self._config()["out_root"]
        # The server, the curator view and the curation store were all rooted
        # at the old out_root; without this they keep serving and saving into
        # the tree that was just moved away from.
        self.server.stop()
        self.server = LocalServer(self.out_root)
        self.curator.rebase(self.server, self.out_root)
        self.refresh()

    def _study_name(self):
        try:
            return (self._config().get("study") or {}).get("name") or \
                os.path.splitext(os.path.basename(self.config_path))[0]
        except Exception:                                   # noqa: BLE001
            return "?"

    def _settings(self):
        from config_dialog import ConfigDialog
        if self.session.project.read_only:
            QMessageBox.information(self, "Read-only project",
                                    "This project was written by a newer version of the app and "
                                    "cannot be changed here.")
            return
        dlg = ConfigDialog(self.repo_root, path=self.config_path, parent=self,
                           project=self.session.project)
        if dlg.exec():
            self.session.touch()
            self.setup.build()
            self.refresh()
            self._log("settings applied to the project - saved automatically before the "
                      "next run, or with File > Save")

    def _cut_k_applied(self, message):
        """Results applied the reagent k check's multiplier to the project."""
        self.session.touch()
        self.setup.build()                  # its read-only multiplier table
        self.refresh()
        self._log(message + " Saved automatically before the next run, or with File > Save.")

    def _options_changed(self, sid, values):
        """A stage's options were changed on screen: keep what differs from the defaults."""
        project = self.session.project
        if project.read_only:
            return
        try:
            clean = W.clean_options(sid, values)
        except ValueError as exc:
            self._log(f"option not kept: {exc}")
            return
        if clean == project.stage_options(sid):
            return
        project.set_stage_options(sid, clean)
        self.session.touch()
        self.refresh()

    def _import_state(self):
        """Take over curation done in a browser, once.

        The app cannot read another application's localStorage, so this is the
        only honest route: the browser exports, the app imports.
        """
        path, _ = QFileDialog.getOpenFileName(
            self, "curation_state.json exported from your browser",
            self.out_root, "JSON (*.json)")
        if not path:
            return
        # One folder for what the import replaces and for anything the page that was open
        # still tries to save over it.
        aside = ST.backup_folder()
        try:
            keys = ST.CurationStore(self.out_root, lambda: self.session.project).import_bundle(
                path, aside)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Could not import", str(e))
            return
        # Not just a new seed: the open curator still holds the old state and would save it
        # straight back over the import on its next autosave. This reloads it with the import.
        self.curator.curation_replaced(keys, aside)
        self._log(f"imported annotation state: {', '.join(keys) or 'nothing'}")
        QMessageBox.information(
            self, "Annotation state imported",
            f"{len(keys)} key(s) imported into\n"
            f"{os.path.join(self.out_root, 'curation')}\n\n"
            "The page has been reloaded with it. What it replaced is kept in\n"
            f"{os.path.join(self.out_root, 'curation', aside)}")

    def _explain_state(self):
        page = os.path.join(self.out_root, "reformatted",
                            "export_curation_state.html")
        QMessageBox.information(
            self, "Annotation state",
            "Decisions you make in this app are saved into the project file itself, "
            "as you make them:\n"
            f"{self.config_path}\n\n"
            "The stages read plain copies of them in\n"
            f"{os.path.join(self.out_root, 'curation')}\n"
            "which the app rewrites from the project, so edit nothing there.\n\n"
            "Annotation you did earlier in a web browser is still in that "
            "browser's storage, which no application can read from outside. "
            "To bring it over, open this page in that browser:\n\n"
            f"{page}\n\n"
            "then use Tools > Migrate browser annotations > Import ROI annotations.")

    # ---- helpers ----------------------------------------------------------

    def _config(self):
        with open(self.config_path, encoding="utf-8") as fh:
            return json.load(fh)

    def _log(self, text):
        self.drawer.append(text)

    def study(self):
        """The open study as the screens need it, read once per refresh."""
        cfg = self._config()
        return W.Study(cfg.get("out_root", ""), self.runner.names(), cfg)

    # ---- navigation ---------------------------------------------------------

    def _nav_changed(self, item, _prev):
        if item is not None:
            self._show(item.data(Qt.UserRole))

    def _show(self, sid):
        page = self.pages.get(sid)
        if page is not None:
            self.stack.setCurrentWidget(page)
        for key, b in self.advanced.items():
            b.setChecked(key == sid)
        if sid == "curate":
            self.curate.ensure_page()

    def goto(self, target):
        """Show a screen. `prepare:run` also starts its Run all remaining."""
        sid, _, then = target.partition(":")
        if sid not in self.pages:
            return
        row = next((i for i, s in enumerate(W.STEPS) if s.sid == sid), None)
        self.nav.blockSignals(True)
        if row is None:
            self.nav.clearSelection()
            self.nav.setCurrentRow(-1)
        else:
            self.nav.setCurrentRow(row)
        self.nav.blockSignals(False)
        self._show(sid)
        if sid == "setup" and then:
            self.setup.show_tab(then)
        if then == "run" and sid in self.lists:
            self.refresh()
            plan, _held = W.run_plan(sid, self.study())
            if plan:
                self.run_stages(plan)

    def open_curator(self, sid):
        if sid in W.FOLDERS:
            self.open_folder(sid)
            return
        self.curate.show_curator(sid)
        self.goto("curate")

    def open_folder(self, sid):
        """Show the folder of pictures a stage made, in the file manager."""
        got = W.output_folder(sid, self._config())
        if not got or not os.path.isdir(got[1]):
            QMessageBox.information(
                self, "Nothing to open yet",
                "%s has not made any pictures yet%s." % (
                    W.display_title(S.BY_ID[sid]),
                    " (they will go to %s)" % got[1] if got else ""))
            return
        reveal(got[1])

    # ---- status -------------------------------------------------------------

    def refresh(self):
        self.out_root = self._config()["out_root"]
        # Asked ONCE for the whole sweep. Resolving it per stage would re-read
        # config.json for every stage on every refresh, and a refresh happens on
        # every stage completion.
        study = self.study()
        busy = self._thread is not None
        project = self.session.project
        for scr in self.lists.values():
            scr.refresh(study, self._running, project, busy)
        self.curate.refresh(study, self._running, project, busy)
        self.setup.update_marks(study)
        sd, st = self.setup.completion()
        self.home.refresh(study, project, sd, st, busy, self.setup.missing())
        self.home.tutorial_btn.setText("Continue the tutorial" if self._tutorial_started()
                                       else "Start the tutorial")
        for i, scr in enumerate(W.STEPS):
            if scr.sid == "home":
                words, complete = "", False
            else:
                done, total = (sd, st) if scr.sid == "setup" else W.step_progress(scr.sid, study)
                words = W.progress_words(scr.sid, done, total, study)
                complete = bool(total) and done >= total
            self.nav.set_step(i, title=scr.title, badge=_badge(i),
                              icon=STEP_ICONS.get(scr.sid, ""),
                              sub=scr.subtitle, progress=words, complete=complete)
        self.sb_study.setText(f"Study: {self._study_name()}")
        self.sb_out.setText(self.out_root)
        self.sb_out.setToolTip(f"Outputs are written to {self.out_root}")

    # ---- running ----------------------------------------------------------

    def run_stages(self, sids):
        """Queue stages to run in order, one at a time. Saves the project first."""
        if self._thread is not None:
            QMessageBox.information(self, "Already running",
                                    "A stage is running. Wait for it to finish, or press "
                                    "Stop after this stage.")
            return False
        stages = [S.BY_ID[s] for s in sids if s in S.BY_ID]
        if not stages:
            return False
        unblinding = [st for st in stages if st.unblinds]
        if unblinding and not self._confirm_unblind(unblinding):
            return False
        if any(st.sid == "share_training" for st in stages) and not self._confirm_share():
            return False
        if not self._confirm_not_busy():
            return False
        if not self.session.ensure_saved_for_run(self, auto=True):
            return False
        line = self.session.sync_curation(self)
        if line:
            self._log(f"annotation: {line}")
        self._queue = [st.sid for st in stages]
        self._shortfalls = []
        self._queue_total = len(self._queue)
        self._stop_requested = False
        for sid in self._queue:
            self._running[sid] = "queued"
        self.drawer.stop_btn.setVisible(len(self._queue) > 1)
        # Stop disables itself when pressed, and a run that then fails ends in
        # _done's failure branch, which only hides it; without this the next
        # queue's Stop stays greyed out.
        self.drawer.stop_btn.setEnabled(True)
        self._stopped_now = False
        self.drawer.stop_now_btn.setVisible(True)
        self.drawer.stop_now_btn.setEnabled(True)
        self._run_next()
        return True

    def _confirm_not_busy(self):
        """Warn when this study is already running in another window or on another computer."""
        note = RM.elsewhere(self.out_root)
        if note is None:
            return True
        box = QMessageBox(QMessageBox.Warning, "This study is running elsewhere",
                          RM.warning_text(note), parent=self)
        anyway = box.addButton("Run anyway", QMessageBox.AcceptRole)
        wait = box.addButton("Wait", QMessageBox.RejectRole)
        box.setDefaultButton(wait)
        box.exec()
        return box.clickedButton() is anyway

    def _busy_beat(self):
        RM.touch(self.out_root)

    def _confirm_share(self):
        """Say what would be sent, and where, and ask once. 04t runs with --yes."""
        import ls_training as TR
        cfg = self.study().cfg or {}
        reason = TR.why_not(cfg)
        if reason:
            QMessageBox.information(self, "Share with the dataset", reason)
            return False
        items = TR.pending(self.out_root)
        if not items:
            QMessageBox.information(self, "Share with the dataset",
                                    "Nothing new to share: every saved training example "
                                    "has been sent already.")
            return False
        _on, url, _code = TR.settings(cfg)
        return QMessageBox.question(
            self, "Share with the dataset",
            "Send %d training example version(s), %.1f MB, from this study to\n%s ?\n\n"
            "Each holds the annotation picture, the counterstain, the outline, the plate and "
            "the regions. Only the slide file names leave this computer, never a folder "
            "path or a name. The dataset's owner reviews them before they are added, and "
            "nothing already in the dataset can be changed or deleted."
            % (len(items), TR.size_of(items) / 2 ** 20, url)) == QMessageBox.Yes

    def _confirm_unblind(self, unblinding):
        """Ask before the treatment groups are read, and which workbook to read.

        The workbook is the unblinding stage's own --xlsx option, so what is
        chosen here is what its Options panel shows, and is kept in the project.
        """
        names = ", ".join(W.display_title(st, self.study()) for st in unblinding)
        sid = "join_sampling" if any(st.sid == "join_sampling" for st in unblinding) else None
        project = self.session.project
        before = project.stage_options(sid).get("--xlsx", "") if sid else ""
        dlg = UnblindDialog(names, before, self)
        if not sid:
            dlg.field.setEnabled(False)
        if dlg.exec() != QDialog.Accepted:
            return False
        chosen = dlg.workbook()
        if sid and chosen != (before or ""):
            values = dict(project.stage_options(sid))
            values["--xlsx"] = chosen
            self._options_changed(sid, values)
        return True

    def _stop_clicked(self):
        """Stop after this stage; during a flagged drop, stop now."""
        if self.drawer.drive_flagged():
            self._stop_now()
        else:
            self._request_stop()

    def _stop_now(self):
        """End the stage that is waiting for the drive. It is recorded as failed
        ("stopped while the drive was disconnected"), and nothing after it runs."""
        self._stop_requested = True
        self.drawer.stop_btn.setEnabled(False)
        self.drawer.state.setText(self.drawer.state.text() + " - stopping now")
        self.runner.stop()

    def _stop_now_safe(self):
        """Stop the running stage at its next safe point, and nothing after it.

        Unlike Stop now during a drop (`_stop_now`), nothing is terminated: the
        stage sees the stop file between slides or sections and ends there."""
        self._stop_requested = True
        self._stopped_now = True
        self.drawer.stop_now_btn.setEnabled(False)
        self.drawer.stop_btn.setEnabled(False)
        self.drawer.state.setText(self.drawer.state.text() + " - stopping at the next safe point")
        self._log("--- Stop now: the stage stops after the slide or section it is working on; "
                  "what is finished is kept")
        self.runner.request_stop()

    def _request_stop(self):
        self._stop_requested = True
        if self.drawer.drive_flagged():
            # Stop now stays on offer while the stage waits for the drive.
            return
        self.drawer.stop_btn.setEnabled(False)
        self.drawer.state.setText(self.drawer.state.text() + " - stopping after this stage")

    def _run_next(self):
        if not self._queue or self._stop_requested:
            for sid in self._queue:
                self._running.pop(sid, None)
            stopped = bool(self._queue)
            self._queue = []
            self.drawer.stop_btn.setVisible(False)
            self.drawer.stop_btn.setEnabled(True)
            self.drawer.stop_now_btn.setVisible(False)
            self.drawer.state.setText("Stopped" if stopped else "Idle")
            self._set_run_state("Stopped" if stopped else "Idle")
            self.refresh()
            return
        sid = self._queue.pop(0)
        base = S.BY_ID[sid]
        saved = self.session.project.stage_options(sid)
        study = self.study()
        # Out of date adds Redo for this run only: a stage that skips finished work
        # would otherwise change nothing and be recorded as current.
        values = W.run_values(sid, saved, study)
        why = W.outdated(base, study) if values != saved else None
        self._run_inputs = W.run_inputs(sid, values, study)
        st = W.with_options(base, values)
        n = self._queue_total - len(self._queue)
        self._run_started = now_iso()
        self._run_values = values
        self._running[sid] = "running"
        RM.claim(self.out_root, W.display_title(base, study), self.config_path)
        self._busy_timer.start()
        self._thread = QThread(self)
        self.refresh()
        title = W.display_title(base, self.study())
        self.drawer.state.setText(f"Running {title}"
                                  + (f"  ({n} of {self._queue_total})" if self._queue_total > 1 else ""))
        self.drawer.state.setStyleSheet(f"color:{COLOUR['running']}")
        self._set_run_state(f"Running: {title}"
                            + (f"  ({n} of {self._queue_total})" if self._queue_total > 1 else ""),
                            "running")
        self._log(f"\n=== {W.log_title(base, study)} ===")
        if why:
            self._log(f"out of date ({why}): redoing all of it")
        if values:
            self._log(f"options: {values}")
        self._job = _Job(self.runner, st)
        self._job.moveToThread(self._thread)
        self._thread.started.connect(self._job.run)
        self._job.line.connect(self._stage_line)
        self.drawer.start_progress()
        self._row_progress(sid, None)
        # A bound method of the window, not a lambda: a lambda has no thread of
        # its own, so Qt would call it on the worker thread, which then tries to
        # wait on itself and starts the next stage's thread from inside it.
        self._current = base
        # A stage that writes curation (04q, from the curator's exports) is an import: the
        # open curator must not save over its file while it runs, nor after.
        if _curation_outputs(base):
            self.curator.hold(_curation_outputs(base))
        self._job.finished.connect(self._job_finished)
        self._thread.start()

    def _job_finished(self, res):
        self._done(self._current, res)
        if self._close_when_idle and self._thread is None:
            # Queued, not called: close() from inside the finished signal would
            # tear the window down while this slot is still on the stack.
            QTimer.singleShot(0, self.close)

    def _stage_line(self, line):
        """A line from the running stage: to the log, and to the bars if it is a count."""
        at = (line or "").find(PR.DRIVE_MARK)
        if at >= 0:
            # A marker can arrive glued after a `\r 12/480` counter: the counter
            # is an ordinary line, the marker never reaches the log as text.
            if line[:at].strip():
                self._stage_line(line[:at])
            self._drive_line(PR.parse_drive(line[at:]))
            return
        p = PR.parse(line)
        if p is None or not p.hidden:
            self._log(line)
        current = getattr(self, "_current", None)
        if p is not None and current is not None:
            self.drawer.show_progress(p)
            self._row_progress(current.sid, p)

    def _drive_line(self, drive):
        """`@@drive lost` starts the wait before flagging; `@@drive back` ends the drop."""
        if drive is None:
            return
        now = self.drawer.clock()
        if drive[0] == "lost":
            new = self._drive.lost(now, drive[1], drive[2])
            if self._drive.flagged:
                # Same drop, newer label: the words only. Stop stays as it is
                # (disabled once Stop now was pressed).
                self.drawer.banner.setText(PR.drive_lost_words(drive[1], drive[2]))
            elif new:
                self._drive_timer.start(int(1000 * self._drive.left(now)))
            return
        self._drive_timer.stop()
        line, flagged, notified = self._drive.back(now, drive[1])
        if flagged:
            self._clear_drive()
        self._log(line)
        if notified:
            self._notify("Drive back - resuming", line)

    def _drive_due(self):
        now = self.drawer.clock()
        left = self._drive.left(now)
        if left is None:
            return
        if left > 0:
            # A coarse timer can fire a little early.
            self._drive_timer.start(max(1, int(1000 * left)))
            return
        self._drive.flag()
        self.drawer.show_drive_lost(self._drive.folder, self._drive.label)
        self._drive.notified = self._notify(
            "Slides drive disconnected",
            f"{self._drive.folder}: paused at {self._drive.label} - will resume automatically")

    def _clear_drive(self):
        self.drawer.clear_drive()
        if self._stop_requested:
            self.drawer.stop_btn.setEnabled(False)

    def _end_drive(self):
        """The stage ended, the drive back or not: no wait, no banner."""
        self._drive_timer.stop()
        self._drive.ended()
        self._clear_drive()

    def _notify(self, title, body):
        """A system notification; whether one was shown (no system tray, none)."""
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return False
        if self._tray is None:
            path = os.path.join(T.ASSETS, "icon.ico")
            self._tray = QSystemTrayIcon(QIcon(path) if os.path.exists(path) else T.app_icon(),
                                         self)
            self._tray.show()
        self._tray.showMessage(title, body, QSystemTrayIcon.Warning)
        return True

    def _row_progress(self, sid, p):
        """The same count on the running stage's own row, wherever it is listed.

        None puts the row's bar back to busy, for a stage that has just started.
        """
        for scr in [self.curate] + list(self.lists.values()):
            row = getattr(scr, "rows", {}).get(sid)
            if not isinstance(getattr(row, "bar", None), QProgressBar):
                continue
            if p is None:
                row.bar.setRange(0, 0)
            else:
                row.bar.setRange(0, p.total)
                row.bar.setValue(p.done)
                row.bar.setToolTip(self.drawer.count.text() or PR.words(p))

    def _done(self, st, res):
        self._busy_timer.stop()
        RM.release(self.out_root)
        self._thread.quit()
        self._thread.wait()
        self._thread = None
        self.drawer.stop_progress()
        # Before anything below can open a box (and its event loop let the
        # wait fire after the stage is over).
        self._end_drive()
        problem = self.session.record_run(st.sid, res.ok, getattr(self, "_run_started", None),
                                          now_iso(), options=getattr(self, "_run_values", None),
                                          inputs=getattr(self, "_run_inputs", None),
                                          pauses=res.pauses, error=res.record_error(),
                                          title=st.title)
        if problem:
            self._log(f"could not record the run in the project: {problem}")
        if getattr(res, "report", None):
            self._log("--- a problem report was saved on this computer (Help > Problem reports)")
            QTimer.singleShot(0, self.notice_problem_reports)
        self.stage_finished.emit(st.sid, bool(res.ok))
        if _curation_outputs(st):
            if res.ok:
                # The stage wrote the plain copy only; the project takes it over here (it
                # changed nothing else meanwhile, so that is an adopt), then the curator is
                # reloaded from it.
                line = self.session.sync_curation(self)
                if line:
                    self._log(f"annotation: {line}")
                self.curator.curation_replaced(_curation_outputs(st))
            else:
                self.curator.release()
        self.drawer.state.setStyleSheet("")
        if res.ok:
            self._running.pop(st.sid, None)
            self._log(f"--- {W.log_title(st, self.study())}: done in {res.seconds:.1f}s")
            short = W.shortfall(st.sid, res.output)
            if short:
                self._log(f"--- {W.log_title(st, self.study())}: {short}; the reasons are listed above")
                self._shortfalls.append(f"{W.display_title(st, self.study())}: {short}")
            # A stop already asked for (or a close waiting on this stage) ends the
            # run anyway, and a box here would only stand in the close's way.
            hold = None if self._stop_requested else W.run_hold(st.sid, self._queue,
                                                                self.study())
            if hold:
                # Not a failure: the stage finished and kept its outputs. The run
                # stops for a person to look before what comes next.
                for sid in self._queue:
                    self._running.pop(sid, None)
                self._queue = []
                self.drawer.stop_btn.setVisible(False)
                self.drawer.stop_now_btn.setVisible(False)
                self.drawer.state.setText(hold[0])
                self.drawer.state.setStyleSheet(f"color:{COLOUR['waiting']}")
                self._set_run_state("Idle")
                self._log(f"--- {hold[0]}\n{hold[1]}")
                self.refresh()
                QMessageBox.information(self, hold[0], hold[1])
                return
            if st.curator and self.curate.current == st.sid:
                self.curator.show_page(st.curator, W.display_title(st, self.study()))
            self._run_next()
            if self._thread is None and not self._queue:
                done = f"Finished {self._queue_total} stage{'s' if self._queue_total != 1 else ''}"
                if self._shortfalls:
                    # Done, but not everything was made: say so where the eye is.
                    done += " (" + "; ".join(self._shortfalls) + ", see log)"
                    self.drawer.state.setStyleSheet(f"color:{COLOUR['waiting']}")
                self.drawer.state.setText(done)
                self._set_run_state("Idle")
            return
        if res.stopped and getattr(self, "_stopped_now", False):
            # Stop now: not a failure. The stage gave up where it was safe to;
            # the run record says it did not finish, so it shows as to do.
            self._running.pop(st.sid, None)
            for sid in self._queue:
                self._running.pop(sid, None)
            self._queue = []
            self._stopped_now = False
            self.drawer.stop_btn.setVisible(False)
            self.drawer.stop_now_btn.setVisible(False)
            self.drawer.state.setText(f"{W.display_title(st, self.study())} stopped")
            self._set_run_state("Stopped")
            self._log(f"--- {W.log_title(st, self.study())}: stopped on request. What was "
                      "finished is kept; run it again to carry on.")
            self.refresh()
            return
        self._running[st.sid] = "failed"
        for sid in self._queue:
            self._running.pop(sid, None)
        self._queue = []
        self.drawer.stop_btn.setVisible(False)
        self.drawer.stop_now_btn.setVisible(False)
        self.drawer.state.setText(f"{W.display_title(st, self.study())} failed")
        self.drawer.state.setStyleSheet(f"color:{COLOUR['failed']}")
        self._set_run_state(f"Failed: {W.display_title(st, self.study())}", "failed")
        self._log(f"--- {W.log_title(st, self.study())}: FAILED\n{res.error}")
        self.refresh()
        QMessageBox.warning(self, f"{W.display_title(st)} failed",
                            (res.error or "").split("\n\n")[0][:600]
                            + "\n\nThe full message is in the log (Show log, bottom right).")

    def closeEvent(self, e):
        if self._thread is not None:
            # Closing now would destroy the QThread while the stage is still
            # writing, and Qt aborts the whole app ("QThread: Destroyed while
            # thread is still running"), leaving half-written outputs.
            e.ignore()
            box = QMessageBox(QMessageBox.Question, "A step is running",
                              "A step is still running. Stop after it finishes, or keep running?",
                              parent=self)
            stop = box.addButton("Stop after it finishes", QMessageBox.AcceptRole)
            keep = box.addButton("Keep running", QMessageBox.RejectRole)
            box.setDefaultButton(keep)
            box.exec()
            if box.clickedButton() is stop:
                self._close_when_idle = True
                if not self._stop_requested:
                    self._request_stop()
            return
        self._close_when_idle = False
        if not self.session.confirm_discard(self, "close"):
            e.ignore()
            return
        if not self._pending_records_ok():
            e.ignore()
            return
        self.server.stop()
        super().closeEvent(e)

    def _pending_records_ok(self):
        """False if the window must stay open: run records are still waiting for the drive.

        Closing loses them, and without a run's record its partial outputs can read as Done.
        One try is made first (the drive may be back before the timer ticked).
        """
        if not self.session.pending_runs():
            return True
        self.session._record_pending()
        n = self.session.pending_runs()
        if not n:
            return True
        box = QMessageBox(
            QMessageBox.Warning, "Run records not written",
            "%d run record%s could not be written because the drive the study is on is "
            "disconnected.\n\nClosing now loses %s, so the history of the steps would not show "
            "%s." % (n, "" if n == 1 else "s", "it" if n == 1 else "them",
                     "that run" if n == 1 else "those runs"), parent=self)
        wait = box.addButton("Wait for the drive", QMessageBox.AcceptRole)
        anyway = box.addButton("Close anyway", QMessageBox.DestructiveRole)
        box.setDefaultButton(wait)
        box.exec()
        return box.clickedButton() is anyway
