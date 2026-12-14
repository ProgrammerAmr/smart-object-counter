"""Tests for counter.counting. Pure Python: no video, no model.

Test numbers like [T1] refer to docs/05-counting-algorithm.md §6.

Main test geometry: horizontal line A=(0, 100) -> B=(200, 100).
For it, signed distance = y - 100, so with buffer_px = 10:
    y >= 110 -> side "+"   (below the line in the image)
    y <=  90 -> side "-"   (above the line)
    otherwise -> buffer
Moving from "+" to "-" (y decreasing) is direction "A->B".
"""

import ast
import math
import sys
from pathlib import Path

import pytest

import counter.counting as counting_module
from counter.counting import (
    bottom_center,
    path_crosses_segment,
    signed_distance,
    zone_of,
)
from counter.types import Line, Point

H_LINE = Line(Point(0, 100), Point(200, 100))
DIAG_LINE = Line(Point(0, 0), Point(200, 200))


# --------------------------------------------------------------------------
# Geometry helpers
# --------------------------------------------------------------------------


def test_bottom_center_of_box() -> None:  # [T12]
    assert bottom_center((10, 20, 30, 40)) == Point(20, 40)


def test_signed_distance_horizontal_line() -> None:
    assert signed_distance(Point(50, 130), H_LINE) == pytest.approx(30)
    assert signed_distance(Point(50, 70), H_LINE) == pytest.approx(-30)
    assert signed_distance(Point(50, 100), H_LINE) == 0


def test_signed_distance_is_in_pixels_for_any_line_length() -> None:
    short_line = Line(Point(0, 100), Point(20, 100))
    assert signed_distance(Point(50, 130), short_line) == pytest.approx(30)


def test_signed_distance_diagonal_line() -> None:
    # Distance from (x, y) to the line y = x is |y - x| / sqrt(2) = 100 / sqrt(2) = 50 * sqrt(2).
    expected = 50 * math.sqrt(2)
    assert signed_distance(Point(150, 50), DIAG_LINE) == pytest.approx(-expected)
    assert signed_distance(Point(50, 150), DIAG_LINE) == pytest.approx(expected)


def test_signed_distance_zero_length_line_raises() -> None:
    with pytest.raises(ValueError):
        signed_distance(Point(1, 1), Line(Point(5, 5), Point(5, 5)))


@pytest.mark.parametrize(
    ("dist", "expected"),
    [
        (10, "+"),
        (25, "+"),
        (-10, "-"),
        (-25, "-"),
        (9.9, "buffer"),
        (-9.9, "buffer"),
        (0, "buffer"),
    ],
)
def test_zone_of(dist: float, expected: str) -> None:
    assert zone_of(dist, buffer_px=10) == expected


def test_path_through_segment_middle_crosses() -> None:
    assert path_crosses_segment(Point(100, 130), Point(100, 70), H_LINE)


@pytest.mark.parametrize("x", [0, 200])
def test_path_through_segment_endpoint_crosses(x: float) -> None:
    # t = 0 (at A) and t = 1 (at B) both count.
    assert path_crosses_segment(Point(x, 130), Point(x, 70), H_LINE)


@pytest.mark.parametrize("x", [-0.5, 200.5, 300])
def test_path_beside_segment_does_not_cross(x: float) -> None:
    assert not path_crosses_segment(Point(x, 130), Point(x, 70), H_LINE)


def test_path_on_one_side_does_not_cross() -> None:
    assert not path_crosses_segment(Point(100, 130), Point(150, 120), H_LINE)


def test_diagonal_path_crosses_diagonal_segment() -> None:
    assert path_crosses_segment(Point(50, 150), Point(150, 50), DIAG_LINE)


# --------------------------------------------------------------------------
# Module rule: no third-party imports (M1 acceptance criterion)
# --------------------------------------------------------------------------


def test_counting_imports_only_stdlib_and_own_package() -> None:
    source = Path(counting_module.__file__).read_text()
    allowed = set(sys.stdlib_module_names) | {"counter"}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            roots = [alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level > 0:  # relative import, e.g. "from .types import X"
                continue
            roots = [(node.module or "").split(".")[0]]
        else:
            continue
        for root in roots:
            assert root in allowed, f"counting.py imports third-party module {root!r}"
