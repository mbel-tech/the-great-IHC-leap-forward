"""The one colour window every colour setting opens.

It is Qt's own colour dialog with two additions: its Custom colours row holds
the Okabe-Ito colours (Okabe & Ito 2008, Color Universal Design; recommended
for figures by Wong 2011, Nat Methods, doi:10.1038/nmeth.1618), which readers
with the common colour-vision deficiencies can still tell apart, and a tip
above it saying so. It only suggests: the colour the window opens on is the
setting's current one, and nothing is saved until the user presses OK.

The palette is ls_roi_pictures.PALETTE's first eight entries, which is
Okabe-Ito with white in place of black (black does not show on a dark
micrograph), so the region colours of the ROI pictures and these suggestions
can never disagree.

Qt's dialog, not the platform's: the macOS colour panel ignores Qt's custom
colours, so the suggestions would not be there on a Mac.
"""

import os

import ls_icons as LI
import ls_roi_pictures as RP
import theme as T

#: The icon beside the tip: Material Symbols "visibility" (an eye), from the
#: app's own icon font (scripts/icons, tools/build_icons.py).
TIP_ICON = "visibility"
_FAMILY = []                                # the loaded icon font's family, once

#: The Okabe-Ito colours, in Okabe & Ito's order, white for black.
OKABE_ITO = tuple(RP.PALETTE[:8])
#: Their names, for the tip and for tests.
NAMES = ("orange", "sky blue", "bluish green", "yellow", "blue", "vermillion",
         "reddish purple", "white")

#: The tip over a colour drawn on a micrograph (outlines, labels, regions).
TIP_DARK = ("<b>Tip:</b> the <b>Custom colors</b> row holds the Okabe-Ito colours, "
            "which colour-blind readers can still tell apart (Okabe &amp; Ito 2008; "
            "Wong 2011). Blue is faint on dark pictures, and a colour a channel is "
            "already drawn in will hide in it.")
#: The tip over a channel's own colour, which mixes with the others.
TIP_CHANNEL = ("<b>Tip:</b> avoid red together with green. Magenta and green, with a "
               "blue or cyan counterstain, stay apart for colour-blind readers "
               "(Wong 2011). The Okabe-Ito colours in <b>Custom colors</b> suit "
               "outlines and labels better than mixed channels.")


def _slot(k):
    """Qt fills its custom colour grid down the columns (two rows); put the
    first four colours along the top row and the next four below them."""
    return 2 * k if k < 4 else 2 * (k - 4) + 1


def seed_custom_colours():
    """Put the Okabe-Ito colours into Qt's custom colour slots 0-7.

    The slots are shared by every colour window of the app; 8-15 stay the
    user's. Called before each window opens, so a colour the user added over
    one of them is back to Okabe-Ito next time.
    """
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QColorDialog
    for k, hexs in enumerate(OKABE_ITO):
        QColorDialog.setCustomColor(_slot(k), QColor(hexs))


def _icon_label():
    """An eye from the icon font, or None when the font cannot be loaded."""
    from PySide6.QtGui import QFont, QFontDatabase
    from PySide6.QtWidgets import QLabel
    try:
        if not _FAMILY:
            fid = QFontDatabase.addApplicationFont(os.path.join(LI.ICONS_DIR, "ls-symbols.ttf"))
            fams = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
            _FAMILY.append(fams[0] if fams else "")
        cp = LI.codepoints()[TIP_ICON]
    except (OSError, ValueError, KeyError):
        return None
    if not _FAMILY[0]:
        return None
    icon = QLabel(chr(cp))
    icon.setObjectName("okabe_ito_icon")
    font = QFont(_FAMILY[0])
    font.setPixelSize(22)
    icon.setFont(font)
    icon.setStyleSheet(f"color:{T.ACCENT};background:transparent;border:none")
    icon.setAccessibleName("Colour-blind safe")
    return icon


def make_dialog(initial, parent=None, title="Colour", channel=False):
    """The colour window, not yet shown: Qt's dialog with the tip on top."""
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QColorDialog, QLabel
    seed_custom_colours()
    dlg = QColorDialog(QColor(initial), parent)
    dlg.setOption(QColorDialog.DontUseNativeDialog, True)
    dlg.setWindowTitle(title)
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QFrame, QHBoxLayout
    box = QFrame()
    box.setObjectName("okabe_ito_box")
    box.setStyleSheet(f"QFrame#okabe_ito_box{{background:{T.ACCENT_BG};"
                      f"border:1px solid {T.ACCENT_LINE}}}")
    row = QHBoxLayout(box)
    row.setContentsMargins(6, 6, 6, 6)
    icon = _icon_label()
    if icon is not None:
        row.addWidget(icon, 0, Qt.AlignTop)
    tip = QLabel(TIP_CHANNEL if channel else TIP_DARK)
    tip.setObjectName("okabe_ito_tip")
    tip.setWordWrap(True)
    tip.setStyleSheet(f"color:{T.TEXT};background:transparent;border:none")
    row.addWidget(tip, 1)
    lay = dlg.layout()
    if lay is not None and hasattr(lay, "insertWidget"):
        lay.insertWidget(0, box)
    else:                                   # a Qt whose dialog lays out otherwise
        dlg.setToolTip(tip.text())
    return dlg


def get_colour(initial, parent=None, title="Colour", channel=False):
    """Ask for a colour: a QColor, invalid when the user cancelled.

    A drop-in for QColorDialog.getColor(initial, parent, title).
    """
    from PySide6.QtGui import QColor
    dlg = make_dialog(initial, parent, title, channel)
    return dlg.selectedColor() if dlg.exec() else QColor()
