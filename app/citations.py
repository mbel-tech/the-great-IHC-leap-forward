"""The Evidence block of an (i) card, and where its links may go.

The registry (scripts/ls_citations.py) says which papers stand behind a stage,
a setting or an option; this module turns that into the few lines a card
shows, in the popup's rich text, and routes a click on one of its links.

Links are an allowlist, because the registry is data: https opens in the
system browser, `guide:<file>#<anchor>` opens the technical guide at that
section (in the app when the guide is beside the code, else on GitHub), and
anything else - file:, javascript:, a bare word - is ignored.
"""

import html
import re

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

import ls_citations as LCIT
import theme as T
import updates as UP

#: The in-house badge: words on a tint, never colour alone. Dark amber on pale
#: yellow stays above 4.5:1 where the theme's lighter warning colour would not.
BADGE = "background-color:#fff8c5; color:#7d4e00; font-weight:600"

#: The foot of a card that has links: how to reach them without a mouse.
KEYS_HINT = "Tab to a link, Enter opens it in your browser, Esc closes."

#: What a `guide:` link calls: fn(file_name, anchor). The main window sets it
#: to its guide viewer; None opens the GitHub copy instead.
GUIDE_OPENER = None

_GUIDE_FILE = re.compile(r"^[A-Za-z0-9_.-]+\.md$")


def _esc(text):
    return html.escape(str(text or ""), quote=True)


def guide_url(name, anchor=""):
    """The GitHub copy of docs/guides/<name>, at an anchor."""
    url = f"https://github.com/{UP.REPO_SLUG}/blob/main/docs/guides/{name}"
    return url + (f"#{anchor}" if anchor else "")


def entries_for(*targets):
    """The entries shown for these targets together: in-house first, one per paper."""
    seen, dois, out = set(), set(), []
    for t in targets:
        for e in LCIT.for_target(t):
            doi = e["doi"].strip().lower()
            if e["id"] in seen or (doi in dois and not e.get("in_house")):
                continue
            seen.add(e["id"])
            dois.add(doi)
            out.append(e)
    out.sort(key=lambda e: 0 if e.get("in_house") else 1)
    return out


def _doi_link(e):
    doi = e["doi"].strip()
    return f"<a href=\"https://doi.org/{_esc(doi)}\">doi:{_esc(doi)}</a>"


def _guide_words(guide):
    """The link text of a guide link: the section's own heading where we can read it."""
    name, _, anchor = guide.partition("#")
    heading = LCIT.guide_heading(name, anchor) if anchor else None
    what = "technical guide" if name == "technical-guide.md" else name.rsplit(".", 1)[0]
    return f"{what}: {heading.replace('`', '')}" if heading else what


def _entry_html(e):
    why = (f"<span style='{T.QUIET}'><b>Why this method:</b> {_esc(e.get('why'))}</span>"
           if e.get("why") else "")
    if not e.get("in_house"):
        return (f"<p>{_esc(e['short'])} &nbsp;{_doi_link(e)}"
                + (f"<br>{why}" if why else "") + "</p>")
    guide = e.get("guide") or ""
    how = (f"<br><b>How it works:</b> <a href=\"guide:{_esc(guide)}\">"
           f"{_esc(_guide_words(guide))}</a>" if guide else "")
    return (f"<p><span style='{BADGE}'>&nbsp;In-house method&nbsp;</span> "
            "No published method does exactly this.</p>"
            f"<p><b>Nearest paper:</b> {_esc(e['short'])} &nbsp;{_doi_link(e)}"
            + (f"<br>{why}" if why else "") + how + "</p>")


def evidence_html(*targets):
    """The Evidence block for these targets, or "" when there is none.

    At most MAX_PER_CARD entries; the rest are counted and left to Help >
    References, so a card never grows past a screen.
    """
    try:
        found = entries_for(*targets)
    except (OSError, ValueError):           # a broken registry must not break a card
        return ""
    if not found:
        return ""
    cap = LCIT.MAX_PER_CARD
    parts = ["<hr>", "<p><b>Evidence</b></p>"]
    parts += [_entry_html(e) for e in found[:cap]]
    if len(found) > cap:
        parts.append(f"<p style='{T.QUIET}'>and {len(found) - cap} more, "
                     "see Help &gt; References</p>")
    parts.append(f"<p style='{T.QUIET}'><i>{KEYS_HINT}</i></p>")
    return "".join(parts)


def references_html():
    """Help > References: every shown entry in the registry, with where it is used."""
    entries = [e for e in LCIT.load() if LCIT.shown(e)]
    entries.sort(key=lambda e: e["short"].lower())
    parts = [f"<p>The published methods behind the pipeline's steps and settings, "
             f"{len(entries)} papers. In-house steps name the nearest paper and the "
             "section of the technical guide that says how they work.</p>"]
    for e in entries:
        badge = (f" <span style='{BADGE}'>&nbsp;In-house method&nbsp;</span>"
                 if e.get("in_house") else "")
        where = ", ".join(_esc(t) for t in e.get("targets") or []) or "general"
        guide = e.get("guide")
        how = (f"<br><b>How it works:</b> <a href=\"guide:{_esc(guide)}\">"
               f"{_esc(_guide_words(guide))}</a>" if guide else "")
        parts.append(f"<p><b>{_esc(e['short'])}</b>{badge} &nbsp;{_doi_link(e)}<br>"
                     f"{_esc(e.get('why'))}{how}<br>"
                     f"<span style='{T.QUIET}'>Used for: {where}</span></p>")
    return "".join(parts)


def open_link(url):
    """Open a link from a card. Returns True when it was one we open."""
    url = url.toString() if isinstance(url, QUrl) else str(url or "")
    if url.lower().startswith("https://"):
        QDesktopServices.openUrl(QUrl(url))
        return True
    if url.startswith("guide:"):
        name, _, anchor = url[len("guide:"):].partition("#")
        if not _GUIDE_FILE.match(name):
            return False
        if GUIDE_OPENER is not None:
            GUIDE_OPENER(name, anchor)
        else:
            QDesktopServices.openUrl(QUrl(guide_url(name, anchor)))
        return True
    return False
