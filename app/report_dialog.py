"""Help > Problem reports: the reports this computer has kept, as they are.

Each report is shown exactly as it is stored, so what a person reads is what
would ever leave the computer. From here a report can be saved to a file (to
attach to an email) or deleted. Saving runs the leak check first and refuses,
saying why, if anything from the study got in.
"""

import json
import os
import time

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QPushButton, QVBoxLayout)

import problem_report as PRP
import window_fit
import report_queue as RQ

KIND_WORDS = {
    "python_exception": "app error",
    "thread_exception": "background error",
    "native_crash": "crash",
    "stage_failure": "step error",
}

INTRO = ("These reports stay on this computer. They hold no file names, slide names "
         "or folder paths: only the app's version, the computer's system, the step "
         "and the lines of the app's code where the problem happened.")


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


class ProblemReportsDialog(QDialog):
    def __init__(self, parent=None, context=None):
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
        row = QHBoxLayout()
        self.save_btn = QPushButton("Save to file…")
        self.delete_btn = QPushButton("Delete")
        row.addWidget(self.save_btn)
        row.addWidget(self.delete_btn)
        row.addStretch(1)
        lay.addLayout(row)
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(self.reject)
        lay.addWidget(box)
        self.save_btn.clicked.connect(self._save)
        self.delete_btn.clicked.connect(self._delete)
        self.list.currentRowChanged.connect(self._show)
        self.empty = QLabel("No problem reports on this computer.")
        lay.insertWidget(1, self.empty)
        self.refresh()
        mark_seen()

    def refresh(self):
        self.reports = RQ.pending()
        self.list.clear()
        for _p, data in self.reports:
            QListWidgetItem(describe(data), self.list)
        has = bool(self.reports)
        self.empty.setVisible(not has)
        for w in (self.list, self.preview, self.save_btn, self.delete_btn):
            w.setEnabled(has)
        if has:
            self.list.setCurrentRow(0)
        else:
            self.preview.setPlainText("")

    def current(self):
        i = self.list.currentRow()
        return self.reports[i] if 0 <= i < len(self.reports) else (None, None)

    def _show(self, _row):
        _p, data = self.current()
        self.preview.setPlainText(json.dumps(data, indent=2, ensure_ascii=False) if data else "")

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
