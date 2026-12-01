"""A white scale bar on a black strip below a picture, never over it.

Used by 01l for the scene pictures (`scene_render.scale_bar`). The bar's
length comes from the picture's own micrometres per pixel, which the caller
works out from the pixel size the CZI header states (Scaling/Items/Distance,
as 00 records it in manifest_files.csv `px_um`) times how many native pixels
each picture pixel averages. A picture whose CZI states no pixel size gets no
bar rather than a bar drawn from a guess.

The strip is ADDED below the picture: every pixel of the picture is kept as it
was, at its own resolution, and the strip can be cut off again exactly
(`remove`), because its height is recorded with the picture. That is what lets
the bar be switched on or off on pictures already drawn without reading the
scans again.
"""

import numpy as np

#: Bar lengths tried (um), longest first: the longest that takes at most
#: MAX_FRACTION of the picture's width is drawn.
STEPS = (5000, 2000, 1000, 500, 200, 100, 50, 20, 10, 5, 2, 1)
MAX_FRACTION = 0.2
WHITE = 255


def label(um):
    return f"{um} µm" if um < 1000 else f"{um / 1000:g} mm"


def length_for(um_px, width):
    """(um, px) of the bar for a picture `width` px wide at `um_px`, or None."""
    if not um_px or um_px <= 0 or width <= 0:
        return None
    for um in STEPS:
        px = int(round(um / um_px))
        if 1 <= px <= MAX_FRACTION * width:
            return um, px
    return None


def strip(width, um_px, channels=3):
    """(strip array, um) for a picture `width` px wide, or (None, None).

    Black, as tall as the label needs, with the bar and its length in white at
    the left. `channels` is 3 for RGB, 1 for grey (a 2-D array then)."""
    from PIL import Image, ImageDraw, ImageFont
    got = length_for(um_px, width)
    if got is None:
        return None, None
    um, px = got
    size = max(12, width // 90)
    try:
        font = ImageFont.load_default(size=size)
    except TypeError:                   # Pillow before 10.1: one small built-in size
        font = ImageFont.load_default()
        size = 11
    pad = size // 2
    text = label(um)
    height = pad * 2 + int(size * 1.4)
    if pad + px + size + font.getlength(text) > width:
        text = ""                                   # bar alone on a narrow picture
    mode = "RGB" if channels == 3 else "L"
    fill = (WHITE,) * 3 if channels == 3 else WHITE
    img = Image.new(mode, (width, height), 0)
    d = ImageDraw.Draw(img)
    thick = max(2, size // 4)
    y = pad + (int(size * 1.4) - thick) // 2
    d.rectangle([pad, y, pad + px - 1, y + thick - 1], fill=fill)
    if text:
        d.text((pad + px + size, pad), text, font=font, fill=fill)
    return np.asarray(img, np.uint8).copy(), um


def add(image, um_px):
    """(picture with the strip below, um, strip height) - or the picture
    unchanged with (None, 0) when no bar fits or the size is unknown."""
    a = np.asarray(image)
    s, um = strip(a.shape[1], um_px, 3 if a.ndim == 3 else 1)
    if s is None:
        return a, None, 0
    if a.ndim == 3 and a.shape[2] != 3:
        s = np.concatenate([s, np.full(s.shape[:2] + (a.shape[2] - 3,), WHITE, np.uint8)],
                           axis=2)
    return np.vstack([a, s.astype(a.dtype)]), um, s.shape[0]


def remove(image, strip_px):
    """The picture with a strip of `strip_px` rows cut off its foot."""
    a = np.asarray(image)
    n = int(strip_px or 0)
    return a[:-n] if 0 < n < a.shape[0] else a
