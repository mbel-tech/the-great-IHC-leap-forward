"""The screens of the step bar: Project, Set up, Prepare, Curate, Measure, Results.

Each screen is handed what it shows (`workflow.Study`, the open project, which
stages are running) on every refresh and reports what was pressed through
signals. Running a stage, saving and switching screens are the window's job;
nothing here starts a thread or writes a file.
"""

import csv
import os
import re

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFrame, QGridLayout, QMessageBox, QHBoxLayout, QLabel, QProgressBar, QPushButton, QScrollArea,
    QTabBar, QTabWidget, QToolButton, QVBoxLayout, QWidget)

import citations as CIT
import progress as PR
import stages as S
import theme as T
import workflow as W
from widgets import (COLOUR, QUIET, WORD, FlowLayout, QuietLabel, InfoButton, PartHeader, ScreenHeader, StageRow,
                     esc, show_applied)
import icons as IC  # noqa: E402

#: Space around a screen's content.
PAGE_MARGINS = (24, 18, 24, 10)


def _scroll(inner):
    area = QScrollArea()
    area.setWidget(inner)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    return area


def stage_info(st, study, block=None, values=None):
    """The (i) card of a stage: plain words first, the technical detail after."""
    parts = [f"<p>{esc(W.plain(st, study))}</p>"]
    if st.sid in W.MORE:
        parts.append(W.more(st, study))
    if st.operator:
        parts.append("<p><b>You decide here.</b> The page opens on the Annotate screen; "
                     "its Export button hands your decisions on.</p>")
    if st.unblinds:
        parts.append(f"<p style='color:{T.DANGER}'><b>This stage unblinds the analysis.</b> "
                     "It is the first one allowed to read the treatment groups.</p>")
    ok, why = W.applies(st, study)
    if not ok:
        parts.append(f"<p style='{QUIET}'>{esc(why)}</p>")
    reason = st.cli_reason()
    if reason:
        parts.append(f"<p style='color:{T.PURPLE_TEXT}'><b>Not run from the app:</b> "
                     f"{esc(reason)}</p>")
    if st.needs:
        needs = ", ".join(esc(W.display_title(S.BY_ID[n], study)) for n in st.needs
                          if n in S.BY_ID)
        parts.append(f"<p><b>Needs first:</b> {needs}</p>")
    if st.outputs:
        shown = st.output_names(study.out_root, study.names)
        missing = set(st.missing(study.out_root, study.names))
        files = ", ".join((f"<span style='color:{T.WARN}'>{esc(o)}</span>" if o in missing
                           else esc(o)) for o in shown)
        parts.append(f"<p><b>Leaves behind:</b> {files}"
                     + (f" <span style='color:{T.WARN}'>(amber: not there yet)</span>"
                        if missing else "") + "</p>")
    rec = W.last_run(block, st.sid)
    if rec:
        when = (rec.get("ended") or "")[:16].replace("T", " ")
        parts.append(f"<p><b>Last run:</b> {'ok' if rec.get('ok') else 'failed'}, {when}"
                     + (f", {W.duration_words(rec)}" if W.duration_words(rec) else "")
                     + "</p>")
    # The published methods behind the stage, between the plain words and the
    # technical detail ("" when the registry has none for it).
    parts.append(CIT.evidence_html("stage:" + st.sid))
    tech = [esc(st.blurb)]
    if st.reader != "none":
        tech.append(f"Pixels read by {esc(st.reader)}.")
    if st.script:
        argv = " ".join(S.fill_markers(a, study.markers)
                        for a in W.build_argv(st, values or {}))
        tech.append(f"<code>{esc(st.script)} {esc(argv)}</code>")
    parts.append(f"<p style='{QUIET}'><b>Technical detail.</b> " + " ".join(tech) + "</p>")
    return "".join(parts)


def setting_info(path):
    """The (i) text of one setting, wherever it is asked (config_dialog.key_info)."""
    import ls_config as LC
    from config_dialog import key_info
    return key_info(LC.BY_PATH[path])


def _setting_paths():
    import ls_config as LC
    return LC.BY_PATH


def cut_k_info(project):
    """The (i) of the positivity cut multiplier: the k in force, where it came from,
    the setting's own words and its evidence."""
    pos = (project.get("positivity") if project is not None else None) or {}
    rows = W.cut_k_rows({"positivity": pos,
                         "acquisition": (project.get("acquisition") if project is not None
                                         else None) or {}})
    force = ", ".join(f"{esc(label)} {k:g}" for label, k in rows) or "3 (the default)"
    source = pos.get("cut_k_source") or {"by": "default"}
    if source.get("by") == "default":
        came = "the default; no multiplier has been applied"
    else:
        came = "; ".join(f"{esc(m)}: by {esc((r or {}).get('by', '?'))}"
                         + (f" on {esc(str((r or {}).get('at', ''))[:10])}"
                            if (r or {}).get("at") else "")
                         + (" (after unblinding)" if (r or {}).get("after_unblinding") else "")
                         for m, r in source.items() if isinstance(r, dict))
    return (f"<p>A nucleus counts as positive when its marker signal is more than k "
            f"spreads above its section's own background median: the cut is median + "
            f"k x 1.4826 x MAD of the nuclei in that section's background discs.</p>"
            f"<p><b>In force:</b> {force}<br><b>Where it came from:</b> {came}</p>"
            + setting_info("positivity.cut_k"))


def cut_check_info():
    """The (i) beside "Use the suggested multiplier"."""
    return ("<p>The negative reagent controls (stained without the primary) should "
            "have almost no positive nuclei. The check finds, for each marker, the "
            "smallest k at which the controls' false-positive rate is at most "
            "positivity.fp_target, and shows it beside the k in force. Nothing "
            "changes until you press the button, and a change after unblinding is "
            "recorded as such.</p>"
            + CIT.evidence_html("key:positivity.cut_k", "key:positivity.fp_target"))


def auto_tuned_words(project):
    """One line on what detection.auto holds, per marker."""
    det = (project.get("detection") if project is not None else None) or {}
    auto = det.get("auto") if isinstance(det.get("auto"), dict) else {}
    if not auto:
        return "none yet (run Tune detection)."
    out = []
    for marker, e in auto.items():
        if not isinstance(e, dict):
            continue
        chosen = e.get("chosen") or {}
        bits = ", ".join(f"{k} {v}" for k, v in chosen.items()
                         if isinstance(v, (int, float, str)))
        out.append(f"{marker}: {bits or 'nothing chosen'}"
                   + (f" ({e.get('verdict')}, {e.get('tuned')})" if e.get("verdict") else ""))
    return "; ".join(out) + "." if out else "none yet (run Tune detection)."


def auto_tuned_info(project):
    """The (i) of the auto-tuned thresholds: the values, and the setting's own words."""
    use = ((project.get("detection") if project is not None else None) or {}).get(
        "stardist", {}).get("use_auto", True)
    return (f"<p><b>Now:</b> {esc(auto_tuned_words(project))}</p>"
            f"<p>Used by detection: {'yes' if use else 'no'} "
            "(detection.stardist.use_auto).</p>"
            + setting_info("detection.auto"))


#: A curator page an older version of the program built (ls_page_stamp).
PAGE_BEHIND = ("Page made by an older version of the app: press Build page to get "
               "the new controls. Your annotation is kept")


def page_behind(st, study):
    """True when a curator stage's page in this study was built from an older
    template than the one this version of the program ships."""
    if not st.curator or not getattr(study, "out_root", None):
        return False
    try:
        import ls_page_stamp as STAMP
    except ImportError:
        return False
    return STAMP.page_behind(st.sid, os.path.join(study.out_root, st.curator))


def stage_status(st, study, running, held=None):
    """(state, words) for a row's status.

    `held` is run_plan's {stage id: what it waits for}. A stage still to run
    whose prerequisite is not met says what it is waiting on (section 8.1:
    not used, running, queued and done all come first).
    """
    state = W.state(st, study, running)
    if state == "off":
        return state, "Off (switched off in Set up)"
    if state == "done" and page_behind(st, study):
        # Display only: workflow.outdated is untouched, so nothing made from the
        # curator's export (05a and on) is marked out of date by a page rebuild.
        return "outdated", PAGE_BEHIND
    if st.operator and state == "done" and not W.decided(st.sid, study):
        return "waiting", "Page built; waiting for your export"
    if st.operator and state == "done":
        return "done", "Decisions exported"
    if state == "todo" and held and st.sid in held:
        return "waiting", waiting_words(held[st.sid], study)
    part = W.incomplete(st, study) if state == "todo" else None
    if part:
        # Its output exists after the first section; Run picks up where it stopped.
        return state, "Detection %s, resume" % part
    if state == "outdated":
        words = "Out of date: %s" % W.outdated(st, study)
        if "--force" in W.run_values(st.sid, {}, study):
            # Said here because for 05c it is hours: nothing is kept from before.
            words += ". Run redoes all of it"
        elif st.sid == "detect":
            # 05c's own resume: the rest of its sections are kept.
            words += ". Run re-measures the sections whose boxes changed"
        return state, words
    return state, WORD.get(state, state)


def waiting_words(need, study):
    """What a held stage says it is waiting on (workflow.waiting_words, which the
    command line shares)."""
    return W.waiting_words(need, study)


def row_action(st, state, held):
    """(label or None for the default, screen to go to or None) for a row's main button."""
    if state == "waiting" and held and st.sid in held:
        need = S.BY_ID.get(held[st.sid])
        if need is not None and need.operator:
            return "Open page", "curate"
    if st.unblinds and state in ("todo", "failed"):
        # The dots say a question comes before anything runs.
        return "Run…", None
    if state == "off":
        # Switched off in Set up > Optional steps: the button goes to the switch.
        return "Turn on…", "setup:steps"
    return None, None


def technical_title(st, study):
    """'00d  CZI self-test': what the log, the guide and All stages call it."""
    code, _ = W.split_title(st.title)
    name = W.display_title(st, study, technical=True)
    return f"{code}  {name}" if code else name


def passes_html(study):
    """The ROI curator's passes, one line each with its own count, as HTML, or "".

    Under `paired` the second marker is a pass of its own (W.second_pass): its
    sections are curated in the same page, by choosing it in the Channel box.
    """
    lines = []
    for m, (n, total) in W.curation_passes(study):
        colour = COLOUR["done"] if n >= total else COLOUR["waiting"]
        state = "Done" if n >= total else f"{n:,} of {total:,} sections annotated"
        how = ("" if m == 0 else
               f" <span style='{QUIET}'>Choose {esc(study.marker_label(m))} in the "
               "annotation page's Channel.</span>")
        lines.append(f"<b>{esc(study.marker_label(m))} annotation</b> "
                     f"<span style='color:{colour}'>● {state}</span>{how}")
    return "<br>".join(lines)


def _plate_words(level):
    """A coverage column's plate as people read it (ls_atlas.plate_label)."""
    try:
        import ls_atlas as AT
        return AT.plate_label(level)
    except Exception:                                           # noqa: BLE001
        return level


def coverage_html(cov, label=""):
    """A compact table of curated sections per animal (rows) and level (columns).

    Cells under the target are amber, so the gaps a matched-level comparison
    cannot afford are what the eye lands on.
    """
    if not cov or not cov["levels"]:
        return ""
    t = cov["target"]
    under = set(cov["under"])
    cell = "padding:1px 6px;text-align:center"
    head = "".join(f"<th style='{cell}'>{esc(_plate_words(lv))}</th>" for lv in cov["levels"])
    body = []
    for a in cov["animals"]:
        tds = []
        for lv in cov["levels"]:
            n = cov["counts"].get((a, lv), 0)
            style = (f"{cell};background:{T.WARN_BG};color:{T.WARN}" if (a, lv) in under
                     else cell)
            tds.append(f"<td style='{style}'>{n}</td>")
        body.append(f"<tr><th style='{cell};text-align:left'>{esc(a or '?')}</th>"
                    + "".join(tds) + "</tr>")
    gaps = len(under)
    # What is counted is cells of the table, one animal at one level, so the
    # plural belongs on "cell": "6 animal and levels" read as broken English.
    say = (f"{gaps} animal/level cell{'s' if gaps != 1 else ''} under the target of {t}"
           if gaps else f"every animal at or over the target of {t} at every level")
    return (f"<b>{esc(label)} coverage</b> <span style='{QUIET}'>annotated sections per "
            f"animal and atlas level; {say} (Set up &gt; Annotation)</span>"
            f"<table cellspacing='0' style='margin-top:2px'><tr><th></th>{head}</tr>"
            + "".join(body) + "</table>")


#: The least height the slide list on Set up > Slides is given.
SLIDES_TABLE_MIN = 300


def _group_label(text):
    """A small bold label over one group of buttons on Set up > Slides."""
    lab = QLabel(text)
    lab.setFont(T.font(13, QFont.DemiBold))
    lab.setContentsMargins(0, 6, 0, 0)
    return lab


def coverage_words(covs):
    """The Coverage button's label: how many animal/level cells, over every
    pass, are under the target."""
    gaps = sum(len(c.get("under") or ()) for c in covs if c)
    if not gaps:
        return "Coverage: every cell at target"
    return f"Coverage: {gaps} animal/level cell{'s' if gaps != 1 else ''} under target"


#: The least height the curator page is given on the Curate screen.
CURATOR_MIN_HEIGHT = 320

#: What the line under the curator used to say, now in its (i).
SAVED_NOTE = ("<p>Your work on these pages is saved into the project as you go, so closing "
              "the app loses nothing. Export is what hands the decisions to the stages "
              "that come after.</p>")


def marks(st):
    if st.unblinds:
        return "⚠ unblinds"
    if st.operator:
        return "✎ you decide"
    return ""


class StageListScreen(QWidget):
    """A screen that is a list of stages under sub-headings, with Run all remaining."""

    run_requested = Signal(list)            # stage ids, in order
    open_requested = Signal(str)            # a curator stage id
    options_changed = Signal(str, dict)     # stage id, {flag: value}
    goto = Signal(str)                      # a screen id
    cut_k_applied = Signal(str)             # the message, once positivity.cut_k changed

    def __init__(self, screen, parent=None):
        super().__init__(parent)
        self.screen = screen
        self.rows = {}
        self._project = None
        # The whole screen scrolls, header included: on a laptop at 614 px a
        # fixed header plus a separate list squeezes both until words overlap.
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(*PAGE_MARGINS)
        lay.setSpacing(8)
        lay.addWidget(ScreenHeader(screen))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(_scroll(page))

        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.run_all = QPushButton("Run all remaining")
        IC.decorate(self.run_all, "play_arrow")
        self.run_all.setObjectName(f"runAll_{screen.sid}")
        self.run_all.setMinimumHeight(34)
        T.mark(self.run_all, kind="primary")
        self.run_all.clicked.connect(self._run_all)
        bar.addWidget(self.run_all)
        bar.addWidget(InfoButton(
            "Run all remaining",
            "<p>Runs, in order, every stage on this screen whose results are not there "
            "yet. Stages this study does not use, stages that run outside the app, "
            "repairs and the unblinding stage are left out.</p>"
            "<p>It stops at the first failure, and it never runs past a place where you "
            "decide: a stage that needs a page you have not exported yet waits, along "
            "with everything after it.</p>"
            "<p>The project is saved automatically before the first stage starts.</p>"))
        self.plan_note = QLabel("")
        self.plan_note.setWordWrap(True)
        self.plan_note.setStyleSheet(QUIET)
        bar.addWidget(self.plan_note, 1)
        lay.addLayout(bar)

        # The amber notice: older results that need measuring again. Dismiss
        # hides it for this session only; it comes back if the app restarts and
        # the results are still old, because the reminder is the point.
        self.notice_box = QFrame()
        self.notice_box.setObjectName("notice")
        nl = QHBoxLayout(self.notice_box)
        nl.setContentsMargins(14, 10, 10, 10)
        ncol = QVBoxLayout()
        ncol.setSpacing(2)
        self.notice_head = QLabel("These results are older than the ROI fixes.")
        f = self.notice_head.font()
        f.setBold(True)
        self.notice_head.setFont(f)
        ncol.addWidget(self.notice_head)
        self.notice = QLabel("")
        self.notice.setWordWrap(True)
        ncol.addWidget(self.notice)
        nl.addLayout(ncol, 1)
        self.dismiss_btn = QPushButton("Dismiss")
        T.mark(self.dismiss_btn, kind="small")
        self.dismiss_btn.clicked.connect(self._dismiss)
        nl.addWidget(self.dismiss_btn, 0, Qt.AlignTop)
        self.notice_box.setVisible(False)
        self._dismissed = None
        lay.addWidget(self.notice_box)
        # Results quotes what an absolute positivity rate can claim: 06c's
        # limitation, which names the "Reagent controls" sheet once the study
        # has a no-primary reagent control measured (results/reagent_controls.csv).
        self.limitation = None
        if screen.sid == "results":
            self.limitation = QLabel("")
            self.limitation.setWordWrap(True)
            self.limitation.setTextFormat(Qt.RichText)
            self.limitation.setStyleSheet(QUIET)
            lay.addWidget(self.limitation)
            self._add_cut_check(lay)
        self._plan = []
        # All stages spans the whole pipeline, unblinding included; running all of
        # it from one button is not something to offer.
        self._offers_run_all = screen.sid != "all"
        for i in range(bar.count()):
            item = bar.itemAt(i).widget()
            if item is not None and item is not self.plan_note:
                item.setVisible(self._offers_run_all)

        body = QVBoxLayout()
        body.setContentsMargins(0, 0, 0, 12)
        body.setSpacing(0)
        for heading, text, ids in screen.visible_parts():
            if heading:
                body.addWidget(PartHeader(heading, text))
            # Each part's rows sit together on one card, divided by soft lines.
            card = QFrame()
            card.setObjectName("card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(1, 1, 1, 1)
            cl.setSpacing(0)
            for sid in ids:
                st = S.BY_ID[sid]
                folder = W.FOLDERS.get(sid) or W.REPORTS.get(sid)
                row = StageRow(st, W.options_for(sid),
                               open_label=folder[0] if folder else None)
                row.run_clicked.connect(lambda s: self.run_requested.emit([s]))
                row.open_clicked.connect(self._open)
                row.goto_clicked.connect(self.goto.emit)
                row.options_changed.connect(self.options_changed.emit)
                self.rows[sid] = row
                cl.addWidget(row)
            row.set_last(True)
            body.addSpacing(6)
            body.addWidget(card)
        lay.addLayout(body)
        lay.addStretch(1)
        self._study = None

    def _open(self, sid):
        """A report opens here, in the system's viewer; anything else is the window's."""
        if sid in W.REPORTS:
            path = W.report_file(sid, self._study) if self._study is not None else None
            if path:
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))
            return
        self.open_requested.emit(sid)

    def show_limitation(self, out_root):
        """The limitation line on Results, from workflow.limitation_text."""
        if self.limitation is None:
            return
        import html
        text = html.escape(W.limitation_text(out_root))
        text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
        self.limitation.setText("<b>What a positivity rate can claim.</b> " + text)

    def _add_cut_check(self, layout):
        """The reagent k check on Results: each marker's suggested multiplier
        against the one in force, and the one way to apply it."""
        from PySide6.QtWidgets import QComboBox
        self.cut_box = QFrame()
        bl = QVBoxLayout(self.cut_box)
        bl.setContentsMargins(0, 4, 0, 4)
        bl.setSpacing(4)
        self.cut_text = QLabel("")
        self.cut_text.setWordWrap(True)
        self.cut_text.setTextFormat(Qt.RichText)
        self.cut_text.setStyleSheet(QUIET)
        bl.addWidget(self.cut_text)
        row = QHBoxLayout()
        self.cut_marker = QComboBox()
        self.cut_marker.setObjectName("cut_marker")
        row.addWidget(self.cut_marker)
        self.cut_btn = QPushButton("Use the suggested multiplier…")
        self.cut_btn.setObjectName("cut_apply")
        self.cut_btn.clicked.connect(lambda _checked=False: self.apply_cut_k())
        row.addWidget(self.cut_btn)
        self.cut_info = InfoButton("Reagent k check", cut_check_info)
        self.cut_info.setObjectName("info_cut_check")
        row.addWidget(self.cut_info)
        self.cut_why = QLabel("")
        self.cut_why.setWordWrap(True)
        self.cut_why.setStyleSheet(QUIET)
        row.addWidget(self.cut_why, 1)
        bl.addLayout(row)
        self.cut_box.setVisible(False)
        layout.addWidget(self.cut_box)
        self._cut_root = None
        self._cut_view = None

    def show_cut_check(self, out_root, project):
        """The k check panel, from results/reagent_cut_check.csv and the k in
        force in `project` (in memory, so an apply not yet saved shows)."""
        if getattr(self, "cut_box", None) is None:
            return
        import html
        self._project, self._cut_root = project, out_root
        cfg = project.cfg if project is not None else {}
        view = W.cut_check_view(out_root, cfg) if out_root else None
        # What the button applies is what this shows: the k and the check's
        # checksum as read now, never the file again at the click.
        self._cut_view = view
        self.cut_box.setVisible(view is not None)
        if view is None:
            return
        self.cut_text.setText(
            "<b>Reagent k check (provisional).</b> The multiplier the no-primary reagent "
            "controls suggest for each marker's positivity cut, against the one in force. "
            "Nothing changes it by itself.<br>"
            + "<br>".join(html.escape(ln) for ln in view["lines"]))
        current = self.cut_marker.currentText()
        self.cut_marker.clear()
        self.cut_marker.addItems(view["markers"])
        if current in view["markers"]:
            self.cut_marker.setCurrentText(current)
        self.cut_marker.setVisible(len(view["markers"]) > 1)
        writable = project is not None and not project.read_only
        self.cut_btn.setEnabled(bool(view["markers"]) and writable)
        why = view["why"] or ("" if writable else "the project is open read-only")
        self.cut_why.setText(why)
        self.cut_btn.setToolTip(why or "Set positivity.cut_k for the marker to the "
                                "suggested k; the dataset and results then run again.")

    def apply_cut_k(self):
        """Ask, then apply the chosen marker's suggested k (cut_apply)."""
        import cut_apply as CA
        from PySide6.QtWidgets import QInputDialog
        marker = self.cut_marker.currentText()
        view = self._cut_view or {}
        if not marker or self._project is None or marker not in view.get("ks", {}):
            return False
        k, now = view["ks"][marker], view["now"].get(marker)
        confirm = None
        if CA.unblinded(self._cut_root, self._project):
            text, ok = QInputDialog.getText(
                self, "Already unblinded",
                "This study is already unblinded: the groups are assigned (06b has "
                "joined them, or groups.by_animal is filled). A cut "
                "multiplier should be fixed before unblinding, and changing it now is "
                f"recorded as such.\n\nFor {marker}: suggested k {k:g}, k in force now "
                f"is {now:g}. To apply the suggested k anyway, type: {CA.CONFIRM_TEXT}")
            if not ok:
                return False
            confirm = text
        elif QMessageBox.question(
                self, "Use the suggested multiplier",
                f"Set the positivity cut multiplier for {marker} to the reagent k check's "
                f"suggested k {k:g}? The k in force now is {now:g}. The dataset and the "
                "results will be out of date and need running again.") != QMessageBox.Yes:
            return False
        ok, msg = CA.apply_suggested_k(self._project, self._cut_root, marker, confirm,
                                       shown_k=k, shown_sha=view.get("sha"))
        if not ok:
            QMessageBox.warning(self, "Multiplier not changed", msg)
            # Read the check again: after "changed since it was shown" the
            # panel then shows the check as it is, and the next click asks
            # about that one rather than being refused for good.
            self.show_cut_check(self._cut_root, self._project)
            return False
        self.cut_k_applied.emit(msg)
        self.show_cut_check(self._cut_root, self._project)
        return True

    def _run_all(self):
        if self._plan:
            self.run_requested.emit(list(self._plan))

    def _dismiss(self):
        self._dismissed = self.notice.text()
        self.notice_box.setVisible(False)

    def refresh(self, study, running, project, busy=False):
        block = project.block if project is not None else {}
        self._study = study
        self.show_limitation(getattr(study, "out_root", None))
        self.show_cut_check(getattr(study, "out_root", None), project)
        self._plan, held = W.run_plan(self.screen.sid, study)
        for sid, row in self.rows.items():
            st = S.BY_ID[sid]
            values = project.stage_options(sid) if project is not None else {}
            state, words = stage_status(st, study, running, held)
            ok, _ = W.applies(st, study)
            code, _name = W.split_title(st.title)
            if sid in W.HIDDEN:
                words = "Superseded"
            elif sid == "tune_detection" and state == "done":
                # The verdict is the point of the signal check: say it on the row.
                verdict = W.signal_words(study)
                if verdict:
                    words = f"{words}: {verdict}"
            action, goto = row_action(st, state, held)
            can_run = bool(st.script) and ok and not st.cli_reason() and not busy
            if state == "waiting" and goto is None:
                can_run = False             # its prerequisite has not finished
            # The step screens are the basic view: plain names, with the script
            # number and the pipeline's own name kept for All stages and
            # Instrument (under Advanced) and for the name's tooltip.
            advanced = self.screen in W.EXTRA
            row.refresh(title=W.display_title(st, study, technical=advanced),
                        code=code if advanced else "",
                        tip="" if advanced else technical_title(st, study),
                        plain=W.plain(st, study), status=words, state=state,
                        info_html=stage_info(st, study, block, values), mark=marks(st),
                        can_run=can_run, option_values=values, changed_count=len(values),
                        action=action, goto=goto, took=PR.last_run_words(block, sid),
                        # A folder to open once the stage has made something.
                        open_visible=((state == "done") if sid in W.FOLDERS else
                                      bool(W.report_file(sid, study)) if sid in W.REPORTS
                                      else None))
        self.run_all.setEnabled(bool(self._plan) and not busy)
        now = next((sid for sid, what in (running or {}).items()
                    if what == "running" and sid in self.rows), None)
        if now:
            self.plan_note.setText(f"Running: {W.display_title(S.BY_ID[now], study)}")
        elif self._plan or held:
            n = len(self._plan)
            text = f"{n} stage{'s' if n != 1 else ''} left to run"
            # Held behind your export, or behind a stage that has not run yet.
            you = sum(1 for w in held.values() if getattr(S.BY_ID.get(w), "operator", False))
            if you:
                text += f"; {you} wait{'s' if you == 1 else ''} for you"
            if len(held) - you:
                text += f"; {len(held) - you} wait{'s' if len(held) - you == 1 else ''} " \
                        "for earlier stages"
            self.plan_note.setText(text + ".")
        else:
            self.plan_note.setText("Nothing left to run here.")
        shown = W.notices(self.screen.sid, study)
        text = "\n\n".join(shown)
        self.notice.setText(text)
        if not shown:
            self._dismissed = None
        self.notice_box.setVisible(bool(shown) and text != self._dismissed)


def share_state(study):
    """(visible, reason it cannot send or None) for "Share with the dataset"."""
    import ls_training as TR
    cfg = getattr(study, "cfg", None) or {}
    on, _url, _code = TR.settings(cfg)
    if not on:
        return False, None
    reason = TR.why_not(cfg)
    if reason:
        return True, reason
    if not TR.pending(study.out_root):
        return True, ("Nothing new to share. Examples are saved when the outlines are "
                      "exported (Done: export and go to Measure).")
    return True, None


class CurateScreen(QWidget):
    """The decision points as tabs, with the curator page under them."""

    run_requested = Signal(list)
    options_changed = Signal(str, dict)
    goto = Signal(str)

    def __init__(self, curator_view, parent=None):
        super().__init__(parent)
        self.curator = curator_view
        self.sids = []
        self.current = None
        # Inside a scroll area: on a screen too short for the header, the
        # buttons and CURATOR_MIN_HEIGHT of page, the screen scrolls rather
        # than squeezing the page to nothing.
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        inner = QWidget()
        inner.setObjectName("curateBody")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(*PAGE_MARGINS)
        outer.addWidget(_scroll(inner))
        lay.addWidget(ScreenHeader(W.CURATE))

        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.currentChanged.connect(self._tab_changed)
        lay.addWidget(self.tabs)

        self.row_holder = QVBoxLayout()
        lay.addLayout(self.row_holder)
        self.rows = {}
        for sid in ("atlas_reframe", "roi_curator", "count_check"):
            row = StageRow(S.BY_ID[sid], W.options_for(sid))
            row.open_btn.setVisible(False)
            row.run_clicked.connect(lambda s: self.run_requested.emit([s]))
            row.goto_clicked.connect(self.goto.emit)
            row.options_changed.connect(self.options_changed.emit)
            row.set_last(True)
            row.setVisible(False)
            self.rows[sid] = row
            self.row_holder.addWidget(row)

        # The ROI curator's passes (the second marker's under `paired`) and how
        # far each animal's curation reaches across the brain levels.
        self.passes = QLabel("")
        self.passes.setWordWrap(True)
        self.passes.setVisible(False)
        counts = QHBoxLayout()
        counts.addWidget(self.passes, 1)
        # The coverage tables sit behind a button that says how many cells are
        # under the target: open, they took the curator page's height on a laptop.
        self.coverage_btn = QToolButton()
        self.coverage_btn.setObjectName("coverageButton")
        self.coverage_btn.setCheckable(True)
        self.coverage_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.coverage_btn.setArrowType(Qt.RightArrow)
        self.coverage_btn.setToolTip("Annotated sections per animal and atlas level, against "
                                     "the target in Set up > Annotation")
        self.coverage_btn.toggled.connect(self._show_coverage)
        self.coverage_btn.setVisible(False)
        counts.addWidget(self.coverage_btn, 0, Qt.AlignTop)
        lay.addLayout(counts)
        self._cov_has = False
        self.coverage = QLabel("")
        self.coverage.setTextFormat(Qt.RichText)
        self.coverage_area = _scroll(self.coverage)
        self.coverage_area.setMaximumHeight(150)
        self.coverage_area.setVisible(False)
        lay.addWidget(self.coverage_area)

        actions = QHBoxLayout()
        self.decision = QLabel("")
        self.decision.setWordWrap(True)
        actions.addWidget(self.decision, 1)
        self.help = InfoButton("How to use this page", "")
        actions.addWidget(self.help)
        self.continue_btn = QPushButton("Continue Prepare")
        IC.decorate(self.continue_btn, "play_arrow")
        self.continue_btn.setToolTip("Run what is left of Prepare now that your decisions "
                                     "are exported")
        self.continue_btn.clicked.connect(lambda: self.goto.emit("prepare:run"))
        actions.addWidget(self.continue_btn)
        self.import_btn = QPushButton("Bring in browser exports")
        IC.decorate(self.import_btn, "move_to_inbox")
        self.import_btn.setToolTip(W.plain(S.BY_ID["import_curation"]))
        self.import_btn.clicked.connect(lambda: self.run_requested.emit(["import_curation"]))
        actions.addWidget(self.import_btn)
        lay.addLayout(actions)
        # The page gets what is left, and never less than this: under it the
        # sections and plates cannot be worked on. A screen too short for it
        # scrolls (the scroll area round this screen), it does not squeeze.
        self.curator.setMinimumHeight(CURATOR_MIN_HEIGHT)
        lay.addWidget(self.curator, 1)
        self._study = None

        # Done: the one way on from the ROI curator. It presses the page's own
        # Export, so the decisions the next phase reads are the ones on screen
        # now, then goes to Measure once the regions file has landed. The button
        # lives in the curator's own bar, which keeps it beside the page when the
        # page has its own window.
        self.curator.done_requested.connect(self._finish)
        self.curator.share_requested.connect(
            lambda: self.run_requested.emit(["share_training"]))
        self.curator.pictures_requested.connect(
            lambda: self.run_requested.emit(["roi_pictures"]))
        # Scissors: Apply cuts runs 04y and the preparation after it (split_chain);
        # the button follows the cuts key as the page saves it.
        self.curator.cuts_requested.connect(
            lambda: self._study and self.run_requested.emit(W.split_chain(self._study)))
        self.curator.key_saved.connect(self._cuts_saved)
        self.curator.exported.connect(self._landed)
        self._waiting = False
        self._timeout = QTimer(self)
        self._timeout.setSingleShot(True)
        self._timeout.setInterval(20000)
        self._timeout.timeout.connect(self._export_timed_out)

    #: Set by the main window: whether a stage is running now.
    busy = staticmethod(lambda: False)
    _cuts_seen = None

    def _cuts_saved(self, key):
        if key == W.SPLIT.CURATOR_KEY and self.current == "roi_curator" and self._study:
            out = self._study.out_root
            # A cut just confirmed in the page is made at once (04y and the
            # preparation after it); the page reloads with the halves. While a
            # stage runs it waits, and Apply cuts stays on offer.
            go, self._cuts_seen = W.auto_cuts(out, self._cuts_seen)
            if go and not self.busy():
                self.run_requested.emit(W.split_chain(self._study))
            self.curator.set_cuts(W.cuts_pending(out))

    # ---- finishing ----------------------------------------------------------

    def _finish(self):
        if self.current != "roi_curator" or self._waiting:
            return
        self._waiting = True
        self._outlines_due = True
        # A page built before the outlines writes no tissue_outlines file; the
        # flag must not wait for a later plain Export.
        QTimer.singleShot(120000, lambda: setattr(self, "_outlines_due", False))
        self.curator.done_btn.setEnabled(False)
        self.decision.setText("Exporting your decisions...")
        self.curator.run_export(self._export_started)

    def _export_started(self, ok):
        if not ok:
            self._stop_waiting(
                f"<span style='color:{COLOUR['waiting']}'>Could not export:</span> the "
                "annotation page is not loaded. Build it on Prepare, then try again.")
            return
        self._timeout.start()

    def _landed(self, path):
        # The outlines file is the export's last: once it lands, 04s carries
        # the outlines to the slide (and saves training examples when that is
        # switched on). Only after Done, never after a plain Export.
        if (os.path.basename(path).startswith("tissue_outlines")
                and getattr(self, "_outlines_due", False)):
            self._outlines_due = False
            if S.BY_ID.get("export_outlines") is not None:
                self.run_requested.emit(["export_outlines"])
            return
        # exportCsv writes three files; the regions file is the one Measure reads.
        if not self._waiting or not os.path.basename(path).startswith("roi_regions"):
            return
        self._stop_waiting(None)
        self.curator.put_back()
        self.goto.emit("measure")

    def _export_timed_out(self):
        self._stop_waiting(
            f"<span style='color:{COLOUR['waiting']}'>The export did not arrive.</span> "
            "Press Export in the page, then Done again.")

    def _stop_waiting(self, words):
        self._waiting = False
        if words:
            self._outlines_due = False      # the export failed: a later plain Export runs nothing
        self._timeout.stop()
        self.curator.done_btn.setEnabled(True)
        self._update_actions()
        if words:
            self.decision.setText(words)

    def _show_coverage(self, on):
        self.coverage_btn.setArrowType(Qt.DownArrow if on else Qt.RightArrow)
        self.coverage_area.setVisible(bool(on) and self._cov_has)

    def _tab_changed(self, i):
        if 0 <= i < len(self.sids):
            self.show_curator(self.sids[i], select=False)

    def show_curator(self, sid, select=True):
        """Bring one curator's page up. A hidden one (04k) loads without a tab."""
        self.current = sid
        if select and sid in self.sids:
            self.tabs.blockSignals(True)
            self.tabs.setCurrentIndex(self.sids.index(sid))
            self.tabs.blockSignals(False)
        st = S.BY_ID[sid]
        for k, row in self.rows.items():
            row.setVisible(k == sid)
        self.curator.show_page(st.curator, W.display_title(st, self._study))
        self._update_actions()

    def _update_actions(self):
        sid, study = self.current, self._study
        if not sid or study is None:
            return
        self.help.set_body(W.CURATOR_HELP.get(sid, W.plain(S.BY_ID[sid], study))
                           + SAVED_NOTE + CIT.evidence_html("stage:" + sid))
        self.help.title = W.display_title(S.BY_ID[sid], study)
        latest = W.decision_file(sid, study)
        if sid in W.DECISION_FILES:
            if latest:
                where = (os.path.relpath(latest, study.out_root)
                         if latest.startswith(study.out_root) else latest)
                then = " Measure can now run." if sid == "roi_curator" else ""
                self.decision.setText(
                    f"<span style='color:{COLOUR['done']}'>● Exported and handed on.</span>"
                    f"{then} <span style='{QUIET}'>{esc(where)}</span>")
            else:
                self.decision.setText(
                    f"<span style='color:{COLOUR['waiting']}'>● Waiting for your "
                    "export.</span> Decide in the page, then press Export.")
        else:
            self.decision.setText(W.plain(S.BY_ID[sid], study))
        roi = sid == "roi_curator"
        passes = passes_html(study) if roi else ""
        self.passes.setText(passes)
        self.passes.setVisible(bool(passes))
        tables = [coverage_html(W.coverage(study, m), study.marker_label(m))
                  for m, _c in (W.curation_passes(study) if roi else [])]
        tables = [t for t in tables if t]
        self.coverage.setText("<br>".join(tables))
        self._cov_has = bool(tables)
        self.coverage_btn.setVisible(self._cov_has)
        if tables:
            self.coverage_btn.setText(coverage_words(
                [W.coverage(study, m) for m, _c in W.curation_passes(study)]))
        self._show_coverage(self.coverage_btn.isChecked())
        self.continue_btn.setVisible(sid == "atlas_reframe")
        self.continue_btn.setEnabled(bool(latest))
        self.import_btn.setVisible(sid == "roi_curator")
        T.mark(self.continue_btn, kind="primary" if latest else "")
        self.curator.set_share(*share_state(study) if sid == "roi_curator" else (False,))
        self.curator.set_pictures(sid == "roi_curator")
        self.curator.set_cuts(sid == "roi_curator" and W.cuts_pending(study.out_root))
        if sid == "roi_curator":
            self.curator.set_done(
                "Done: export and go to Measure",
                "Exports your regions, plates and exclusions, then opens Measure to "
                "place them on the slides and count nuclei")
        else:
            self.curator.set_done("")

    def refresh(self, study, running, project, busy=False):
        self._study = study
        wanted = W.curators(study)
        if wanted != self.sids:
            self.tabs.blockSignals(True)
            while self.tabs.count():
                self.tabs.removeTab(0)
            for sid in wanted:
                self.tabs.addTab(W.display_title(S.BY_ID[sid], study))
            self.sids = wanted
            self.tabs.blockSignals(False)
        block = project.block if project is not None else {}
        for i, sid in enumerate(self.sids):
            mark = "✓ " if W.curator_finished(sid, study) else ""
            self.tabs.setTabText(i, mark + W.display_title(S.BY_ID[sid], study))
        for sid, row in self.rows.items():
            st = S.BY_ID[sid]
            values = project.stage_options(sid) if project is not None else {}
            state, words = stage_status(st, study, running)
            row.refresh(title=W.display_title(st, study), code="",
                        tip=technical_title(st, study), plain=W.plain(st, study),
                        status=words, state=state, info_html=stage_info(st, study, block, values),
                        mark="", can_run=not busy, option_values=values,
                        changed_count=len(values))
        self._update_actions()

    def ensure_page(self):
        """Load a curator the first time the screen is shown, not at start-up.

        The ROI curator is a large page; loading it before anyone asks for it
        slowed every launch.
        """
        if self.current is None and self.sids and self._study is not None:
            first = next((s for s in self.sids if s not in W.OPTIONAL_CURATORS
                          and not W.decided(s, self._study)), self.sids[0])
            self.show_curator(first)


class HomeScreen(QWidget):
    """Where the study stands, and the one thing to do next."""

    goto = Signal(str)
    action = Signal(str)        # "switch", "open", "new", "copy", "history"

    STEP_IDS = ["setup", "prepare", "curate", "measure", "results"]

    def __init__(self, parent=None):
        super().__init__(parent)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(*PAGE_MARGINS)
        top = QHBoxLayout()
        top.addWidget(ScreenHeader(W.HOME), 1)
        mark = QLabel()
        mark.setObjectName("appLogo")
        mark.setPixmap(T.logo(88))
        mark.setAccessibleName("The Great IHC Leap Forward logo")
        top.addWidget(mark, 0, Qt.AlignTop | Qt.AlignRight)
        lay.addLayout(top)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(_scroll(page))

        self.project_line = QLabel("")
        self.project_line.setWordWrap(True)
        self.project_line.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.project_line)

        card = QFrame()
        card.setObjectName("nextUp")
        cl = QHBoxLayout(card)
        cl.setContentsMargins(16, 12, 16, 12)
        cl.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(4)
        head = QLabel("Next up")
        head.setObjectName("nextUpLabel")
        col.addWidget(head)
        self.next_text = QLabel("")
        self.next_text.setWordWrap(True)
        self.next_text.setFont(T.font(16))
        col.addWidget(self.next_text)
        cl.addLayout(col, 1)
        cl.addWidget(InfoButton("Next up", "<p>The single next thing to do, worked out "
                                "from what is already in the output folder: unfinished "
                                "Set up first, then Prepare, then any page waiting "
                                "for your export, then Measure and Results.</p>"))
        self.next_btn = QPushButton("Go")
        self.next_btn.setMinimumWidth(90)
        self.next_btn.setMinimumHeight(36)
        T.mark(self.next_btn, kind="primary")
        self.next_btn.clicked.connect(lambda: self.goto.emit(self._next_target))
        cl.addWidget(self.next_btn)
        lay.addWidget(card)
        self._next_target = "home"

        grid = QGridLayout()
        grid.setColumnStretch(2, 1)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        self.bars, self.counts = {}, {}
        for r, sid in enumerate(self.STEP_IDS):
            scr = W.SCREENS[sid]
            name = QLabel(f"<b>{r + 1}. {scr.title}</b>")
            grid.addWidget(name, r, 0)
            grid.addWidget(InfoButton(scr.title, scr.info), r, 1)
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setMaximumHeight(10)
            grid.addWidget(bar, r, 2)
            count = QLabel("")
            count.setStyleSheet(QUIET)
            count.setMinimumWidth(120)
            grid.addWidget(count, r, 3)
            btn = QPushButton("Open")
            IC.decorate(btn, "open_in_new")
            T.mark(btn, kind="small")
            btn.clicked.connect(lambda _=False, s=sid: self.goto.emit(s))
            grid.addWidget(btn, r, 4)
            self.bars[sid], self.counts[sid] = bar, count
        lay.addSpacing(10)
        lay.addLayout(grid)

        lay.addWidget(PartHeader("Recent activity", "The last stages run in this project."))
        self.recent = QLabel("")
        self.recent.setWordWrap(True)
        self.recent.setTextFormat(Qt.RichText)
        lay.addWidget(self.recent)

        buttons = QHBoxLayout()
        self.tutorial_btn = QPushButton("Start the tutorial")
        IC.decorate(self.tutorial_btn, "menu_book")
        self.tutorial_btn.setObjectName("tutorialStart")
        self.tutorial_btn.setToolTip("Learn the app on a small demo study, step by step. "
                                     "Your own studies are not touched.")
        T.mark(self.tutorial_btn, kind="primary")
        self.tutorial_btn.clicked.connect(lambda: self.action.emit("tutorial"))
        buttons.addWidget(self.tutorial_btn)
        for key, label in (("switch", "Switch study…"), ("open", "Open project…"),
                           ("new", "New project…"), ("copy", "Export a copy…"),
                           ("history", "Project history…")):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, k=key: self.action.emit(k))
            buttons.addWidget(b)
        buttons.addStretch(1)
        lay.addSpacing(8)
        lay.addLayout(buttons)
        lay.addStretch(1)

    @staticmethod
    def _rows(path):
        try:
            with open(path, newline="", encoding="utf-8") as fh:
                return max(0, sum(1 for _ in csv.reader(fh)) - 1)
        except OSError:
            return None

    def refresh(self, study, project, setup_done, setup_total, busy=False,
                setup_missing=()):
        name = project.name if project is not None else "?"
        files = self._rows(os.path.join(study.out_root, "manifest", "manifest_files.csv"))
        scenes = self._rows(os.path.join(study.out_root, "manifest", "manifest_scenes.csv"))
        size = (f" · {files:,} slide files · {scenes:,} sections"
                if files is not None and scenes is not None else " · slides not read yet")
        markers = (", ".join(study.marker_label(i) for i in range(len(study.markers)))
                   or "none declared (Set up > Microscope and channels)")
        self.project_line.setText(
            f"<b>{esc(name)}</b>{size} · markers: {esc(markers)} · atlas: "
            f"{esc(study.atlas_source)}<br><span style='{QUIET}'>project file "
            f"{esc(project.path if project is not None else '')}<br>outputs "
            f"{esc(study.out_root)}</span>")

        target, words, _sid = W.next_up(study, setup_ok=setup_done >= setup_total,
                                        setup_missing=setup_missing)
        self._next_target = target + (":run" if target in ("prepare", "measure") else "")
        self.next_text.setText(words)
        self.next_btn.setText("Go")
        self.next_btn.setToolTip("Runs what is left there" if target in ("prepare", "measure")
                                 else "Opens that step")
        self.next_btn.setEnabled(target != "home" and not busy)

        for sid in self.STEP_IDS:
            if sid == "setup":
                done, total = setup_done, setup_total
            else:
                done, total = W.step_progress(sid, study)
            bar = self.bars[sid]
            bar.setMaximum(max(total, 1))
            bar.setValue(done)
            T.mark(bar, complete=bool(total) and done >= total)
            self.counts[sid].setText(W.progress_words(sid, done, total, study))

        runs = list(reversed((project.block.get("runs") if project is not None else None) or []))[:6]
        if not runs:
            self.recent.setText(f"<span style='{QUIET}'>Nothing has been run in this project "
                                "yet.</span>")
        else:
            lines = []
            for rec in runs:
                st = S.BY_ID.get(rec.get("stage"))
                title = W.display_title(st, study) if st else rec.get("stage")
                ok = rec.get("ok")
                colour = COLOUR["done"] if ok else COLOUR["failed"]
                when = (rec.get("ended") or "")[:16].replace("T", " ")
                took = W.duration_words(rec)
                lines.append(f"<span style='color:{colour}'>● {'ok' if ok else 'failed'}"
                             f"</span>&nbsp; {esc(title)} <span style='{QUIET}'>· {esc(when)}"
                             f"{' · ' + took if took else ''}</span>")
            self.recent.setText("<br>".join(lines))


def _same_folder(a, b):
    """True when two folder paths name the same folder (both must be given)."""
    if not a or not b:
        return False
    norm = lambda p: os.path.normcase(os.path.realpath(os.path.abspath(p)))   # noqa: E731
    return norm(a) == norm(b)


class StepsDialog(QDialog):
    """The one-time question for a study that ran an optional step before it had a switch."""

    def __init__(self, names, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Optional steps in this study")
        lay = QVBoxLayout(self)
        intro = QLabel(
            "This study was set up before the steps below had a switch, and has "
            "already run some or all of them. In new studies they are now "
            "<b>off</b> unless switched on, so say what this study should do.<br><br>"
            "<b>Keep on</b> changes nothing. <b>Unticked</b> switches the step off: the "
            "stages made from it are marked out of date, and its results change when "
            "they run again. You can change this later in Set up &gt; Optional steps.")
        intro.setWordWrap(True)
        intro.setTextFormat(Qt.RichText)
        lay.addWidget(intro)
        self.boxes = {}
        for name in names:
            box = QCheckBox("Keep on: " + W.ST.label(name))
            box.setChecked(True)
            box.setToolTip(W.ST.STEPS[name][3])
            line = QHBoxLayout()
            line.addWidget(box)
            if "steps." + name in _setting_paths():
                info = InfoButton(W.ST.label(name), lambda n=name: setting_info("steps." + n))
                info.setObjectName(f"info_step_{name}")
                line.addWidget(info)
            line.addStretch(1)
            lay.addLayout(line)
            hint = QLabel(W.ST.STEPS[name][3])
            hint.setWordWrap(True)
            hint.setStyleSheet(QUIET)
            lay.addWidget(hint)
            self.boxes[name] = box
        row = QHBoxLayout()
        later = QPushButton("Ask me later")
        later.clicked.connect(self.reject)
        row.addWidget(later)
        row.addStretch(1)
        save = QPushButton("Save")
        T.mark(save, kind="primary")
        save.setDefault(True)
        save.clicked.connect(self.accept)
        row.addWidget(save)
        lay.addLayout(row)

    def answer(self):
        return {name: box.isChecked() for name, box in self.boxes.items()}


class SetupScreen(QWidget):
    """Slides, then the study's settings as cards, each with Apply."""

    applied = Signal()
    logged = Signal(str)
    options_changed = Signal(str, dict)     # stage id, {flag: value}: the workbook

    def __init__(self, repo_root, importer, session, parent=None):
        super().__init__(parent)
        self.repo_root = repo_root
        self.session = session
        self.importer = importer
        self.forms = {}
        self.apply_btns = {}
        # Slide headers are read on a worker thread (slide_read.py): a slides
        # folder on a USB stick or OneDrive can take minutes, and on this
        # thread that greys the window out. What to do when the read lands is
        # kept here: fill the settings (Read settings), show the report, or both.
        import slide_read as SRD
        self.slide_read = SRD.SlideRead(self)
        self.slide_read.progress.connect(
            lambda k, n: self.detect_line.setText(SRD.words(k, n)))
        self.slide_read.finished.connect(self._slides_read)
        self.slide_read.failed.connect(
            lambda _src, why: self._read_failed("Could not read the slides: " + why))
        self._when_read = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(*PAGE_MARGINS)
        lay.addWidget(ScreenHeader(W.SETUP))
        adv = QHBoxLayout()
        self.advanced_line = QLabel(
            "Only what the slide files cannot tell the program is asked here. Pixel size, "
            "file names and channels are read from the slides; folders sit inside the "
            "output folder.")
        self.advanced_line.setWordWrap(True)
        self.advanced_line.setStyleSheet(QUIET)
        adv.addWidget(self.advanced_line, 1)
        self.advanced = QCheckBox("Show advanced settings")
        self.advanced.setChecked(self._advanced_on())
        self.advanced.toggled.connect(self._toggle_advanced)
        adv.addWidget(self.advanced)
        adv.addWidget(InfoButton(
            "Advanced settings",
            "<p>Settings with one right answer that the slide files give (pixel size, "
            "how the files are named, which channel is the counterstain, how the markers "
            "were scanned) are read from the files by <b>Read settings from the slides</b> "
            "on the Slides tab, and the folders for exports and pictures default to "
            "folders inside the output folder.</p><p>They are all still here: tick "
            "<b>Show advanced settings</b> to see and change them. A required setting that "
            "is still empty is always shown.</p>"))
        lay.addLayout(adv)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("setupTabs")
        lay.addWidget(self.tabs, 1)
        self._slides_tab = QWidget()
        sl = QVBoxLayout(self._slides_tab)
        top = QHBoxLayout()
        line = QLabel("Choose the folder your slide files are in, or pick individual "
                      "files. The table shows what each file name was read as; a red row "
                      "is a file no stage can use, and Read slide headers stops on it.")
        line.setWordWrap(True)
        line.setStyleSheet(QUIET)
        top.addWidget(line, 1)
        top.addWidget(InfoButton(
            "Slides",
            "<p>Choosing a folder only records where the slides are; nothing is moved. "
            "Picking separate files links them into one folder, which costs no space on "
            "the same drive. Copying is never done without showing the size first.</p>"
            "<p>A file name has to fit the pattern under <b>Slide file names</b>, or the "
            "file is invisible to every stage.</p>"))
        sl.addLayout(top)
        # Three groups, each under its own label, each row short enough for a
        # laptop: on one line the eight buttons were squeezed over each other.
        sl.addWidget(_group_label("From the slide files"))
        read = FlowLayout()
        self.detect_btn = QPushButton("Read settings from the slides")
        IC.decorate(self.detect_btn, "auto_fix_high")
        self.detect_btn.setObjectName("readSettings")
        self.detect_btn.setToolTip("Read pixel size, file names and channels from the slide "
                                   "files' headers and fill in the settings not yet set")
        self.detect_btn.clicked.connect(self.detect_from_slides)
        read.addWidget(self.detect_btn)
        self.report_btn = QPushButton("What the slides say…")
        self.report_btn.setToolTip("Everything the slide headers say, and what the app did with it")
        self.report_btn.clicked.connect(self.show_slide_report)
        read.addWidget(self.report_btn)
        # The confirm list New study opens: which slides or sections are
        # reagent controls (stained without the primary, isotype, unstained).
        self.reagent_btn = QPushButton("Negative reagent controls…")
        IC.decorate(self.reagent_btn, "science")
        import reagent_dialog as RDLG
        self.reagent_btn.setToolTip(
            "Confirm which slides or sections are negative reagent controls. "
            + RDLG.WHAT + " " + RDLG.USE)
        self.reagent_btn.clicked.connect(lambda _checked=False: self.show_reagent_controls())
        read.addWidget(self.reagent_btn)
        sl.addLayout(read)
        self.detect_line = QuietLabel("")
        self.detect_line.setVisible(False)
        self.detect_line.setWordWrap(True)
        self.detect_line.setStyleSheet(QUIET)
        sl.addWidget(self.detect_line)
        # The sampling workbook is 06b's --xlsx option, kept here too so it is
        # chosen, and checked, when the study is set up rather than first read
        # at Unblind. The check is 06b's own join (ls_sampling), writing nothing.
        import workbook_check as WC
        from widgets import FileField
        from widgets import SHEET_FILTER
        sl.addWidget(_group_label("Sampling sheet"))
        self.workbook_field = FileField("", button="Choose…", filter=SHEET_FILTER)
        self.workbook_field.edit.setPlaceholderText("(choose the sampling sheet)")
        self.workbook_field.valueChanged.connect(self._workbook_chosen)
        sl.addWidget(self.workbook_field)
        book = FlowLayout()
        self.paste_sheet_btn = QPushButton("Paste from clipboard")
        IC.decorate(self.paste_sheet_btn, "content_paste")
        self.paste_sheet_btn.setToolTip(
            "Copy the sheet's cells in Excel (header row included) and press this: the "
            "table is saved as '%s' in the study folder and chosen here" % "sampling sheet "
            "(pasted).tsv")
        self.paste_sheet_btn.clicked.connect(lambda _checked=False: self.paste_sheet())
        book.addWidget(self.paste_sheet_btn)
        self.match_sheet_btn = QPushButton("Match the sheet…")
        self.match_sheet_btn.setToolTip(
            "Say which column is the animal and which hold the treatment, checked against "
            "the animals in the slide file names as you choose")
        self.match_sheet_btn.clicked.connect(self.match_sheet)
        book.addWidget(self.match_sheet_btn)
        self.check_workbook_btn = QPushButton("Check workbook")
        IC.decorate(self.check_workbook_btn, "fact_check")
        self.check_workbook_btn.setToolTip(
            "Match the study's animals to the workbook the way Unblind will, without "
            "writing anything: how many get a group, which have no row, which are blank")
        self.check_workbook_btn.clicked.connect(self.check_workbook)
        book.addWidget(self.check_workbook_btn)
        self.manifest_btn = QPushButton("Slide manifest…")
        IC.decorate(self.manifest_btn, "list_alt")
        self.manifest_btn.setToolTip(
            "Every animal in the slides folder with its slide count and treatment, checked "
            "against the workbook: animals with no slides, slides with no workbook row, "
            "and animals with fewer slides than most")
        self.manifest_btn.clicked.connect(self.show_slide_manifest)
        book.addWidget(self.manifest_btn)
        sl.addLayout(book)
        self.workbook_line = QLabel("")
        self.workbook_line.setWordWrap(True)
        self.workbook_line.setStyleSheet(QUIET)
        sl.addWidget(self.workbook_line)
        # The groups from that workbook, for the Shotgun deck, which lays the
        # favourites out by treatment while the study is still being curated.
        # Which groups is asked, not left to be found: the window opens by
        # itself when the sheet is matched and once for a study made before it
        # existed (offer_shotgun), and this button opens it again. Choosing
        # groups writes `shotgun` and groups.order / groups.by_animal and
        # nothing else: curation, counting and every screen stay keyed by
        # animal, and the per-fish groups are never shown here, only how many
        # fish each has.
        sl.addWidget(_group_label("Treatment groups"))
        groups = QHBoxLayout()
        self.groups_btn = QPushButton("Shotgun groups…")
        IC.decorate(self.groups_btn, "slide_library")
        self.groups_btn.setToolTip(
            "Check the workbook, then choose which treatment groups the ROI annotation page's "
            "Shotgun deck puts side by side - or say the study is not using Shotgun")
        self.groups_btn.clicked.connect(self.load_groups)
        groups.addWidget(self.groups_btn)
        self.clear_groups_btn = QPushButton("Remove the groups")
        IC.decorate(self.clear_groups_btn, "delete")
        self.clear_groups_btn.setToolTip("Take the treatment groups out of the study again; "
                                         "the Shotgun deck turns off")
        self.clear_groups_btn.clicked.connect(self.clear_groups)
        groups.addWidget(self.clear_groups_btn)
        groups.addWidget(InfoButton(
            "Treatment groups before Unblind",
            "<p>The Shotgun deck in ROI annotation puts each treatment on its own half "
            "of the slide, so it needs the groups while you are still annotating. You are "
            "asked which groups when the sampling sheet is matched; <b>Shotgun "
            "groups…</b> asks again. Choosing them reads the same workbook, the same "
            "way, as Unblind does. With two treatment columns you choose the one to "
            "compare by; with more than two groups you choose which go on the slide.</p>"
            "<p><b>What sees the groups:</b> the Shotgun deck's layout, and the order "
            "05c measures sections in (so a part-finished run is balanced; the counts "
            "are the same either way). <b>What stays blind:</b> the annotated sections, "
            "plates and ROIs, every count and threshold, and this screen, which shows "
            "only how many fish each group has. Results are joined to the groups at "
            "Unblind (06b), as before.</p>"
            "<p>After choosing, press <b>Build page</b> on the ROI annotation page so its "
            "Shotgun buttons turn on. <b>Remove the groups</b> makes the study blind "
            "again and turns Shotgun off. A copy shared as blinded never carries the "
            "groups: whoever opens it is asked for them.</p>"))
        groups.addStretch(1)
        sl.addLayout(groups)
        self.groups_line = QLabel("")
        self.groups_line.setWordWrap(True)
        self.groups_line.setStyleSheet(QUIET)
        sl.addWidget(self.groups_line)
        self._load_groups_after_check = False
        self.workbook_check = WC.WorkbookCheck(self)
        self.workbook_check.finished.connect(self._workbook_checked)
        import slide_manifest_dialog as SMD
        self.manifest_job = SMD.ManifestJob(self)
        self.manifest_job.finished.connect(self._slide_manifest_ready)
        self._sync_report_btn()
        self.current = QLabel("")
        self.current.setWordWrap(True)
        self.current.setTextFormat(Qt.RichText)
        sl.addWidget(self.current)
        # The slide table needs room to be read; the tab scrolls to give it.
        importer.setMinimumHeight(max(importer.minimumHeight(), SLIDES_TABLE_MIN))
        sl.addWidget(importer, 1)
        self.tabs.addTab(_scroll(self._slides_tab), "Slides")
        self.build()

    def build(self):
        """(Re)make the settings cards from the open project."""
        import ls_config as LC
        from config_dialog import SettingsForm
        self._sync_report_btn()
        project = self.session.project
        self.workbook_field.setValue(project.stage_options("join_sampling").get("--xlsx", ""))
        self.workbook_field.setEnabled(not project.read_only)
        self.match_sheet_btn.setEnabled(not project.read_only)
        self.paste_sheet_btn.setEnabled(not project.read_only)
        self._sync_groups()
        while self.tabs.count() > 1:
            w = self.tabs.widget(1)
            self.tabs.removeTab(1)
            w.deleteLater()
        self.forms = {}
        self.apply_btns = {}
        project = self.session.project
        advanced = self.advanced.isChecked()
        empty = {k.path for k in LC.SPEC
                 if k.required and project.get(k.path) in (None, "")}
        for sid, title, intro, keys in W.setting_sections(LC.dialog_fields(), advanced,
                                                          empty):
            page = QWidget()
            pl = QVBoxLayout(page)
            head = QHBoxLayout()
            text = QLabel(intro)
            text.setWordWrap(True)
            text.setStyleSheet(QUIET)
            head.addWidget(text, 1)
            pl.addLayout(head)
            form = SettingsForm(self.repo_root, project=project,
                                keys=[k.path for k in keys], parent=page,
                                headings=W.SECTION_HEADINGS,
                                channel_tools=(sid == "imaging"), advanced=advanced)
            form.setEnabled(not project.read_only)
            pl.addWidget(_scroll(form), 1)
            if sid == "atlas":
                self._add_fiji_row(pl, project)
                self._add_atlas_fix_row(pl, project)
            if sid == "steps":
                self._add_auto_steps(pl)
            if sid == "detection":
                self._add_auto_tuned(pl, project)
                self._add_cut_k_table(pl, project)
            foot = QHBoxLayout()
            status = QLabel("")
            status.setWordWrap(True)
            status.setStyleSheet(QUIET)
            foot.addWidget(status, 1)
            apply_btn = QPushButton("Apply")
            apply_btn.setMinimumWidth(96)
            T.mark(apply_btn, kind="primary")
            apply_btn.setEnabled(not project.read_only)
            apply_btn.clicked.connect(lambda _=False, s=sid: self.apply(s))
            foot.addWidget(apply_btn)
            pl.addLayout(foot)
            self.forms[sid] = (form, status, title)
            self.apply_btns[sid] = apply_btn
            form.edited.connect(lambda s=sid: self._sync_apply(s, edited=True))
            self.tabs.addTab(page, title)
        self.update_marks()

    def _sync_apply(self, sid, edited=False):
        """Grey a card's Apply out as "Applied" while it has nothing to apply.

        An edit brings it back; an edit that puts every value back as it was
        greys it out again. A read-only study keeps it greyed as plain Apply.
        """
        btn = self.apply_btns.get(sid)
        if btn is None:
            return
        form, status, _title = self.forms[sid]
        if self.session.project.read_only:
            btn.setText("Apply")
            btn.setEnabled(False)
            return
        pending = form.pending()
        show_applied(btn, not pending,
                     why="Everything on this tab is applied. Change a setting to apply again.")
        if edited and pending and status.text().startswith("Applied"):
            status.setText("")

    def _sync_applies(self):
        for sid in self.apply_btns:
            self._sync_apply(sid)

    @staticmethod
    def _advanced_on():
        import ls_config as LC
        return bool(LC.read_settings().get("setup_advanced"))

    def _toggle_advanced(self, on):
        import ls_config as LC
        try:
            LC.write_settings({"setup_advanced": bool(on)})
        except OSError:
            pass
        current = self.tabs.currentIndex()
        self.build()
        self.tabs.setCurrentIndex(min(current, self.tabs.count() - 1))

    def _slide_report(self):
        """(summary, full-file path or None): the study's, else read from the folder."""
        project = self.session.project
        block = project.get("project") or {}
        out_root = project.get("out_root")
        full = os.path.join(out_root, "slide_metadata.json") if out_root else None
        if full and not os.path.isfile(full):
            full = None
        kept = block.get("slides")
        if kept:
            if _same_folder(kept.get("source_dir"), project.get("source_dir")):
                return kept, full
            # Read from another slides folder (or before the folder was recorded):
            # its full file describes that folder too.
            full = None
        import autodetect as AD
        found = AD.cached(project.get("source_dir"))
        if found and found.report:
            summary = {k: v for k, v in found.report.items() if k != "fields"}
            summary["notes"], summary["problems"] = list(found.notes), list(found.problems)
            return summary, full
        return None, full

    def _sync_report_btn(self):
        project = self.session.project
        source = project.get("source_dir")
        self.report_btn.setEnabled(bool((project.get("project") or {}).get("slides")
                                        or (source and os.path.isdir(source))))

    def show_slide_report(self):
        """The report window; when the folder has to be read first, once it is."""
        import autodetect as AD
        project = self.session.project
        if not (project.get("project") or {}).get("slides") \
                and not AD.is_cached(project.get("source_dir")):
            self._read_slides(report=True)
            return None
        return self._open_report()

    def _open_report(self):
        import slide_report as SR
        report, full = self._slide_report()
        if not report:
            self.detect_line.setText("No slide file in the slides folder could be read.")
            return None
        dlg = SR.SlideReportDialog(report, full, self)
        dlg.exec()
        return dlg

    def detect_from_slides(self, quiet=False):
        """Read the slide headers and fill in every setting the study has not set.

        Never overwrites: a value already set stays, and where the files say
        something else the difference is shown for a person to judge. The
        headers are read in the background; the settings are filled in when
        they land (_slides_read).
        """
        project = self.session.project
        source = project.get("source_dir")
        if not source or not os.path.isdir(source):
            self.detect_line.setText("Choose the slides folder first.")
            return None
        if project.read_only:
            return None
        self._read_slides(fill=True, quiet=quiet)
        return None

    def _read_slides(self, fill=False, report=False, quiet=False):
        """Start (or join) the background read of the study's slides folder.

        A second click while the same folder is being read joins that read
        rather than starting another; a read of a folder the study no longer
        points at is dropped when it lands.
        """
        project = self.session.project
        source = project.get("source_dir")
        want = self._when_read if self.slide_read.busy else None
        if want is None or want["project"] is not project or want["source"] != source:
            want = {"project": project, "source": source,
                    "fill": False, "report": False, "quiet": True}
        want["fill"] |= fill
        want["report"] |= report
        want["quiet"] &= quiet or not fill
        self._when_read = want
        if self.slide_read.start(source, fresh=want["fill"]):
            self.detect_line.setText("Reading the slides…")

    def _read_failed(self, words):
        self._when_read = None
        self.detect_line.setText(words)

    def _slides_read(self, source, found):
        want, self._when_read = self._when_read, None
        project = self.session.project
        if (not want or want["project"] is not project
                or not _same_folder(project.get("source_dir"), source)):
            return                      # the study or its folder changed meanwhile
        if found is None:
            self.detect_line.setText("Choose the slides folder first.")
            return
        if want["fill"] and not project.read_only:
            self._apply_detection(found, want["quiet"])
        else:
            self.detect_line.setText("")
        if want["report"]:
            self._open_report()

    def _apply_detection(self, found, quiet):
        """What detect_from_slides did with the headers once read (unchanged)."""
        import autodetect as AD
        project = self.session.project
        source = project.get("source_dir")
        if found.report and project.get("out_root"):
            project.note_slides(found.report, found.notes, found.problems, AD.REPORT_FILE,
                                source)
            AD.write_report(project.get("out_root"), found)
            self.session.touch()
        self._sync_report_btn()
        fills = AD.fill(project.cfg, found)
        for key, value in fills.items():
            project.set(key, value, by="read from the slides")
        differ = AD.compare(project.cfg, found)
        if fills:
            self.session.touch()
            self.build()
            self.applied.emit()
            self.logged.emit("settings read from the slides: " + ", ".join(sorted(fills)))
        lines = found.lines()
        if fills:
            lines.append("Filled in: %s." % ", ".join(sorted(fills)))
        else:
            lines.append("Nothing new to fill in: every setting the files give is already set.")
        for key, mine, theirs in differ:
            if key == "acquisition.markers":
                lines.append("The markers are named %s, but the scans name their marker "
                             "channel %s, so pairing cannot match them. In Microscope and "
                             "channels > Channels and markers, use the scan names and write "
                             "the antibody under 'What it stains'."
                             % (", ".join(map(str, mine)), ", ".join(theirs)))
                continue
            lines.append("The study says %s = %s, the files say %s. Check it under "
                         "Show advanced settings." % (key, mine, theirs))
        self.detect_line.setText(lines[0] + (" " + lines[-1] if len(lines) > 1 else ""))
        if not quiet:
            QMessageBox.information(self, "Read from the slides", "\n\n".join(lines))
        return found

    def _workbook_chosen(self, path):
        """Keep the workbook as 06b's --xlsx, as the Unblind question does."""
        values = dict(self.session.project.stage_options("join_sampling"))
        values["--xlsx"] = path
        self.workbook_line.setText("")
        self.options_changed.emit("join_sampling", values)

    def paste_sheet(self, text=None):
        """Save the table on the clipboard as the study's sampling sheet and choose it.

        `text` is for tests; otherwise the clipboard is read. The table is kept
        as a .tsv in the study folder (ls_sampling.PASTED_NAME), so 06b reads
        the same file Set up checked. Returns the path, or None.
        """
        import ls_sampling as SAMPLING
        project = self.session.project
        if project.read_only:
            return None
        if text is None:
            from PySide6.QtWidgets import QApplication
            text = QApplication.clipboard().text()

        def say(words, failed=False):
            self.workbook_line.setText(words)
            self.workbook_line.setStyleSheet(f"color:{COLOUR['failed']}" if failed else QUIET)

        try:
            rows = SAMPLING.parse_text(text)
        except ValueError as exc:
            say("The clipboard does not hold a table: %s. Select the cells in Excel, "
                "header row included, copy them and press Paste again." % exc, True)
            return None
        folder = project.folder()
        if not folder:
            say("Save the study first: the pasted sheet is kept in the study folder.", True)
            return None
        path = os.path.join(folder, SAMPLING.PASTED_NAME)
        if os.path.exists(path) and QMessageBox.question(
                self, "Replace the pasted sheet?",
                "%s is already there. Replace it with the table on the clipboard?" % path
        ) != QMessageBox.Yes:
            return None
        try:
            SAMPLING.write_text(path, rows)
        except OSError as exc:
            say("Could not save the pasted sheet: %s" % exc, True)
            return None
        self.workbook_field.setValue(path)
        self._workbook_chosen(path)
        width = max(max(r) + 1 for r in rows)
        say("Pasted %d fish rows and %d columns into %s. Next: Match the sheet."
            % (len(rows) - 1, width, path))
        return path

    def show_reagent_controls(self):
        """The reagent-controls confirm list; Save writes its four keys."""
        import reagent_dialog as RDLG
        project = self.session.project
        dlg = RDLG.ReagentControlsDialog(project, project.get("source_dir") or "", self)
        if dlg.exec() and dlg.changed:
            self.session.touch()
            self.logged.emit("negative reagent controls confirmed: %d file(s), %d section(s)"
                             % (len(project.get("reagent_controls.files") or {}),
                                len(project.get("reagent_controls.scenes") or {})))
            # The stages to run again: the app does not mark them out of date
            # by itself, so the operator is told here as well as on Save.
            if dlg.result_text:
                self.logged.emit(dlg.result_text)
        return dlg

    def show_slide_manifest(self):
        """Build the slide manifest off the window's thread; it opens in _slide_manifest_ready."""
        import workbook_check as WC
        project = self.session.project
        typed = self.workbook_field.value()
        path = WC.workbook_path(project.cfg, {"--xlsx": typed} if typed else
                                project.stage_options("join_sampling"))
        self.manifest_btn.setEnabled(False)
        self.manifest_btn.setText("Building…")
        self.manifest_job.start(project.cfg, path)

    def _slide_manifest_ready(self, manifest):
        import slide_manifest_dialog as SMD
        self.manifest_btn.setEnabled(True)
        self.manifest_btn.setText("Slide manifest…")
        if manifest.get("error"):
            self.workbook_line.setText("The slide manifest could not be built: %s."
                                       % manifest["error"])
            self.workbook_line.setStyleSheet(f"color:{COLOUR['failed']}")
            return None
        project = self.session.project
        dlg = SMD.SlideManifestDialog(manifest, project.get("out_root"),
                                      project.read_only, self)
        dlg.exec()
        if dlg.saved_path:
            self.logged.emit("slide manifest saved: %s" % dlg.saved_path)
        return dlg

    def match_sheet(self):
        """Open Match the sheet on the chosen workbook; Save keeps the study's `sampling`."""
        import sheet_match as SM
        import workbook_check as WC
        project = self.session.project
        typed = self.workbook_field.value()
        path = WC.workbook_path(project.cfg, {"--xlsx": typed} if typed else
                                project.stage_options("join_sampling"))
        if not path or not os.path.isfile(path):
            self.workbook_line.setText("Choose the sampling workbook first: %s."
                                       % ("there is no file at " + path if path
                                          else "none is chosen"))
            self.workbook_line.setStyleSheet(f"color:{COLOUR['failed']}")
            return
        animals, where = WC.study_animals(project.cfg)
        dlg = SM.SheetMatchDialog(path, animals, where, project.get("sampling"), self)
        if not dlg.exec() or project.read_only:
            return
        if project.set("sampling", dlg.mapping(), by="Set up: Match the sheet"):
            self.session.touch()
            self.logged.emit("sampling sheet columns chosen: animal '%s', treatment %s"
                             % (dlg.mapping()["id_column"],
                                ", ".join("'%s'" % h for h in dlg.mapping()["group_columns"])))
        # The groups are available from here on, so this is where the Shotgun
        # question is put - not left as a button to be found weeks later, at
        # the Shotgun button, when it is off.
        self.check_workbook(load="match")

    def check_workbook(self, load=False):
        """Start the dry run of 06b's join; the answer lands in _workbook_checked.

        With `load`, the Shotgun question follows the check (see _ask_shotgun).
        It says who is asking: True the Shotgun groups button, "match" a sheet
        just matched, "open" a study just opened (offer_shotgun)."""
        self._load_groups_after_check = load or False
        self._checked_path = None
        import workbook_check as WC
        project = self.session.project
        typed = self.workbook_field.value()
        path = WC.workbook_path(project.cfg, {"--xlsx": typed} if typed else
                                project.stage_options("join_sampling"))
        self._checked_path = path
        self.workbook_check.start(project.cfg, path)
        if load != "open":              # a check nobody asked for says nothing here
            self.workbook_line.setText("Checking the workbook…")

    def _workbook_checked(self, rep):
        import ls_sampling as SAMPLING
        if self._load_groups_after_check == "open":
            # The check a study's opening starts, only to put the Shotgun
            # question. Nobody pressed Check workbook, so the workbook line and
            # the log are left alone: a study with no workbook must not open
            # with "The workbook cannot be used" in red.
            self._load_groups_after_check = False
            self._ask_shotgun(rep, "open")
            return
        if not rep.get("error") and not rep.get("animals"):
            self.workbook_line.setText(
                "The workbook can be read, but the study has no fish to match it to yet: "
                "none were found in the %s." % rep.get("from", "slide file names"))
            self.workbook_line.setStyleSheet(QUIET)
            if self._load_groups_after_check:
                origin, self._load_groups_after_check = self._load_groups_after_check, False
                self._sync_groups(None if origin == "open" else
                                  "No groups loaded: the study has no animals yet.", bad=True)
            return
        lines = SAMPLING.words(rep) if "matched" in rep else [
            "The workbook could not be checked: %s." % rep.get("error")]
        if rep.get("from") and not rep.get("error"):
            lines.append("Fish read from the %s." % rep["from"])
        # Red for everything 06b stops on, the rows it refuses included: an
        # animal on two rows, and one row two animals match.
        bad = bool(rep.get("error") or rep.get("missing") or rep.get("blank")
                   or rep.get("duplicate") or rep.get("shared"))
        self.workbook_line.setText(" ".join(lines))
        self.workbook_line.setStyleSheet(f"color:{COLOUR['failed']}" if bad else QUIET)
        self.logged.emit("workbook checked: " + lines[0])
        if self._load_groups_after_check:
            origin, self._load_groups_after_check = self._load_groups_after_check, False
            self._ask_shotgun(rep, origin)

    def load_groups(self):
        """Check the workbook, then ask which groups Shotgun compares (see _ask_shotgun)."""
        self.check_workbook(load=True)
        self.groups_line.setText("Reading the groups from the workbook…")
        self.groups_line.setStyleSheet(QUIET)

    def offer_shotgun(self):
        """A study was opened: put the Shotgun question if it has never been answered.

        For a study made before the question existed (no `shotgun` block), and for
        one whose answer was yes but whose groups are not here - what a copy shared
        as blinded arrives as. Asked once: either answer is recorded, "not using
        Shotgun" included. Nothing is asked of a read-only study, and nothing can be
        asked when the workbook cannot be read here; the groups line then says what
        to do instead.
        """
        import ls_sampling as SAMPLING
        project = self.session.project
        if project.read_only or self.workbook_check.busy:
            return
        if SAMPLING.shotgun_state(project.cfg) in (SAMPLING.UNASKED, SAMPLING.EMPTY):
            self.check_workbook(load="open")

    def _column_reports(self, rep):
        """{treatment column: its own check}: each column's groups, one column at a time.

        The study's group is every treatment column joined; the deck compares by
        one. The same check with that one column is the same join 06b makes, so
        the two cannot disagree about who is in which group.
        """
        import workbook_check as WC
        mapping = rep.get("mapping") or {}
        columns = list(mapping.get("group_columns") or [])
        if len(columns) <= 1:
            return {(columns or ["treatment"])[0]: rep}
        out = {}
        for col in columns:
            one = WC.run(self.session.project.cfg, getattr(self, "_checked_path", None)
                         or rep.get("path"), dict(mapping, group_columns=[col]))
            if not one.get("error") and one.get("by_animal"):
                out[col] = one
        return out or {columns[0]: rep}

    def _shotgun_answer(self, dlg):
        """Show the window and wait for its answer (a seam: the tests answer it)."""
        dlg.exec()
        return dlg.choice()

    def _ask_shotgun(self, rep, origin=True):
        """Ask which groups the Shotgun deck compares, and keep the answer.

        Choosing groups writes `shotgun` (the column, the groups left to right and
        each animal's group in that column) and the study's whole treatment key,
        groups.order / groups.by_animal, as the old Load button did. "Not using
        Shotgun" writes shotgun.use false and loads nothing.
        """
        import ls_sampling as SAMPLING
        import shotgun_dialog as SD
        project = self.session.project
        key = SAMPLING.group_key(rep)
        state = SAMPLING.shotgun_state(project.cfg)
        if project.read_only or not key["by_animal"]:
            if project.read_only:
                self._sync_groups(None, bad=True)
            elif origin == "open":
                # Nothing can be asked, and the question stays open. A study
                # that has named a workbook, matched a sheet or loaded groups is
                # told what is missing - quietly: this is every opening of it
                # until the workbook is found, not a fault. One that has done
                # none of those has nothing to be told.
                wants = (project.get("sampling") or project.get("groups.by_animal")
                         or project.stage_options("join_sampling").get("--xlsx")
                         or state == SAMPLING.EMPTY)
                self._sync_groups(
                    "Shotgun groups are not chosen yet, and the sampling workbook could "
                    "not be read here%s. Choose the workbook above, then press Shotgun "
                    "groups…." % (": " + rep["error"] if rep.get("error") else "")
                    if wants else None)
            else:
                self._sync_groups("No groups loaded: the workbook gave no animal a group.",
                                  bad=True)
            return
        if origin == "open" and not self.window().isVisible():
            return                      # no one is looking; ask when someone is
        missing = ((rep.get("missing") or []) + list(rep.get("duplicate") or [])
                   + [a for _sid, who in rep.get("shared") or [] for a in who]
                   + [a for a, _ in rep.get("blank") or []])
        reports = self._column_reports(rep)
        dlg = SD.ShotgunDialog(SD.columns_from(reports), project.get("shotgun"),
                               left_out=missing,
                               may_cancel=state in (SAMPLING.ON, SAMPLING.OFF), parent=self,
                               cfg=project.cfg)
        choice = self._shotgun_answer(dlg)
        if not choice:
            self._sync_groups()
            return
        by = "Set up: Shotgun groups"
        if not choice["use"]:
            changed = project.set("shotgun.use", False, by=by)
            for sub, empty in (("column", None), ("order", []), ("by_animal", {}),
                               ("labels", {})):
                if project.get("shotgun." + sub):
                    changed = project.set("shotgun." + sub, empty, by=by) or changed
            if changed:
                self.session.touch()
                self.applied.emit()
                self.logged.emit("Shotgun: not used in this study (no groups loaded)")
            self._sync_groups()
            return
        block = SAMPLING.shotgun_block(choice["column"], choice["order"],
                                       reports[choice["column"]], choice.get("labels"))
        changed = False
        for sub in ("use", "column", "order", "by_animal", "labels"):
            changed = project.set("shotgun." + sub, block[sub], by=by) or changed
        # The study's whole key is loaded with it, as Load the groups did - but
        # only into a study that has none. One that already has a key may hold
        # entries typed by hand for animals the sheet cannot resolve (06b and
        # 06c read those), and this window is put in front of every such study
        # on opening: replacing the key here would lose them with no way back,
        # since the trail records these keys by name only.
        had_key = bool({a: g for a, g in (project.get("groups.by_animal") or {}).items()
                        if g and not str(a).startswith("_")})
        if not had_key:
            changed = project.set("groups.order", key["order"], by=by) or changed
            changed = project.set("groups.by_animal", key["by_animal"], by=by) or changed
        if changed:
            self.session.touch()
            self.build()
            self.applied.emit()
            self.logged.emit("Shotgun groups chosen from the workbook: %d groups (shown as "
                             "Group A, B...), %d animals%s" % (len(block["order"]),
                                               len(block["by_animal"]),
                                               "; the study's own treatment key was already "
                                               "there and is left as it was" if had_key else ""))
        self._sync_groups()

    def clear_groups(self):
        """Take the groups out of the study: blind again, Shotgun off."""
        project = self.session.project
        if project.read_only:
            return
        changed = project.set("groups.order", [], by="Set up: groups removed")
        changed = project.set("groups.by_animal", {}, by="Set up: groups removed") or changed
        # Removing them is an answer to the Shotgun question too, and is kept as
        # one: otherwise the next time the study opened it would be asked again.
        changed = project.set("shotgun.use", False, by="Set up: groups removed") or changed
        for sub, empty in (("column", None), ("order", []), ("by_animal", {}),
                           ("labels", {})):
            if project.get("shotgun." + sub):
                changed = project.set("shotgun." + sub, empty,
                                      by="Set up: groups removed") or changed
        if changed:
            self.session.touch()
            self.build()
            self.applied.emit()
            self.logged.emit("treatment groups removed from the study")
        self._sync_groups()

    def _sync_groups(self, note=None, bad=False):
        """The groups line and buttons from the study as it stands."""
        project = self.session.project
        by_animal = {a: g for a, g in (project.get("groups.by_animal") or {}).items()
                     if g and not str(a).startswith("_")}
        order = [g for g in project.get("groups.order") or [] if g]
        self.groups_btn.setEnabled(not project.read_only)
        self.clear_groups_btn.setEnabled(not project.read_only and bool(by_animal))
        import ls_sampling as SAMPLING
        state = SAMPLING.shotgun_state(project.cfg)
        deck = SAMPLING.deck_groups(project.cfg)
        if note:
            self.groups_line.setText(note)
        elif state == SAMPLING.OFF:
            self.groups_line.setText(
                "This study is not using Shotgun. Shotgun groups… changes that."
                + (" The treatment groups are still in the study: Remove the groups makes "
                   "it blind again." if by_animal else
                   " No treatment groups in the study: the analysis is blind until Unblind."))
        elif deck["by_animal"] and deck["order"]:
            # deck_groups is blinded: labels only, never a group's name, and no
            # count per group (unequal groups would name themselves).
            self.groups_line.setText(
                "%d groups kept for the Shotgun deck, %d animals between them, shown "
                "only as %s (left to right). Press Build page on the ROI annotation page to "
                "turn Shotgun on. Annotation and counting stay blind."
                % (len(deck["order"]), len(deck["by_animal"]), ", ".join(deck["order"])))
        elif state == SAMPLING.EMPTY:
            self.groups_line.setText(
                "Shotgun is wanted for this study but its groups are not here (a copy "
                "shared as blinded does not carry them). Press Shotgun groups… to read "
                "them from the workbook.")
        else:
            self.groups_line.setText("No treatment groups in the study: the analysis is "
                                     "blind until Unblind, and Shotgun is off.")
        self.groups_line.setStyleSheet(f"color:{COLOUR['failed']}" if bad else QUIET)

    def _add_cut_k_table(self, layout, project):
        """The positivity cut's multiplier per marker (positivity.cut_k), read-only.

        Shown, not edited here: the multiplier is changed only on purpose, by the
        reagent-control check's apply button, so a stray keystroke can never move
        every cut in the study."""
        from PySide6.QtWidgets import QTableWidget, QTableWidgetItem, QHeaderView
        rows = W.cut_k_rows({"positivity": project.get("positivity") or {},
                             "acquisition": project.get("acquisition") or {}})
        title = QLabel("Positivity cut multiplier, per marker (median + k x 1.4826 x MAD "
                       "of each section's own background discs)")
        title.setWordWrap(True)
        title.setStyleSheet(QUIET)
        head = QHBoxLayout()
        head.addWidget(title, 1)
        self.cut_k_info = InfoButton("Positivity cut multiplier",
                                     lambda: cut_k_info(project))
        self.cut_k_info.setObjectName("info_cut_k")
        head.addWidget(self.cut_k_info, 0, Qt.AlignTop)
        layout.addLayout(head)
        table = QTableWidget(len(rows), 2)
        table.setObjectName("cut_k_table")
        table.setHorizontalHeaderLabels(["Marker", "k"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for i, (label, k) in enumerate(rows):
            table.setItem(i, 0, QTableWidgetItem(label))
            table.setItem(i, 1, QTableWidgetItem(f"{k:g}"))
        table.setMaximumHeight(table.horizontalHeader().height()
                               + sum(table.rowHeight(i) for i in range(len(rows))) + 4)
        layout.addWidget(table)

    def _add_auto_tuned(self, layout, project):
        """The thresholds 05b tuned (detection.auto), read-only, with their (i).

        They are what 05c uses when detection.stardist.use_auto is on, and are
        not a form row, so without this the value in force is invisible."""
        line = QLabel("Auto-tuned detection thresholds: " + auto_tuned_words(project))
        line.setObjectName("detection_auto")
        line.setWordWrap(True)
        line.setStyleSheet(QUIET)
        row = QHBoxLayout()
        row.addWidget(line, 1)
        btn = InfoButton("Auto-tuned detection thresholds", lambda: auto_tuned_info(project))
        btn.setObjectName("info_detection_auto")
        row.addWidget(btn, 0, Qt.AlignTop)
        layout.addLayout(row)

    def show_tab(self, sid):
        """Bring one settings card to the front ("steps": Optional steps)."""
        for i, key in enumerate(self.forms, start=1):
            if key == sid:
                self.tabs.setCurrentIndex(i)
                return True
        return False

    def _add_auto_steps(self, layout):
        """Under the switches: the stages this study leaves out by its own shape."""
        self.auto_steps = QLabel("")
        self.auto_steps.setWordWrap(True)
        self.auto_steps.setTextFormat(Qt.RichText)
        self.auto_steps.setStyleSheet(QUIET)
        layout.addWidget(self.auto_steps)
        self._sync_auto_steps()

    def _sync_auto_steps(self, study=None):
        label = getattr(self, "auto_steps", None)
        if label is None:
            return
        try:
            label.objectName()
        except RuntimeError:                # its card was rebuilt
            self.auto_steps = None
            return
        study = study or getattr(self, "_study", None)
        rows = W.auto_steps(study) if study is not None else []
        if not rows:
            label.setText("")
            return
        label.setText(
            "<b>Left out by the study itself</b> (nothing to switch):<br>"
            + "<br>".join(f"&bull; {esc(title)}: {esc(why)}" for title, why in rows))

    def offer_steps(self, study):
        """A study was opened: write the optional steps into a file that does not say.

        A study made before the switches existed gets its `steps` block here
        (W.steps_to_write): every step as the study stands, so nothing it does
        changes. The steps it already RAN that are now off by default (masking
        artifacts, censoring clipped pixels, proposed exclusions) are asked
        about first, once: "keep on" changes nothing, "off" puts the stages
        after out of date, "ask me later" leaves them on and unwritten.
        Saved at once when nothing else was unsaved, so the file says what the
        study does. Nothing is written to a read-only study. True when the
        file's steps changed.
        """
        project = self.session.project
        if project.read_only or study is None or not W.ST.reachable(study.out_root):
            return False
        names = W.steps_to_ask(study)
        answer = self._steps_answer(StepsDialog(names, self)) if names else None
        edits = W.steps_to_write(study, answer)
        if not edits:
            return False
        was_dirty = project.dirty
        changed = False
        for name, on in edits.items():
            changed = project.set(W.ST.key(name), bool(on),
                                  by="Optional steps: written on open") or changed
        if not changed:
            return False
        off = [W.ST.label(n) for n in names if answer and answer.get(n) is False]
        self.logged.emit("optional steps written to the study file" + (
            "; switched off: %s (the stages after are out of date)" % ", ".join(off)
            if off else "; nothing the study does has changed"))
        if not was_dirty and project.path:
            self.session.save(self)         # says so itself if it cannot
        else:
            self.session.touch()
        self.applied.emit()
        self.build()
        return True

    def _steps_answer(self, dlg):
        """Show the window and wait for its answer (a seam: the tests answer it)."""
        return dlg.answer() if dlg.exec() else None

    def _add_fiji_row(self, layout, project):
        """'Add atlas from Fiji…', when this copy of the pipeline has the importer."""
        import atlas_dialog as AD
        if not AD.available():
            return
        row = QHBoxLayout()
        note = QLabel("Your own atlas: draw its regions in Fiji's ROI Manager, then add "
                      "it here.")
        note.setWordWrap(True)
        note.setStyleSheet(QUIET)
        row.addWidget(note, 1)
        row.addWidget(InfoButton(
            "Adding your own atlas",
            "<p>Put one image per plate in a folder, open each in Fiji, outline every "
            "region with the polygon or freehand tool, name it in the ROI Manager and "
            "save the ROI Manager as a .zip beside the image.</p>"
            "<p>The step-by-step guide is <code>docs/adding-your-own-atlas.md</code> in "
            "the pipeline folder; the dialog links to it.</p>"))
        self.fiji_btn = QPushButton("Add atlas from Fiji…")
        IC.decorate(self.fiji_btn, "add")
        self.fiji_btn.setEnabled(not project.read_only)
        self.fiji_btn.clicked.connect(self.add_fiji_atlas)
        row.addWidget(self.fiji_btn)
        layout.addLayout(row)

    def _add_atlas_fix_row(self, layout, project):
        """'Correct atlas…' (the Atlas curator) and 'Update atlas…', for the study's copy."""
        row = QHBoxLayout()
        note = QLabel("Fix the study's atlas: rename, add, reshape or delete regions on its "
                      "plates, or bring it up to date with the atlas this app ships.")
        note.setWordWrap(True)
        note.setStyleSheet(QUIET)
        row.addWidget(note, 1)
        row.addWidget(InfoButton(
            "Correcting the atlas",
            "<p><b>Correct atlas…</b> opens the Atlas editor: every plate of the study's "
            "atlas, one at a time. Click a region to rename it, draw a new one with "
            "<i>New outline</i> (w), change its corners with <i>Reshape</i> (e), or delete "
            "it. <i>Next problem</i> (n) walks through names that look wrong. It works on "
            "every atlas, also the salmon one, whose regions are dots.</p>"
            "<p>Changes go into this study's own copy, after a backup in "
            "<code>atlas/_backups</code>. ROIs already drawn on a renamed region count "
            "under the new name from the next Measure; ROIs on an outline you deleted or "
            "reshaped get a mark in ROI annotation so you can check them. Press "
            "<i>Rebuild page</i> on the ROI annotation page afterwards.</p>"
            "<p><b>More ▸ Export corrections</b> saves your fixes as one zip, to send so "
            "the atlas shipped with the app gets them too.</p>"
            "<p><b>Update atlas…</b> compares the study's copy with the atlas this version "
            "of the app ships and refreshes it after a backup, keeping your own "
            "corrections if you want. Plate pictures are never changed.</p>"))
        self.atlas_fix_btn = QPushButton("Correct atlas…")
        IC.decorate(self.atlas_fix_btn, "draw")
        self.atlas_fix_btn.setEnabled(not project.read_only)
        self.atlas_fix_btn.clicked.connect(self.correct_atlas)
        row.addWidget(self.atlas_fix_btn)
        self.atlas_update_btn = QPushButton("Update atlas…")
        IC.decorate(self.atlas_update_btn, "system_update_alt")
        self.atlas_update_btn.setEnabled(not project.read_only)
        self.atlas_update_btn.clicked.connect(self.update_atlas)
        row.addWidget(self.atlas_update_btn)
        layout.addLayout(row)

    def _atlas_copy(self):
        """(out_root, plate_dir, cfg) of the study's atlas copy, or None after saying why."""
        import atlas_curator_view as ACV
        project = self.session.project
        cfg = dict(project.cfg or {})
        out_root = cfg.get("out_root") or ""
        plate_dir = ACV.study_set(cfg) if out_root and os.path.isdir(out_root) else None
        if not plate_dir:
            QMessageBox.information(
                self, "Atlas", "This study has no atlas plates yet. Choose the atlas above "
                "and Apply, then try again.")
            return None
        return out_root, plate_dir, cfg

    def correct_atlas(self):
        import atlas_curator_view as ACV
        import updates as UP
        got = self._atlas_copy()
        if not got:
            return
        out_root, plate_dir, cfg = got
        info = UP.installed_info(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) or {}
        dlg = ACV.AtlasCuratorDialog(out_root, plate_dir, cfg, self,
                                     version=str(info.get("version", "")),
                                     log=self.logged.emit)
        dlg.exec()
        if dlg.saved:
            self.logged.emit(ACV.AFTER_SAVE)

    def update_atlas(self):
        import atlas_curator_view as ACV
        got = self._atlas_copy()
        if not got:
            return
        dlg = ACV.UpdateAtlasDialog(got[1], self)
        if dlg.exec() and dlg.result_summary:
            r = dlg.result_summary
            self.logged.emit(
                "atlas updated: %d plate(s) refreshed, %d kept as you had them%s; backup %s. %s"
                % (len(r["plates_updated"]), len(r["kept"]),
                   (", %d picture(s) differ and were left alone" % len(r["images_refused"])
                    if r["images_refused"] else ""), r["backup"],
                   "Press Rebuild page on the ROI annotation page to see it there."))

    def add_fiji_atlas(self):
        import atlas_dialog as AD
        dlg = AD.FijiAtlasDialog(self.session, self)
        dlg.exec()
        if dlg.imported:
            self.build()
            self.logged.emit("atlas added from Fiji and selected")
            self.applied.emit()

    def apply(self, sid):
        form, status, title = self.forms[sid]
        if form.apply():
            self.session.touch()
            status.setText("Applied. It is saved with the project, and automatically "
                           "before the next stage runs.")
            status.setStyleSheet(f"color:{COLOUR['done']}")
            self.logged.emit(f"settings applied: {title}")
            self.update_marks()
            self.applied.emit()
            return True
        status.setText("Not applied: " + (form.message or "see the message."))
        status.setStyleSheet(f"color:{COLOUR['failed']}")
        return False

    def update_marks(self, study=None):
        if study is not None:
            self._study = study
        self._sync_auto_steps()
        self._sync_applies()
        for i, (sid, (form, _s, title)) in enumerate(self.forms.items(), start=1):
            self.tabs.setTabText(i, ("✓ " if form.complete() else "") + title)
        source = self.session.project.get("source_dir")
        left = self.slides_left()
        self.tabs.setTabText(0, ("" if left else "✓ ") + W.SLIDES_CARD)
        if not source:
            self.current.setText("No slide folder is set for this study yet.")
            return
        files = None
        if study is not None:
            files = HomeScreen._rows(os.path.join(study.out_root, "manifest",
                                                  "manifest_files.csv"))
        count = (f" The slide headers list {files:,} files from it." if files is not None
                 else " The slide headers have not been read yet (Prepare does that).")
        todo = ""
        if left:
            todo = (f"<br><span style='color:{COLOUR['failed']}'>Still to do on this tab: "
                    f"{esc('; '.join(left))}.</span>")
        self.current.setText(
            f"This study reads its slides from <b>{esc(source)}</b>.{count} "
            f"<span style='{QUIET}'>Choose a folder or files below only to change "
            f"that.</span>{todo}")

    def slides_left(self):
        """What the Slides tab still needs (workflow.slides_left); [] when done.

        Read means this folder's headers were read and kept in the study (New
        study and Read settings from the slides both do), or Prepare has listed
        its files in the manifest - a study made before the headers were kept.
        """
        import autodetect as AD
        project = self.session.project
        source = project.get("source_dir")
        kept = (project.get("project") or {}).get("slides") or {}
        out_root = project.get("out_root")
        read = (_same_folder(kept.get("source_dir"), source)
                or bool(out_root and os.path.isfile(
                    os.path.join(out_root, "manifest", "manifest_files.csv"))))
        return W.slides_left(project.cfg, read, AD.slide_files(source) if source else [])

    def missing(self):
        """[(card title, [required settings with no value])] for the incomplete cards.

        The Slides entry lists phrases (what is left to do there), not settings.
        """
        out = []
        left = self.slides_left()
        if left:
            out.append((W.SLIDES_CARD, left))
        for form, _s, title in self.forms.values():
            gaps = form.missing()
            if gaps:
                out.append((title, gaps))
        return out

    def completion(self):
        """(cards complete, cards) - Slides counts once nothing is left on it (slides_left)."""
        done = sum(1 for form, _s, _t in self.forms.values() if form.complete())
        return done + (not self.slides_left()), len(self.forms) + 1
