"""ImageJ / Fiji ROI files, written without a dependency.

Only what the tissue outlines need: a POLYGON roi with sub-pixel coordinates
and a name, and a zip of several (Fiji's ROI Manager opens a .zip of .roi
files directly). The layout follows ImageJ's own `ij.io.RoiEncoder` /
`RoiDecoder`: a 64-byte big-endian header, the integer coordinates relative
to the bounding box, the float coordinates (absolute), then a 64-byte second
header and the name as UTF-16BE.

Coordinates are image pixels with ImageJ's convention, which is the curator's:
pixel i spans [i, i+1].
"""

import io
import math
import os
import struct
import zipfile

VERSION = 228
TYPE_POLYGON = 0
SUB_PIXEL_RESOLUTION = 128
HEADER_SIZE = 64
HEADER2_SIZE = 64


def polygon_roi_bytes(xs, ys, name=""):
    """One polygon ROI as the bytes of a .roi file."""
    xs = [float(x) for x in xs]
    ys = [float(y) for y in ys]
    n = len(xs)
    if n != len(ys) or n < 3:
        raise ValueError("a polygon needs at least three corners, as many x as y")
    if n > 65535:
        raise ValueError("ImageJ polygon ROIs hold at most 65535 corners")
    left, top = math.floor(min(xs)), math.floor(min(ys))
    right, bottom = math.ceil(max(xs)), math.ceil(max(ys))
    for v in (left, top, right, bottom):
        if not -32768 <= v <= 32767:
            raise ValueError("ROI bounds outside ImageJ's 16-bit range: %r" % v)
    ints = [int(math.floor(x)) - left for x in xs] + [int(math.floor(y)) - top for y in ys]
    body = struct.pack(">%dh" % (2 * n), *ints) + struct.pack(">%df" % (2 * n), *(xs + ys))
    header2_offset = HEADER_SIZE + len(body)
    name_offset = header2_offset + HEADER2_SIZE

    h = bytearray(HEADER_SIZE)
    h[0:4] = b"Iout"
    struct.pack_into(">h", h, 4, VERSION)
    h[6] = TYPE_POLYGON
    struct.pack_into(">hhhh", h, 8, top, left, bottom, right)
    struct.pack_into(">H", h, 16, n)
    struct.pack_into(">h", h, 50, SUB_PIXEL_RESOLUTION)
    struct.pack_into(">i", h, 60, header2_offset)

    h2 = bytearray(HEADER2_SIZE)
    struct.pack_into(">ii", h2, 16, name_offset, len(name))
    return bytes(h) + body + bytes(h2) + name.encode("utf-16-be")


def read_polygon_roi(data):
    """(xs, ys, name) from the bytes of a polygon .roi - the sub-pixel
    coordinates when the file has them, else the integer ones."""
    if data[0:4] != b"Iout":
        raise ValueError("not an ImageJ ROI")
    if data[6] != TYPE_POLYGON:
        raise ValueError("not a polygon ROI (type %d)" % data[6])
    top, left = struct.unpack_from(">hh", data, 8)
    n = struct.unpack_from(">H", data, 16)[0]
    options = struct.unpack_from(">h", data, 50)[0]
    h2 = struct.unpack_from(">i", data, 60)[0]
    ints = struct.unpack_from(">%dh" % (2 * n), data, HEADER_SIZE)
    if options & SUB_PIXEL_RESOLUTION:
        fl = struct.unpack_from(">%df" % (2 * n), data, HEADER_SIZE + 4 * n)
        xs, ys = list(fl[:n]), list(fl[n:])
    else:
        xs = [left + v for v in ints[:n]]
        ys = [top + v for v in ints[n:]]
    name = ""
    if h2 and h2 + HEADER2_SIZE <= len(data):
        off, ln = struct.unpack_from(">ii", data, h2 + 16)
        if off and ln:
            name = data[off:off + 2 * ln].decode("utf-16-be")
    return xs, ys, name


def write_roi_zip(path, rois):
    """A Fiji ROI Manager zip at `path`: `rois` is [(name, xs, ys)], kept in
    order. Written to a temporary name and swapped in whole."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, xs, ys in rois:
            zf.writestr(name + ".roi", polygon_roi_bytes(xs, ys, name))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(buf.getvalue())
    os.replace(tmp, path)
