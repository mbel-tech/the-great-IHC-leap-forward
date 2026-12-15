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


if __name__ == "__main__":
    unittest.main()
