"""The Shotgun question: which groups the deck compares, or that the study is not using it.

The ROI curator's Shotgun deck lays the favourites out by treatment group, so it
needs to know the groups while the study is still being curated. That used to be
a separate button in Set up ("Load the groups for Shotgun") that nothing led to:
a study could be curated to the end and reach the Shotgun button to find it off.
This window puts the question where the groups first become available - right
after the sampling sheet is matched - and it cannot be closed without an answer:

    Use these groups for Shotgun     one treatment column, and the groups to put
                                     side by side, left to right
    I am not using Shotgun           the study stays blind; nothing is loaded

The answer is the study's `shotgun` block (scripts/ls_sampling.py). Choosing
groups also loads the study's treatment key (groups.order / groups.by_animal),
exactly as the old button did - this window is that step, not an extra one - so
it says what that means before the person agrees to it.

It shows how many animals each group has and never which animal is in which.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QPushButton, QVBoxLayout)

#: More groups than this do not fit: a panel would be narrower than one section.
MAX_GROUPS = 6


def columns_from(reports):
    """{column: {group: animal count}} from one check per treatment column."""
    return {col: dict(sorted((rep.get("groups") or {}).items()))
            for col, rep in reports.items()}


def crowding(n):
    """What to tell the person about a deck of `n` groups, or "" for the usual two."""
    if n <= 2:
        return ""
    across = {3: "three", 4: "two"}.get(n, "one")
    return ("With %d groups each slide is split into %d panels instead of two halves, "
            "with %s section%s across each instead of five. The layout may look "
            "cramped, and a group with many favourites runs on to more slides."
            % (n, n, across, "" if across == "one" else "s"))


class ShotgunDialog(QDialog):
    """Ask once, and take no close for an answer.

    `columns` is {treatment column: {group: animal count}}. `saved` is the
    study's `shotgun` block, if it has one: its column and order are where the
    window starts. `left_out` names animals that have no group at all, which the
    deck will skip. `may_cancel` is for a study that has already answered and is
    looking again: only then is there a way out that changes nothing.
    """

    def __init__(self, columns, saved=None, left_out=(), may_cancel=False, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Treatment groups for Shotgun")
        self.setModal(True)
        # No close box: the title bar's X is a third answer this window does not have.
        self.setWindowFlag(Qt.WindowCloseButtonHint, bool(may_cancel))
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.columns = {c: dict(g) for c, g in (columns or {}).items()}
        self.saved = saved if isinstance(saved, dict) else {}
        self.may_cancel = bool(may_cancel)
        self._choice = None

        lay = QVBoxLayout(self)
        intro = QLabel(
            "<p>The ROI curator's <b>Shotgun</b> deck puts your favourite sections on "
            "PowerPoint slides, one treatment group beside the other, so you can compare "
            "them at a matched level while you are still curating.</p>"
            "<p>To do that it needs the treatment groups now. <b>Choosing them here reads "
            "each animal's group from the sampling sheet into the study</b>, as Unblind "
            "will later. The curator's sections, plates and ROIs and every count stay "
            "keyed by animal, and this window shows only how many animals each group "
            "has. But the study then counts as unblinded: a positivity cut changed "
            "afterwards has to be confirmed as such.</p>"
            "<p>If you will not use Shotgun, say so and the study stays blind. You can "
            "change the answer later with <b>Shotgun groups…</b> in Set up.</p>")
        intro.setWordWrap(True)
        intro.setTextFormat(Qt.RichText)
        lay.addWidget(intro)

        form = QFormLayout()
        self.column = QComboBox()
        self.column.addItems(list(self.columns))
        self.column.setToolTip("The sheet column whose values are the groups to compare")
        form.addRow("Compare by the column", self.column)
        lay.addLayout(form)

        lay.addWidget(QLabel("Groups on the slide, left to right (untick one to leave "
                             "it off the deck):"))
        row = QHBoxLayout()
        self.groups = QListWidget()
        self.groups.setMinimumHeight(110)
        row.addWidget(self.groups, 1)
        side = QVBoxLayout()
        self.up_btn = QPushButton("Move left")
        self.down_btn = QPushButton("Move right")
        self.up_btn.setToolTip("Earlier in the list is further left on the slide")
        self.up_btn.clicked.connect(self._move_left)
        self.down_btn.clicked.connect(self._move_right)
        side.addWidget(self.up_btn)
        side.addWidget(self.down_btn)
        side.addStretch(1)
        row.addLayout(side)
        lay.addLayout(row)

        self.note = QLabel("")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        self.left_out = QLabel("")
        self.left_out.setWordWrap(True)
        if left_out:
            self.left_out.setText("No group in the sheet for %s: the deck skips them."
                                  % ", ".join(left_out))
        lay.addWidget(self.left_out)

        buttons = QHBoxLayout()
        self.skip_btn = QPushButton("I am not using Shotgun")
        self.skip_btn.setToolTip("Load nothing: the study stays blind and the Shotgun "
                                 "buttons stay off")
        self.skip_btn.clicked.connect(self.decline)
        buttons.addWidget(self.skip_btn)
        buttons.addStretch(1)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.reject)
        self.cancel_btn.setVisible(self.may_cancel)
        buttons.addWidget(self.cancel_btn)
        self.use_btn = QPushButton("Use these groups for Shotgun")
        self.use_btn.setDefault(True)
        self.use_btn.clicked.connect(self.use)
        buttons.addWidget(self.use_btn)
        lay.addLayout(buttons)

        self.column.currentTextChanged.connect(self._fill)
        # Bound methods, not lambdas: Qt drops a bound slot with the window, and
        # the list emits currentRowChanged as it is torn down - a lambda would
        # then be called on a window that is half gone.
        self.groups.itemChanged.connect(self._update)
        self.groups.currentRowChanged.connect(self._update)
        start = self.saved.get("column")
        if start in self.columns:
            self.column.setCurrentText(start)
        self._fill(self.column.currentText())

    # ---- the list -------------------------------------------------------------

    def _fill(self, column):
        """The groups of `column`: the saved order first when it is this column's."""
        counts = self.columns.get(column) or {}
        names = sorted(counts)
        picked = set(names)
        if self.saved.get("column") == column and self.saved.get("order"):
            kept = [g for g in self.saved["order"] if g in counts]
            if kept:
                names = kept + [g for g in names if g not in kept]
                picked = set(kept)
        self.groups.blockSignals(True)
        self.groups.clear()
        for g in names:
            n = counts[g]
            item = QListWidgetItem("%s  (%d animal%s)" % (g, n, "" if n == 1 else "s"))
            item.setData(Qt.UserRole, g)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if g in picked else Qt.Unchecked)
            self.groups.addItem(item)
        self.groups.blockSignals(False)
        if self.groups.count():
            self.groups.setCurrentRow(0)
        self._update()

    def _move_left(self, _checked=False):
        self._move(-1)

    def _move_right(self, _checked=False):
        self._move(1)

    def _move(self, step):
        row = self.groups.currentRow()
        to = row + step
        if row < 0 or to < 0 or to >= self.groups.count():
            return
        self.groups.blockSignals(True)
        item = self.groups.takeItem(row)
        self.groups.insertItem(to, item)
        self.groups.blockSignals(False)
        self.groups.setCurrentRow(to)
        self._update()

    def order(self):
        """The ticked groups, left to right."""
        return [self.groups.item(i).data(Qt.UserRole) for i in range(self.groups.count())
                if self.groups.item(i).checkState() == Qt.Checked]

    def set_order(self, order):
        """Tick exactly `order`, in that order (for a caller that already knows)."""
        counts = self.columns.get(self.column.currentText()) or {}
        self.saved = {"column": self.column.currentText(),
                      "order": [g for g in order if g in counts]}
        self._fill(self.column.currentText())

    def _update(self, *_signal_args):
        order = self.order()
        row = self.groups.currentRow()
        self.up_btn.setEnabled(row > 0)
        self.down_btn.setEnabled(0 <= row < self.groups.count() - 1)
        problem = ""
        if not self.columns:
            problem = "The sheet gave no animal a group, so there is nothing to compare."
        elif not order:
            problem = ("Tick the groups to put on the slide. (Or say you are not using "
                       "Shotgun.)")
        elif len(order) > MAX_GROUPS:
            problem = ("%d groups do not fit on a slide: tick at most %d."
                       % (len(order), MAX_GROUPS))
        self.use_btn.setEnabled(not problem)
        alone = ""
        if len(order) == 1:
            # Not refused: early in a study only one group may have slides yet,
            # and a deck of one group is still the favourites at matched levels.
            alone = ("Only one group is ticked, so the deck shows it alone with "
                     "nothing beside it. Shotgun groups… in Set up changes this later.")
        self.note.setText(problem or alone or crowding(len(order)))
        self.note.setStyleSheet("color:#9a5b00" if (problem or len(order) != 2) else "")

    # ---- the two answers, and no third ------------------------------------------

    def use(self):
        if not self.use_btn.isEnabled():
            return
        self._choice = {"use": True, "column": self.column.currentText(),
                        "order": self.order()}
        self.accept()

    def decline(self):
        self._choice = {"use": False}
        self.accept()

    def choice(self):
        """{"use": True, "column", "order"} or {"use": False}; None only after Cancel."""
        return self._choice

    def reject(self):
        """Escape and the close box: an answer is required unless one already exists."""
        if self.may_cancel:
            super().reject()

    def closeEvent(self, event):
        if self._choice is None and not self.may_cancel:
            event.ignore()
            return
        super().closeEvent(event)
