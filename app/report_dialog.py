"""Help > Problem reports: the reports this computer has kept, as they are.

Each report is shown exactly as it is stored, so what a person reads is what
would leave the computer. From here a report can be sent to the maintainer
(app/report_send.py; only when this copy has a report service), saved to a
file (to attach to an email) or deleted. Sending and saving run the leak
check first and refuse, saying why, if anything from the study got in.
Sending runs in the background: the free service can take a minute to wake.
"""

import threading

import json
import os
import time

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QLabel, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QPushButton, QVBoxLayout)

import problem_report as PRP
import report_queue as RQ
import report_send as RS
import window_fit
import icons as IC  # noqa: E402

KIND_WORDS = {
    "python_exception": "app error",
    "thread_exception": "background error",
    "native_crash": "crash",
    "stage_failure": "step error",
    "manual": "your report",
}

INTRO = ("These reports hold no file names, slide names or folder paths: only the app's "
         "version, the computer's system, the step and the lines of the app's code where "
         "the problem happened. What you see below is exactly what would be sent. Nothing "
         "leaves this computer unless you press Send (or switch on Always send).")

NOTE_HINT = ("Optional: what were you doing? Please do not type file names, slide names "
             "or animal IDs. At most 500 characters.")


def seen_marker():
    folder = RQ.reports_dir()
    return os.path.join(folder, ".seen") if folder else None


def mark_seen():
    path = seen_marker()
    if path:
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(str(time.time()))
        except OSError:
            pass


def unseen_count():
    """Reports saved or updated since Problem reports was last opened."""
    path = seen_marker()
    try:
        since = os.path.getmtime(path) if path and os.path.exists(path) else 0.0
    except OSError:
        since = 0.0
    n = 0
    for p, _d in RQ.pending():
        try:
            if os.path.getmtime(p) > since:
                n += 1
        except OSError:
            continue
    return n


def describe(report):
    when = str(report.get("updated") or report.get("created") or "")[:16].replace("T", " ")
    what = KIND_WORDS.get(report.get("kind"), "problem")
    stage = report.get("stage")
    try:
        count = int(report.get("count") or 1)
    except (TypeError, ValueError):
        count = 1
    text = f"{when}  {what}" + (f" in step {stage}" if stage else "")
    return text + (f"  ({count} times)" if count > 1 else "")


class _Sender(QObject):
    """Carries a background send's answer back to the window's thread."""
    done = Signal(bool, str)


class ProblemReportsDialog(QDialog):
    def __init__(self, parent=None, context=None, select=None):
        super().__init__(parent)
        self.setWindowTitle("Problem reports")
        window_fit.fit(self, 760, 520)
        self.context = context or {}
        lay = QVBoxLayout(self)
        intro = QLabel(INTRO)
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.list = QListWidget()
        self.list.setMaximumHeight(150)
        lay.addWidget(self.list)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setLineWrapMode(QPlainTextEdit.NoWrap)
        f = self.preview.font()
        f.setFamily("Consolas, Menlo, monospace")
        f.setStyleHint(f.StyleHint.Monospace)
        self.preview.setFont(f)
        lay.addWidget(self.preview, 1)
        self.note = QPlainTextEdit()
        self.note.setPlaceholderText(NOTE_HINT)
        self.note.setMaximumHeight(70)
        lay.addWidget(self.note)
        row = QHBoxLayout()
        self.send_btn = QPushButton("Send")
        IC.decorate(self.send_btn, "send")
        self.send_btn.setToolTip("Send this report to the app's maintainer")
        self.save_btn = QPushButton("Save to file…")
        IC.decorate(self.save_btn, "download")
        self.delete_btn = QPushButton("Delete")
        IC.decorate(self.delete_btn, "delete", only=True)
        row.addWidget(self.send_btn)
        row.addWidget(self.save_btn)
        row.addWidget(self.delete_btn)
        row.addStretch(1)
        lay.addLayout(row)
        self.always = QCheckBox("Always send reports from this computer")
        self.always.setToolTip("Reports are then sent as soon as they are made, without asking. "
                               "A note is only ever sent when you press Send.")
        self.always.setChecked(RS.always_send())
        self.always.toggled.connect(self._always)
        lay.addWidget(self.always)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        can = RS.can_send()
        for w in (self.send_btn, self.note, self.always):
            w.setVisible(can)
        self._sender = _Sender()
        self._sender.done.connect(self._sent)
        self.send_btn.clicked.connect(self._send)
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(self.reject)
        lay.addWidget(box)
        self.save_btn.clicked.connect(self._save)
        self.delete_btn.clicked.connect(self._delete)
        self.list.currentRowChanged.connect(self._show)
        self.empty = QLabel("No problem reports on this computer.")
        lay.insertWidget(1, self.empty)
        self.refresh(select)
        mark_seen()

    def refresh(self, select=None):
        self.reports = RQ.pending()
        self.list.clear()
        for _p, data in self.reports:
            QListWidgetItem(describe(data), self.list)
        has = bool(self.reports)
        self.empty.setVisible(not has)
        for w in (self.list, self.preview, self.save_btn, self.delete_btn, self.send_btn,
                  self.note):
            w.setEnabled(has)
        if has:
            paths = [p for p, _d in self.reports]
            self.list.setCurrentRow(paths.index(select) if select in paths else 0)
        else:
            self.preview.setPlainText("")

    def current(self):
        i = self.list.currentRow()
        return self.reports[i] if 0 <= i < len(self.reports) else (None, None)

    def _always(self, on):
        if not RS.set_always_send(on):
            self.always.blockSignals(True)
            self.always.setChecked(not on)
            self.always.blockSignals(False)
            self.status.setText("The setting could not be saved on this computer.")

    def _show(self, _row):
        _p, data = self.current()
        if not getattr(self, "_sending", False):
            self.note.clear()           # a note belongs to the report it was written for
        self.preview.setPlainText(json.dumps(data, indent=2, ensure_ascii=False) if data else "")

    def _send(self):
        path, _data = self.current()
        if not path:
            return
        note = self.note.toPlainText()
        self._sending = True
        for w in (self.send_btn, self.delete_btn, self.list, self.note):
            w.setEnabled(False)
        self.status.setText("Sending… (the report service can take up to a minute to wake up)")
        ctx = self.context

        def work():
            try:
                ok, words = RS.send(path, ctx, note=note)
            except Exception:                               # noqa: BLE001
                ok, words = False, "The report could not be sent."
            try:
                self._sender.done.emit(ok, words)
            except RuntimeError:            # the dialog was closed meanwhile
                pass
        threading.Thread(target=work, daemon=True, name="report-send").start()

    def _sent(self, ok, words):
        self.status.setText(words)
        self._sending = False
        self.list.setEnabled(True)
        if ok:
            self.note.clear()
        self.refresh()

    def save_to(self, dest):
        """Write the selected report to `dest`; the reasons it was refused ([] when written)."""
        path, _data = self.current()
        if not path:
            return ["no report is selected"]
        return RQ.save_copy(path, dest, self.context)

    def _save(self):
        path, data = self.current()
        if not path:
            return
        name = f"problem-report-{data.get('fingerprint', 'x')}.json"
        dest, _ = QFileDialog.getSaveFileName(self, "Save the problem report",
                                              os.path.join(os.path.expanduser("~"), name),
                                              "Problem report (*.json)")
        if not dest:
            return
        reasons = self.save_to(dest)
        if reasons:
            QMessageBox.warning(self, "Not saved",
                                "This report was not saved because " + "; ".join(reasons)
                                + ". Delete it; nothing was written.")

    def _delete(self):
        path, _data = self.current()
        if path:
            RQ.remove(path)
            self.refresh()


def context_for(config_path):
    return PRP.context_from_config(config_path) if config_path else {}
