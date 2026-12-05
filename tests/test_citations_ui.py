"""The Evidence block in the (i) cards, the popup's links, size and focus.

Uses a small fixture registry (ls_citations' cache replaced), so it does not
depend on which papers are in the real file. Offscreen Qt; SKIP without
PySide6.

Run:  python tests/test_citations_ui.py
"""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, os.path.join(REPO, "app"))
sys.path.insert(0, os.path.join(REPO, "tests"))

from _fixture import write_study                                # noqa: E402

TMP = tempfile.mkdtemp()
PATH = write_study(TMP)
os.environ["LS_CONFIG"] = PATH
os.environ["LS_HOME"] = os.path.join(TMP, "home")
os.environ.pop("LS_CONFIG_STRICT", None)

try:
    from PySide6.QtCore import QObject, QPoint, QRect, QSize, Qt, Slot
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget
except ImportError as exc:
    print("SKIP (%s)" % exc)
    sys.exit(0)

app = QApplication.instance() or QApplication([])

import citations as CIT                                         # noqa: E402
import config_dialog as CD                                      # noqa: E402
import ls_citations as LCIT                                     # noqa: E402
import ls_config as LC                                          # noqa: E402
import screens as SCR                                           # noqa: E402
import stages as S                                              # noqa: E402
import widgets as WG                                            # noqa: E402
import workflow as W                                            # noqa: E402

FAILED = 0


def check(what, got, want=True):
    global FAILED
    ok = got == want
    FAILED += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {what:66s} {str(got)[:60]!r}"
          + ("" if ok else f"  (wanted {want!r})"))


PUB = {"id": "pub_2000", "short": "Pub et al. 2000, J Test", "doi": "10.1234/pub.1",
       "verified_by": "PMID 1", "why": "Counts <nuclei> & things.", "in_house": False,
       "targets": ["stage:detect", "key:detection.abercrombie.enabled",
                   "option:worklist.min-sections", "key:positivity.cut_k",
                   "key:section_thickness_um", "key:atlas_source",
                   "key:reagent_controls.declared", "key:acquisition.markers",
                   "key:reagent_controls.files", "key:detection.auto",
                   "key:steps.censor_clipped", "stage:roi_curator"]}
INH = {"id": "inh_2001", "short": "Near et al. 2001, J Near", "doi": "10.1234/near.2",
       "verified_by": "PMID 2", "why": "Closest published thing.", "in_house": True,
       "guide": "technical-guide.md#37-detection-and-measurement-05b-05c",
       "targets": ["stage:detect"]}
HIDDEN = {"id": "unverified_2002", "short": "Hidden 2002", "doi": "10.1234/hid.3",
          "verified_by": "", "why": "Never shown.", "in_house": False,
          "targets": ["stage:detect"]}
MANY = [{"id": f"many_{i}", "short": f"Many {i} 2010, J", "doi": f"10.1234/many.{i}",
         "verified_by": "PMID 9", "why": "x " * 70, "in_house": False,
         "targets": ["stage:roi_dataset"]} for i in range(8)]


def use(entries):
    LCIT._cache = list(entries)


class Recorder(QObject):
    def __init__(self):
        super().__init__()
        self.urls = []

    @Slot("QUrl")
    def record(self, url):
        self.urls.append(url.toString())


rec = Recorder()
QDesktopServices.setUrlHandler("https", rec, "record")

print("--- the Evidence block ---")
use([PUB, INH, HIDDEN])
block = CIT.evidence_html("stage:detect")
check("has the Evidence heading", "<b>Evidence</b>" in block)
check("has the short citation", "Pub et al. 2000, J Test" in block)
check("exactly one DOI link per shown entry",
      (block.count('href="https://doi.org/10.1234/pub.1"'),
       block.count('href="https://doi.org/10.1234/near.2"')), (1, 1))
check("the link text is the DOI itself", ">doi:10.1234/pub.1</a>" in block)
check("the Why this method line", "<b>Why this method:</b>" in block)
check("the why is escaped", "Counts &lt;nuclei&gt; &amp; things." in block)
check("in-house: the badge words", "In-house method" in block)
check("in-house: the nearest paper", "<b>Nearest paper:</b> Near et al. 2001" in block)
check("in-house: a guide: link to its section",
      'href="guide:technical-guide.md#37-detection-and-measurement-05b-05c"' in block)
check("in-house: the guide link names the section",
      "technical guide: 3.7 Detection and measurement (05b, 05c)" in block)
check("in-house comes before the published one",
      block.index("Near et al.") < block.index("Pub et al."))
check("an unverified entry never reaches a card", "Hidden 2002" not in block)
check("no citations: empty string", CIT.evidence_html("stage:overviews"), "")
use(MANY)
many = CIT.evidence_html("stage:roi_dataset")
check("capped at 3 per card", many.count("doi.org/"), 3)
check("...then 'and N more, see Help > References'",
      "and 5 more, see Help &gt; References" in many)
use([PUB, INH])
check("two targets on one card list a shared paper once",
      CIT.evidence_html("stage:detect", "key:positivity.cut_k").count("pub.1\">"), 1)

print("--- the three hooks ---")
import json                                                     # noqa: E402
import ls_paths                                                 # noqa: E402
CFG = json.load(open(PATH, encoding="utf-8"))
study = W.Study(CFG.get("out_root") or TMP,
                ls_paths.Names(CFG.get("out_root") or TMP, ["AF568"], "multiplex"), CFG)
use([])
st_plain = SCR.stage_info(S.BY_ID["detect"], study)
use([PUB, INH])
st_cited = SCR.stage_info(S.BY_ID["detect"], study)
ev = CIT.evidence_html("stage:detect")
check("stage_info: the Evidence block for a cited stage", ev in st_cited and ev != "")
check("stage_info: it sits before the technical detail",
      st_cited.index("<b>Evidence</b>") < st_cited.index("Technical detail"))
check("stage_info: unchanged around it", st_cited.replace(ev, ""), st_plain)
use([])
ov = SCR.stage_info(S.BY_ID["overviews"], study)
use([PUB, INH])
check("stage_info: byte-identical for a stage with no citation",
      SCR.stage_info(S.BY_ID["overviews"], study), ov)

key = LC.BY_PATH["detection.abercrombie.enabled"]
use([])
key_plain = CD.key_info(key)
use([PUB])
key_cited = CD.key_info(key)
check("key_info: the Evidence block for a cited key", "doi.org/10.1234/pub.1" in key_cited)
check("key_info: unchanged text around it",
      key_cited.replace(CIT.evidence_html("key:" + key.path), ""), key_plain)
other = LC.BY_PATH["pixel_size_um"]
use([])
a = CD.key_info(other)
use([PUB])
check("key_info: byte-identical for a key with no citation", CD.key_info(other), a)

opt = next(o for o in W.OPTIONS["worklist"] if o.flag == "--min-sections")
use([])
o_plain = WG.OptionsPanel._info(opt, "worklist")
use([PUB])
o_cited = WG.OptionsPanel._info(opt, "worklist")
check("option (i): the Evidence block for a cited option", "doi.org/10.1234/pub.1" in o_cited)
check("option (i): byte-identical without a citation",
      o_cited.replace(CIT.evidence_html("option:worklist.min-sections"), ""), o_plain)
check("option (i): without a stage id, as before", WG.OptionsPanel._info(opt), o_plain)
row = WG.StageRow(S.BY_ID["worklist"], W.OPTIONS["worklist"])
check("StageRow hands its stage id to its options", row.options.sid, "worklist")

print("--- open_link: the allowlist ---")
rec.urls.clear()
check("https opens", CIT.open_link("https://doi.org/10.1234/pub.1"), True)
check("...through QDesktopServices", rec.urls, ["https://doi.org/10.1234/pub.1"])
rec.urls.clear()
check("file: is ignored", CIT.open_link("file:///etc/passwd"), False)
check("javascript: is ignored", CIT.open_link("javascript:alert(1)"), False)
check("http: (not https) is ignored", CIT.open_link("http://example.org"), False)
check("a guide: link with a path in it is ignored",
      CIT.open_link("guide:../../secret.md#x"), False)
check("nothing was opened by those", rec.urls, [])
CIT.GUIDE_OPENER = None
check("guide: without a viewer opens the GitHub copy",
      CIT.open_link("guide:technical-guide.md#37-x"), True)
check("...at the anchor", rec.urls[-1:],
      [CIT.guide_url("technical-guide.md", "37-x")])
opened = []
CIT.GUIDE_OPENER = lambda name, anchor: opened.append((name, anchor))
rec.urls.clear()
CIT.open_link("guide:technical-guide.md#37-x")
check("guide: with a viewer calls it with file and anchor",
      opened, [("technical-guide.md", "37-x")])
check("...and opens no browser", rec.urls, [])
CIT.GUIDE_OPENER = None

check("the page's GitHub guide base is app/updates.py's repository",
      CIT.guide_url("x.md"), LCIT.GUIDE_BASE + "x.md")

print("--- the popup: links, keyboard, focus ---")
use([PUB, INH])
host = QWidget()
host.resize(600, 400)
host.show()
btn = WG.InfoButton("Detect", lambda: "<p>Plain words.</p>" + CIT.evidence_html("stage:detect"),
                    host)
btn.move(20, 20)
btn.show()
host.activateWindow()
app.processEvents()
btn.setFocus()
btn.click()
app.processEvents()
pop = btn.popup
check("the popup opens", pop is not None and pop.isVisible())
check("the body does not open links itself", pop.body.openExternalLinks(), False)
check("focus is in the body on open", app.focusWidget() is pop.body)
rec.urls.clear()
pop.body.linkActivated.emit("https://doi.org/10.1234/pub.1")
check("a link click goes through open_link", rec.urls, ["https://doi.org/10.1234/pub.1"])
rec.urls.clear()
QTest.keyClick(pop.body, Qt.Key_Tab)
QTest.keyClick(pop.body, Qt.Key_Return)
app.processEvents()
check("one Tab then Enter opens the first link", rec.urls,
      ["https://doi.org/10.1234/near.2"])
check("the accessible description says it has references",
      btn.accessibleDescription(), "Explanation and references")
QTest.keyClick(pop, Qt.Key_Escape)
app.processEvents()
check("Esc closes the popup", pop.isVisible(), False)
check("...and focus is back on the (i) button", app.focusWidget() is btn)

print("--- the popup: size and place ---")
avail = btn.screen().availableGeometry()
long_body = "".join(f"<p>{'word ' * 60}</p>" for _ in range(40))
btn.set_body(long_body)
btn.click()
app.processEvents()
pop = btn.popup
geo = pop.frameGeometry()
check("a long card is no taller than 70% of the screen (plus its frame)",
      geo.height() <= avail.height() * 0.7 + 80)
check("...and lies inside the screen", avail.contains(geo))
check("...and scrolls", pop.scroll.verticalScrollBar().maximum() > 0)
pop.close()
r = QRect(0, 0, 1366, 728)
below = WG.place_popup(QSize(400, 300), QPoint(100, 100), 22, r)
check("place_popup: below the button when there is room", below, QPoint(100, 126))
above = WG.place_popup(QSize(400, 300), QPoint(100, 600), 22, r)
check("place_popup: above it near the bottom", above, QPoint(100, 296))
right = WG.place_popup(QSize(400, 300), QPoint(1300, 100), 22, r)
check("place_popup: pulled in from the right edge", right.x() + 400 <= 1366)
tall = WG.place_popup(QSize(400, 700), QPoint(100, 300), 22, r)
check("place_popup: a card that fits neither way stays on screen",
      tall.y() >= 0 and tall.y() + 700 <= 728)

print("--- the new buttons ---")
use([PUB, INH])
import ls_config as _LC                                         # noqa: E402
_LC.write_settings({"setup_advanced": True})
import main_window as MW                                        # noqa: E402
SCR.SetupScreen._steps_answer = lambda self, dlg: None
win = MW.MainWindow(REPO, config_path=PATH)
app.processEvents()


def found(parent, name):
    return parent.findChild(WG.InfoButton, name)


s = win.setup
cut = found(s, "info_cut_k")
check("Set up > Nucleus detection: the cut_k (i) exists", cut is not None)
if cut is not None:
    body = cut.body()
    check("...it gives the formula and the k in force",
          "1.4826" in body and "In force:" in body)
    check("...and the evidence for positivity.cut_k", "doi.org/10.1234/pub.1" in body)
auto = found(s, "info_detection_auto")
check("Set up > Nucleus detection: the auto-tuned thresholds (i)", auto is not None)
if auto is not None:
    check("...with detection.auto's evidence", "doi.org/10.1234/pub.1" in auto.body())
chk = found(win.lists["results"], "info_cut_check")
check("Results: the reagent k check (i) exists", chk is not None)
if chk is not None:
    check("...with the cut_k evidence", "doi.org/10.1234/pub.1" in chk.body())

action = [a for a in win.menuBar().actions() if a.menu()]
refs = [x for a in action for x in a.menu().actions() if x.text() == "References"]
check("Help > References is in the menu", len(refs), 1)
if refs:
    use([PUB, INH, HIDDEN])
    refs[0].trigger()
    app.processEvents()
    text = win._refs.browser.toPlainText()
    check("...lists the registry", "Pub et al. 2000" in text and "Near et al. 2001" in text)
    check("...but not an unverified entry", "Hidden 2002" not in text)
    check("...and does not open links itself", win._refs.browser.openLinks(), False)
    use([PUB, INH])

check("the main window registered its guide viewer",
      CIT.GUIDE_OPENER == win.open_guide_at)
win.open_guide_at("technical-guide.md", "37-detection-and-measurement-05b-05c")
app.processEvents()
cur = win._guide.browser.textCursor()
check("the guide viewer opens the technical guide at the section",
      cur.block().text().startswith("3.7 Detection and measurement"))
check("...as a heading", cur.block().blockFormat().headingLevel() > 0)
win._guide.close()

print("--- dialogs ---")
from new_study import NewStudyDialog                            # noqa: E402
dlg = NewStudyDialog()
for name, path in (("info_thickness", "section_thickness_um"), ("info_atlas", "atlas_source"),
                   ("info_reagent_declared", "reagent_controls.declared")):
    b = found(dlg, name)
    check(f"New study: {name}", b is not None and b.body() == CD.key_info(LC.BY_PATH[path]))
check("...and its body carries the evidence",
      "doi.org/10.1234/pub.1" in found(dlg, "info_thickness").body())
dlg.close()

import channel_editor as CEd                                    # noqa: E402
ed = CEd.ChannelEditor({"acquisition": {"layout": "multiplex", "channels": []}}, "multiplex")
b = found(ed, "info_channels")
check("Channel editor: the (i) above the table", b is not None)
check("...explains the method columns and has the evidence",
      b is not None and "Measured in" in b.body() and "doi.org/10.1234/pub.1" in b.body())
ed.close()

import reagent_dialog as RD                                     # noqa: E402


class _Dlg:
    study_markers = ["pERK"]

    def guess_subject(self, key):
        return "RC1"

    def guess_slide(self, key):
        return 1

    def change_pairing(self, key):
        pass


rrow = RD._Row(_Dlg(), "a.czi", "files", "a.czi", "name")
b = found(rrow, "info_reagent_kind")
check("Reagent control: the (i) beside Kind", b is not None)
check("...lists every kind and has the evidence",
      b is not None and all(RD.KIND_WORDS[k] in b.body() for k in RD.KIND_HELP)
      and "doi.org/10.1234/pub.1" in b.body())

steps = SCR.StepsDialog(["censor_clipped"])
b = found(steps, "info_step_censor_clipped")
check("Optional steps: an (i) per row, the setting's own text",
      b is not None and b.body() == CD.key_info(LC.BY_PATH["steps.censor_clipped"]))

print("--- the curator page: outside links leave, the curator stays ---")
try:
    from PySide6.QtCore import QEventLoop, QTimer, QUrl                  # noqa: E402
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile  # noqa: E402
    import curator_view as CV                                           # noqa: E402
except ImportError as exc:
    print("SKIP the curator page (%s)" % exc)
    CV = None
if CV is not None:
    U = QUrl
    check("outside: a DOI link is outside", CV.outside(U("https://doi.org/10.1/x"), 5000))
    check("outside: the local server is not",
          CV.outside(U("http://127.0.0.1:5000/curation/roi.html"), 5000), False)
    check("outside: another local port is", CV.outside(U("http://127.0.0.1:5001/"), 5000))
    check("outside: a blob: export is not", CV.outside(U("blob:http://127.0.0.1:5000/a"), 5000),
          False)
    check("outside: a data: URL is not", CV.outside(U("data:text/csv,a"), 5000), False)
    LINK = QWebEnginePage.NavigationType.NavigationTypeLinkClicked
    TYPED = QWebEnginePage.NavigationType.NavigationTypeTyped
    page = CV.CuratorPage(QWebEngineProfile.defaultProfile(), None, port=5000)
    rec.urls.clear()
    check("a clicked DOI link is refused as navigation",
          page.acceptNavigationRequest(U("https://doi.org/10.1/x"), LINK, True), False)
    check("...and opened in the system browser", rec.urls, ["https://doi.org/10.1/x"])
    rec.urls.clear()
    check("a click within the local server navigates as before",
          page.acceptNavigationRequest(U("http://127.0.0.1:5000/a.html"), LINK, True), True)
    check("a reload or typed load is left alone",
          page.acceptNavigationRequest(U("http://127.0.0.1:5000/a.html"), TYPED, True), True)
    check("a clicked blob: download is left to the download handler",
          page.acceptNavigationRequest(U("blob:http://127.0.0.1:5000/x"), LINK, True), True)
    check("an outside http (not https) link is refused but not opened",
          (page.acceptNavigationRequest(U("http://example.org/"), LINK, True), rec.urls),
          (False, []))
    pop = page.createWindow(QWebEnginePage.WebWindowType.WebBrowserTab)
    check("target=_blank gets a throwaway page", isinstance(pop, QWebEnginePage))
    pop.urlChanged.emit(U("https://doi.org/10.1/y"))
    check("...whose first URL goes to the system browser", rec.urls[-1:],
          ["https://doi.org/10.1/y"])

    # The real thing: a page in a view, a link clicked by script. Waits a few
    # seconds at most; offscreen Chromium may be slow to start.
    from PySide6.QtWebEngineWidgets import QWebEngineView                 # noqa: E402
    view = QWebEngineView()
    cpage = CV.CuratorPage(view.page().profile(), view, port=None)
    view.setPage(cpage)
    rec.urls.clear()

    def wait(cond, ms=8000):
        loop, t = QEventLoop(), QTimer()
        t.timeout.connect(lambda: loop.quit() if cond() else None)
        t.start(50)
        QTimer.singleShot(ms, loop.quit)
        loop.exec()
        t.stop()
        return cond()

    loaded = []
    cpage.loadFinished.connect(loaded.append)
    view.setHtml('<a id="a" href="https://doi.org/10.1/plain">p</a>'
                 '<a id="b" href="https://doi.org/10.1/blank" target="_blank" '
                 'rel="noopener noreferrer">b</a>', U("http://127.0.0.1:1/page.html"))
    if wait(lambda: loaded):
        before = cpage.url().toString()
        cpage.runJavaScript("document.getElementById('a').click()")
        check("in a real view: a plain DOI link opens outside",
              wait(lambda: "https://doi.org/10.1/plain" in rec.urls), True)
        check("...and the curator page has not navigated", cpage.url().toString(), before)
        cpage.runJavaScript("document.getElementById('b').click()")
        check("in a real view: a target=_blank DOI link opens outside",
              wait(lambda: "https://doi.org/10.1/blank" in rec.urls), True)
        check("...and the curator page has not navigated", cpage.url().toString(), before)
    else:
        print("SKIP the real view (the page did not load offscreen)")

print()
print("FAILED: %d" % FAILED if FAILED else "all passed")
sys.exit(1 if FAILED else 0)
