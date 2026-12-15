"""Which version of its template a built curator page was made from.

A study keeps the curator page it built (out_root/.../roi_curator.html), and
the app opens that copy. Installing a newer version changes the template in the
program folder but not the copy, so a study begun before the update keeps
opening the old page and none of the new controls appear until somebody presses
Build page. This module gives the page a stamp of the template it was built
from, so the app can say the page is behind and ask for a rebuild.

The stamp is a short hash of the template text, read the way 04l reads it
(text mode, default newline handling), so a Windows checkout's CRLF does not
change it. A page with no stamp was built before stamps existed and counts as
behind: one rebuild, which keeps every decision, since curation lives in the
project and not in the page.
"""

import hashlib
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))

#: Curator stage id -> its page template in scripts/. Only pages built from a
#: template file are checked; the rest never report themselves behind.
TEMPLATES = {"roi_curator": "roi_curator_page.html"}

NAME = "ls-page-template"
_TAG = '<meta name="%s" content="%s">'
_FIND = re.compile(r'<meta name="%s" content="([0-9a-f]+)">' % NAME)
_HEAD = 4096          # the stamp goes in the first line or two


def stamp(template_text):
    """The stamp of a template's text."""
    return hashlib.sha1(template_text.encode("utf-8")).hexdigest()[:12]


def stamped(page, template_text):
    """`page` with the template's stamp after its charset line (or at the top)."""
    tag = _TAG % (NAME, stamp(template_text))
    at = page.find('<meta charset="utf-8">')
    if at < 0:
        return tag + "\n" + page
    at += len('<meta charset="utf-8">')
    return page[:at] + tag + page[at:]


def template_stamp(sid):
    """The stamp of the template this version of the program builds `sid` from,
    or None for a curator not built from a template file (or one unreadable)."""
    name = TEMPLATES.get(sid)
    if not name:
        return None
    try:
        with open(os.path.join(HERE, name), encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return None
    # 04l stamps the template as it fills it, icons already in (ls_icons), so
    # hash the same text: a changed icon set then also marks old pages.
    if "/*__ICONS__*/" in text:
        try:
            import ls_icons
            text = ls_icons.inject(text)
        except (OSError, ValueError):
            return None
    return stamp(text)


def built_stamp(path):
    """The stamp a built page carries, "" for a page with none, None if unreadable."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            head = fh.read(_HEAD)
    except OSError:
        return None
    m = _FIND.search(head)
    return m.group(1) if m else ""


def page_behind(sid, path):
    """True when the page at `path` was built from an older template than this
    program's. False when it is current, missing or unreadable, or `sid` is not
    built from a template file - only a page known to be behind says so."""
    now = template_stamp(sid)
    if now is None:
        return False
    built = built_stamp(path)
    return built is not None and built != now
