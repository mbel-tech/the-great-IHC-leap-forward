"""ls_imagej_roi: polygon ROIs Fiji can open, written without a dependency."""

import os
import sys
import zipfile

HERE_ = __import__("os").path.dirname(__import__("os").path.abspath(__file__))
__import__("sys").path.insert(0, HERE_)
import _plainrun  # noqa: E402
try:
    import pytest  # noqa: E402
except ImportError:
    pytest = _plainrun

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import ls_imagej_roi as R  # noqa: E402


def test_magic_and_type():
    b = R.polygon_roi_bytes([0, 10, 10], [0, 0, 10], "t")
    assert b[:4] == b"Iout" and b[6] == R.TYPE_POLYGON


def test_float_round_trip():
    xs, ys = [10.25, 200.5, 180.75, 12.125], [5.5, 7.25, 300.0, 280.5]
    gx, gy, name = R.read_polygon_roi(R.polygon_roi_bytes(xs, ys, "AN1_s01a_sc00_tissue_0"))
    assert gx == pytest.approx(xs, abs=1e-4) and gy == pytest.approx(ys, abs=1e-4)
    assert name == "AN1_s01a_sc00_tissue_0"


def test_integer_coordinates_relative_to_bounds():
    import struct
    b = R.polygon_roi_bytes([10.7, 20.2, 15.0], [3.9, 3.0, 9.5])
    top, left, bottom, right = struct.unpack_from(">hhhh", b, 8)
    assert (top, left, bottom, right) == (3, 10, 10, 21)
    ints = struct.unpack_from(">6h", b, 64)
    assert ints == (0, 10, 5, 0, 0, 6)


def test_zip_in_order(tmp_path):
    p = tmp_path / "x.zip"
    R.write_roi_zip(str(p), [("b", [0, 5, 5], [0, 0, 5]), ("a", [1, 6, 6], [1, 1, 6])])
    with zipfile.ZipFile(p) as zf:
        assert zf.namelist() == ["b.roi", "a.roi"]
        xs, _ys, name = R.read_polygon_roi(zf.read("a.roi"))
    assert name == "a" and xs == pytest.approx([1, 6, 6])


def test_refuses_too_few_corners():
    with pytest.raises(ValueError):
        R.polygon_roi_bytes([0, 1], [0, 1])


if __name__ == "__main__":
    _plainrun.main(globals())
