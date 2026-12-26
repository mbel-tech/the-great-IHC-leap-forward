"""The ROI curator page's layout contract.

The window was redesigned (docs/superpowers/specs/2026-12-15-curator-redesign-design.md)
by MOVING elements, never recreating them: the suites, the app, the tutorial
hooks and the Shotgun deck reach the page by id and by handler name. The
golden list holds every id and inline handler the page had before; each must
survive, each id exactly once.
"""
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(REPO, "scripts", "roi_curator_page.html")
GOLDEN = os.path.join(REPO, "tests", "golden", "curator_ids.txt")



def golden():
    ids, handlers, cur = [], [], None
    with open(GOLDEN, encoding="utf-8") as f:
        cur = ids
        for line in f:
            line = line.strip()
            if not line:
                continue
            if line == "# handlers":
                cur = handlers
                continue
            if line.startswith("#"):
                continue
            cur.append(line)
    return ids, handlers


def page():
    with open(PAGE, encoding="utf-8") as f:
        return f.read()


class LayoutContract(unittest.TestCase):
    def test_every_main_id_survives(self):
        html = page()
        ids, _ = golden()
        counts = {}
        for i in re.findall(r'\bid="([^"]+)"', html):
            counts[i] = counts.get(i, 0) + 1
        missing = [i for i in ids if i not in counts]
        twice = [i for i in ids if counts.get(i, 0) > 1]
        self.assertEqual(missing, [], "ids the redesign lost")
        self.assertEqual(twice, [], "ids now on two elements")

    def test_every_main_handler_survives(self):
        html = page()
        _, handlers = golden()
        missing = [h for h in handlers
                   if not re.search(r'on\w+="[^"]*\b' + h + r'\(', html)]
        self.assertEqual(missing, [], "inline handlers the redesign lost")


def section(html, start_pat, end_tag):
    a = re.search(start_pat, html)
    assert a, start_pat
    return html[a.start():html.index(end_tag, a.start())]


class RedesignLayout(unittest.TestCase):
    """docs/superpowers/specs/2026-12-15-curator-redesign-design.md"""

    def test_rail_cards_in_work_order(self):
        rail = section(page(), r'<nav id="rail"', "</nav>")
        titles = re.findall(r'<section class="cd"[^>]*><div class="cdh"><h3>([^<]+)</h3>', rail)
        self.assertEqual(titles[:4], ["Slide", "Plate", "Annotate", "Undo action"])

    def test_extra_card_holds_the_rare_commands(self):
        card = section(page(), r'<section class="cd" id="extraCard"', "</section>")
        for i in ("selBtn", "addRoiBtn", "outlineBtn", "outlineResetBtn", "lmBtn", "outlineOkBtn"):
            self.assertIn('id="%s"' % i, card)
        self.assertRegex(card, r'<button hidden id="outlineOkBtn"')

    def test_section_marks_in_the_right_panel(self):
        side = section(page(), r'<aside id="side"', "</aside>")
        for i in ("favBtn", "hardBtn", "noroiBtn", "exclBtn"):
            self.assertIn('id="%s"' % i, side)

    def test_slide_card_holds_rotate_cut_and_order(self):
        card = section(page(), r'<section class="cd" id="cdSlide"', "</section>")
        for i in ("rotBtn", "rotReset", "cutBtn", "cutJoin", "ordEarlier", "ordLater", "ordReset", "railHide"):
            self.assertIn('id="%s"' % i, card)

    def test_show_row_holds_the_layer_toggles(self):
        seg = section(page(), r'<div class="seg', "</div>")
        for i in ("dapiBtn", "markBtn", "hullBtn"):
            self.assertIn('id="%s"' % i, seg)

    def test_filters_live_in_the_filter_popover(self):
        pop = section(page(), r'<div id="filtPop"', "</div>")
        for i in ("favOnly", "hardOnly", "hideExcl"):
            self.assertIn('id="%s"' % i, pop)

    def test_export_controls_live_in_the_export_menu(self):
        menu = section(page(), r'<div id="expMenu"', "<!-- /expMenu -->")
        for i in ("expDirBtn", "expDirLbl", "sidesChk", "shotBtn", "shotRegBtn", "shotWhy", "expStat", "shotStat"):
            self.assertIn('id="%s"' % i, menu)
        self.assertIn('onclick="exportCsv()"', menu)

    def test_saved_time_in_the_header(self):
        self.assertIn('id="savedAt"', section(page(), r"<header>", "</header>"))

    def test_plate_slider_over_the_plate_pane(self):
        bar = section(page(), r'<div id="plBar"', "<!-- /plBar -->")
        for i in ("slider", "plName", "plGuess"):
            self.assertIn('id="%s"' % i, bar)


if __name__ == "__main__":
    unittest.main()
