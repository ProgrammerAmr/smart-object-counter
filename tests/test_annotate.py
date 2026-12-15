"""Tests for counter.annotate. No model, no video: synthetic black frames."""

import ast
import sys
from pathlib import Path

import numpy as np
import pytest

from counter.annotate import (
    color_for_id,
    direction_arrow,
    draw,
    draw_timestamp,
    visible_objects,
)
from counter.counting import signed_distance
from counter.types import Line, Point, TrackedObject

H, W = 720, 1280


def blank() -> np.ndarray:
    return np.zeros((H, W, 3), dtype=np.uint8)


def obj(track_id: int, conf: float, box=(100.0, 100.0, 300.0, 250.0)) -> TrackedObject:
    return TrackedObject(
        track_id=track_id, class_id=2, class_name="car", box=box, confidence=conf
    )


LINE = Line(Point(100, 500), Point(1100, 520))
COUNTS = {"A->B": 3, "B->A": 1, "total": 4}


# --------------------------------------------------------------------------
# draw(): output shape, copy semantics
# --------------------------------------------------------------------------


def test_draw_keeps_shape_and_dtype() -> None:
    frame = blank()
    out = draw(frame, [obj(1, 0.9)], line=LINE, counts=COUNTS)
    assert out.shape == frame.shape
    assert out.dtype == frame.dtype


def test_draw_does_not_modify_input() -> None:
    frame = np.full((H, W, 3), 50, dtype=np.uint8)
    before = frame.copy()
    out = draw(frame, [obj(1, 0.9), obj(2, 0.4)], line=LINE, counts=COUNTS)
    assert out is not frame
    assert np.array_equal(frame, before)


def test_draw_actually_draws_something() -> None:
    assert draw(blank(), [obj(1, 0.9)]).any()
    assert draw(blank(), [], line=LINE).any()
    assert draw(blank(), [], counts=COUNTS).any()


def test_draw_with_nothing_returns_equal_copy() -> None:
    frame = blank()
    out = draw(frame, [])
    assert out is not frame
    assert np.array_equal(out, frame)


def test_object_below_display_conf_is_not_drawn() -> None:
    out = draw(blank(), [obj(1, 0.3)], display_conf=0.5)
    assert not out.any()


def test_object_at_edge_of_frame_does_not_crash() -> None:
    # Label would go above y=0: it must be placed inside the box instead.
    out = draw(blank(), [obj(1, 0.9, box=(0.0, 0.0, 50.0, 40.0))])
    assert out.any()


def test_box_is_drawn_in_the_track_color() -> None:
    o = obj(7, 0.9, box=(400.0, 300.0, 600.0, 450.0))
    out = draw(blank(), [o])
    # Middle of the right edge: only the box line is there (no label, no anchor).
    assert tuple(int(v) for v in out[375, 600]) == color_for_id(7)


# --------------------------------------------------------------------------
# visible_objects()
# --------------------------------------------------------------------------


def test_visible_objects_keeps_at_or_above_threshold_in_order() -> None:
    objects = [obj(1, 0.9), obj(2, 0.2), obj(3, 0.5), obj(4, 0.49)]
    kept = visible_objects(objects, 0.5)
    assert [o.track_id for o in kept] == [1, 3]


def test_visible_objects_zero_keeps_all() -> None:
    objects = [obj(1, 0.0), obj(2, 0.1)]
    assert visible_objects(objects, 0.0) == objects


@pytest.mark.parametrize("bad", [-0.1, 1.1])
def test_visible_objects_rejects_bad_threshold(bad: float) -> None:
    with pytest.raises(ValueError):
        visible_objects([obj(1, 0.9)], bad)


# --------------------------------------------------------------------------
# color_for_id()
# --------------------------------------------------------------------------


def test_same_id_same_color() -> None:
    assert color_for_id(42) == color_for_id(42)


def test_color_is_valid_bgr() -> None:
    for track_id in range(100):
        color = color_for_id(track_id)
        assert len(color) == 3
        assert all(isinstance(c, int) and 0 <= c <= 255 for c in color)


def test_neighbour_ids_get_different_colors() -> None:
    for track_id in range(50):
        assert color_for_id(track_id) != color_for_id(track_id + 1)


# --------------------------------------------------------------------------
# direction_arrow(): points from side + to side - (docs/05)
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        Line(Point(0, 100), Point(200, 100)),  # horizontal
        Line(Point(100, 0), Point(100, 200)),  # vertical
        Line(Point(10, 20), Point(300, 250)),  # diagonal
        Line(Point(300, 250), Point(10, 20)),  # same diagonal, reversed
    ],
)
def test_arrow_goes_from_plus_side_to_minus_side(line: Line) -> None:
    start, end = direction_arrow(line)
    assert signed_distance(start, line) > 0
    assert signed_distance(end, line) < 0


def test_arrow_rejects_zero_length_line() -> None:
    with pytest.raises(ValueError):
        direction_arrow(Line(Point(5, 5), Point(5, 5)))


# --------------------------------------------------------------------------
# Import rules: drawing only (CLAUDE.md rule 5, ADR-0004)
# --------------------------------------------------------------------------


def test_annotate_imports_only_stdlib_cv2_numpy_and_counter() -> None:
    path = Path(__file__).resolve().parents[1] / "src" / "counter" / "annotate.py"
    allowed = set(sys.stdlib_module_names) | {"cv2", "numpy", "counter"}
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            roots = [alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots = [node.module.split(".")[0]]
        else:
            continue
        for root in roots:
            assert root in allowed, f"annotate.py imports {root!r}"


def test_draw_timestamp_draws_bottom_left_on_a_copy() -> None:
    frame = blank()
    out = draw_timestamp(frame, 150, 60.0)
    assert not frame.any()  # input unchanged
    assert out.shape == frame.shape
    assert out[H - 40 :, :300].any()  # text in the bottom-left corner
    assert not out[: H - 40].any()  # nothing anywhere else


def test_draw_timestamp_rejects_bad_fps() -> None:
    with pytest.raises(ValueError):
        draw_timestamp(blank(), 0, 0.0)
