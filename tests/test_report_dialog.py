"""Help > Problem reports (app/report_dialog.py), offscreen.

    python tests/test_report_dialog.py
"""

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(REPO, "app"), os.path.join(REPO, "scripts"), HERE]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["LS_REPORTS_DIR"] = tempfile.mkdtemp(prefix="lsrepdlg_")

from PySide6.QtWidgets import QApplication                     # noqa: E402

import problem_report as PRP                                    # noqa: E402
import report_dialog as RD                                      # noqa: E402
import report_queue as RQ                                       # noqa: E402

failures = []


def chk(name, got, want=True):
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {name:<62} {got!r}" + ("" if ok else f"  (wanted {want!r})"))
    if not ok:
        failures.append(name)


app = QApplication.instance() or QApplication([])


def make(n, stage):
    try:
        raise ValueError(f"case {n}")
    except ValueError as e:
        r = PRP.from_exception(e, kind="stage_failure", stage=stage)
    r["fingerprint"] = f"{n:012x}"
    return r


chk("nothing unseen at first", RD.unseen_count(), 0)
d = RD.ProblemReportsDialog()
chk("empty: says so", (d.empty.isHidden(), d.save_btn.isEnabled()), (False, False))
d.close()

RQ.save(make(1, "04o"))
RQ.save(make(2, "05c"))
chk("two unseen", RD.unseen_count(), 2)
d = RD.ProblemReportsDialog()
chk("opening marks them seen", RD.unseen_count(), 0)
chk("two listed", d.list.count(), 2)
chk("rows say step", all("in step" in d.list.item(i).text() for i in range(2)))
path, data = d.current()
chk("preview is the stored JSON", json.loads(d.preview.toPlainText()), data)
dest = os.path.join(tempfile.mkdtemp(), "r.json")
chk("save writes the file", (d.save_to(dest), os.path.exists(dest)), ([], True))

bad = make(3, "06a")
bad["frames"][0]["function"] = "C:\\Users\\someone"
RQ.save(bad)
d.refresh()
d.list.setCurrentRow(0)
chk("newest first", d.current()[1]["fingerprint"], f"{3:012x}")
dest2 = dest + ".bad"
reasons = d.save_to(dest2)
chk("leaky report refused with reasons", bool(reasons))
chk("...nothing written", os.path.exists(dest2), False)
d._delete()
chk("delete removes it", d.list.count(), 2)
d.close()

print("--- sending ---")
import report_send as RS                                        # noqa: E402
os.environ.pop("LS_REPORT_URL", None)
d = RD.ProblemReportsDialog()
chk("no report service: no Send, no note, no switch",
    (d.send_btn.isHidden(), d.note.isHidden(), d.always.isHidden()), (True, True, True))
d.close()
os.environ["LS_REPORT_URL"] = "https://relay.example"
posted = []
RS._post = lambda url, data, opener: (posted.append(json.loads(data)), (200, b"{}"))[1]
target = RQ.save(make(7, "05c"))
d = RD.ProblemReportsDialog(select=target)
chk("Send shown, the chosen report selected",
    (d.send_btn.isHidden(), d.current()[0]), (False, target))
d.note.setPlainText("it stopped after the first section")
d._send()
import time as _t                                               # noqa: E402
for _ in range(100):
    app.processEvents()
    if posted and "Sent" in d.status.text():
        break
    _t.sleep(0.05)
chk("sent in the background with the note", (posted[0]["note"] if posted else None, "Sent" in d.status.text()),
    ("it stopped after the first section", True))
chk("...and gone from the list", target in [p for p, _ in RQ.pending()], False)
d.always.setChecked(True)
chk("the switch is remembered", RS.always_send(), True)
d.always.setChecked(False)
d.close()

import threading as _th                                         # noqa: E402
gate = _th.Event()
RS._post = lambda url, data, opener: (gate.wait(5), (503, b""))[1]
a, b = RQ.save(make(8, "05c")), RQ.save(make(9, "06a"))
d = RD.ProblemReportsDialog(select=a)
d.note.setPlainText("first report's note")
d._send()
chk("while sending: no Delete, no other report picked",
    (d.delete_btn.isEnabled(), d.list.isEnabled(), d.send_btn.isEnabled()), (False, False, False))
gate.set()
for _ in range(100):
    app.processEvents()
    if d.list.isEnabled():
        break
    _t.sleep(0.05)
d.list.setCurrentRow([p for p, _ in d.reports].index(b))
chk("a note does not follow you to another report", d.note.toPlainText(), "")
_real = RS.set_always_send
RS.set_always_send = lambda on: False
d.always.setChecked(True)
chk("a switch that could not be saved shows off", d.always.isChecked(), False)
RS.set_always_send = _real
d.close()
for p_ in (a, b):
    RQ.remove(p_)
os.environ.pop("LS_REPORT_URL", None)

print("--- describe ---")
chk("count shown", "(4 times)" in RD.describe({"kind": "native_crash", "stage": "04o", "count": 4,
                                               "updated": "2026-12-14T10:00:00+00:00"}))
chk("kind words", "crash in step 04o" in RD.describe({"kind": "native_crash", "stage": "04o"}))
chk("manual words", "your report" in RD.describe({"kind": "manual"}))

print()
if failures:
    print(f"{len(failures)} FAILED: {failures}")
    sys.exit(1)
print("all passed")
