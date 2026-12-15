"""A curator page built by an older version of the program says so.

A study keeps the ROI curator page it built, and updating the app does not
rebuild it, so new controls (Interpolate plate assignment, in v2.10) never
appeared in a study begun earlier. 04l now stamps the page with its template;
the row says the page is behind until Build page is pressed, without marking
anything made from the curator's export out of date.

Run:  python tests/test_page_stamp.py
"""

import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, "app"), os.path.join(ROOT, "scripts")]

import ls_page_stamp as P                                       # noqa: E402

fails = 0


def chk(label, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(("PASS " if ok else "FAIL ") + label + ("" if ok else f"   got {got!r} want {want!r}"))


tpl = '<!doctype html>\n<meta charset="utf-8"><title>ROI curator</title>\n<p>__X__</p>\n'
page = P.stamped(tpl.replace("__X__", "filled"), tpl)
chk("the stamp goes after the charset line", page.splitlines()[1].startswith(
    '<meta charset="utf-8"><meta name="ls-page-template"'), True)
chk("...and nothing else changes", page.replace(
    '<meta name="ls-page-template" content="%s">' % P.stamp(tpl), ""),
    tpl.replace("__X__", "filled"))
chk("a page with no charset line gets it at the top",
    P.stamped("<p>x</p>", tpl).startswith('<meta name="ls-page-template"'), True)

with open(os.path.join(P.HERE, "roi_curator_page.html"), encoding="utf-8") as fh:
    real = fh.read()
# 04l stamps the template as it fills it: icons already put in (ls_icons).
import ls_icons
real = ls_icons.inject(real)
chk("the stamp ignores Windows line ends (read as 04l reads it)",
    P.stamp(real.replace("\r\n", "\n")), P.template_stamp("roi_curator"))

with tempfile.TemporaryDirectory() as d:
    def put(name, text):
        p = os.path.join(d, name)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
        return p
    cur = put("cur.html", P.stamped(real, real))
    old = put("old.html", P.stamped(real, real + "<!-- older -->"))
    none = put("none.html", real)
    chk("a page built from this template is current", P.page_behind("roi_curator", cur), False)
    chk("a page built from another template is behind", P.page_behind("roi_curator", old), True)
    chk("a page from before stamps is behind (one rebuild)", P.page_behind("roi_curator", none), True)
    chk("a missing page is not reported", P.page_behind("roi_curator", os.path.join(d, "x")), False)
    chk("a curator with no template file never is", P.page_behind("level_curator", none), False)

    # ---- the row ---------------------------------------------------------
    try:
        import screens as SC
        import stages as S
        import workflow as W
    except Exception as exc:                                    # noqa: BLE001
        print(f"SKIP the row: app modules do not import here ({exc})")
        SC = None
    if SC is not None:
        st = S.BY_ID["roi_curator"]
        os.makedirs(os.path.join(d, os.path.dirname(st.curator)), exist_ok=True)
        study = types.SimpleNamespace(out_root=d)
        target = os.path.join(d, st.curator)
        real_state, real_decided = W.state, W.decided
        W.state = lambda s, *a, **k: "done"
        W.decided = lambda *a, **k: True
        try:
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(real)
            got = SC.stage_status(st, study, {})
            chk("an old page's row is out of date", got[0], "outdated")
            chk("...and says to press Build page", "press Build page" in got[1], True)
            # Display only: workflow.outdated - which plans reruns and marks
            # 05a and on - does not look at the page at all.
            chk("...for the row only: the run plan's test never reads the page",
                "page_behind" in open(W.__file__, encoding="utf-8").read(), False)
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(P.stamped(real, real))
            chk("a rebuilt page's row is done again", SC.stage_status(st, study, {}),
                ("done", "Decisions exported"))
        finally:
            W.state, W.decided = real_state, real_decided

print("\nALL PASS" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
