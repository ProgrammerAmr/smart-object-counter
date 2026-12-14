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
    CounterConfig,
    LineCounter,
    bottom_center,
    path_crosses_segment,
    signed_distance,
    zone_of,
)
from counter.types import CrossingEvent, Line, Point, TrackedObject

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


# --------------------------------------------------------------------------
# LineCounter: test helpers
# --------------------------------------------------------------------------

FPS = 30.0


def obj(
    track_id: int, x: float, y: float, class_name: str = "car", confidence: float = 0.9
) -> TrackedObject:
    """A TrackedObject whose bottom-center anchor is exactly (x, y)."""
    return TrackedObject(
        track_id=track_id,
        class_id=2,
        class_name=class_name,
        box=(x - 10, y - 20, x + 10, y),
        confidence=confidence,
    )


def run(counter: LineCounter, frames: list[list[TrackedObject]]) -> list[CrossingEvent]:
    """Feed one update() per frame (frame_index 0, 1, 2, ...); return all events."""
    events: list[CrossingEvent] = []
    for i, objects in enumerate(frames):
        events += counter.update(i, i / FPS, objects)
    return events


def ys(track_id: int, *y_values: float | None, x: float = 100) -> list[list[TrackedObject]]:
    """Frames for one object moving vertically; None means absent in that frame."""
    return [[] if y is None else [obj(track_id, x, y)] for y in y_values]


# --------------------------------------------------------------------------
# LineCounter: docs/05 §6 tests
# --------------------------------------------------------------------------


def test_straight_crossing_plus_to_minus_is_a_to_b() -> None:  # [T1]
    events = run(LineCounter(H_LINE), ys(1, 130, 120, 70, 60))
    assert events == [
        CrossingEvent(frame_index=3, time_s=3 / FPS, track_id=1, class_name="car", direction="A->B")
    ]


def test_straight_crossing_minus_to_plus_is_b_to_a() -> None:  # [T2]
    events = run(LineCounter(H_LINE), ys(1, 70, 80, 130, 140))
    assert [e.direction for e in events] == ["B->A"]


def test_cross_and_come_back_gives_two_opposite_events() -> None:  # [T3]
    events = run(LineCounter(H_LINE), ys(1, 130, 70, 70, 130, 130))
    assert [e.direction for e in events] == ["A->B", "B->A"]


def test_jitter_inside_buffer_gives_no_event() -> None:  # [T4]
    events = run(LineCounter(H_LINE), ys(1, 130, 105, 95, 102, 98, 100, 130))
    assert events == []


def test_single_frame_outside_buffer_is_debounced() -> None:  # [T5]
    events = run(LineCounter(H_LINE), ys(1, 130, 70, 130, 130))
    assert events == []


def test_diagonal_line_crossing() -> None:  # [T6]
    # (50, 150) is on side "+", (150, 50) on side "-"; the path meets y = x at (100, 100).
    frames = [[obj(1, 50, 150)], [obj(1, 150, 50)], [obj(1, 150, 50)]]
    events = run(LineCounter(DIAG_LINE), frames)
    assert [e.direction for e in events] == ["A->B"]


def test_passing_beside_segment_gives_no_event() -> None:  # [T7]
    counter = LineCounter(H_LINE)
    events = run(counter, ys(1, 130, 70, 70, x=300))  # x = 300 is past B
    assert events == []
    # The side still changes, so a later real crossing is judged from the new side.
    assert counter.confirmed_side(1) == "-"


@pytest.mark.parametrize(("y", "side"), [(130, "+"), (70, "-")])
def test_first_appearance_gives_no_event(y: float, side: str) -> None:  # [T8]
    counter = LineCounter(H_LINE)
    assert run(counter, ys(1, y, y, y)) == []
    assert counter.confirmed_side(1) == side


def test_two_objects_crossing_in_same_frame() -> None:  # [T9]
    frames = [
        [obj(1, 50, 130), obj(2, 150, 70)],
        [obj(1, 50, 70), obj(2, 150, 130)],
        [obj(1, 50, 70), obj(2, 150, 130)],
    ]
    events = run(LineCounter(H_LINE), frames)
    assert {(e.track_id, e.direction) for e in events} == {(1, "A->B"), (2, "B->A")}


def test_state_is_forgotten_after_forget_after_frames() -> None:  # [T10]
    counter = LineCounter(H_LINE, CounterConfig(forget_after_frames=3))
    run(counter, ys(1, 130, None, None, None))  # seen once, then absent 3 calls
    assert counter.tracked_ids == {1}  # exactly forget_after_frames missing: kept
    counter.update(4, 4 / FPS, [])
    assert counter.tracked_ids == frozenset()  # one more: gone
    # Coming back on the other side is now a fresh first appearance: no event.
    assert counter.update(5, 5 / FPS, [obj(1, 100, 70)]) == []
    assert counter.update(6, 6 / FPS, [obj(1, 100, 70)]) == []


def test_zero_length_line_raises() -> None:  # [T11]
    with pytest.raises(ValueError):
        LineCounter(Line(Point(5, 5), Point(5, 5)))


# [T12] is test_bottom_center_of_box above.


def test_buffer_between_opposite_observations_resets_pending() -> None:  # [T13]
    events = run(LineCounter(H_LINE, CounterConfig(confirm_frames=2)), ys(1, 130, 70, 100, 70))
    assert events == []


def test_missing_observation_resets_pending() -> None:  # [T14]
    counter = LineCounter(H_LINE)
    assert run(counter, ys(1, 130, 70, None, 70)) == []
    events = counter.update(4, 4 / FPS, [obj(1, 100, 70)])
    assert [e.direction for e in events] == ["A->B"]


def test_confirmed_side_survives_a_gap() -> None:  # [T15]
    frames = ys(1, 130) + [[] for _ in range(10)] + ys(1, 70, 70)
    events = run(LineCounter(H_LINE), frames)
    assert [e.direction for e in events] == ["A->B"]


def test_counts_regardless_of_confidence() -> None:  # [T16]
    frames = [[obj(1, 100, y, confidence=0.05)] for y in (130, 70, 70)]
    events = run(LineCounter(H_LINE), frames)
    assert len(events) == 1


def test_first_seen_in_buffer_keeps_side_unknown() -> None:  # [T17]
    counter = LineCounter(H_LINE)
    assert run(counter, ys(1, 105, 95)) == []
    assert 1 in counter.tracked_ids
    assert counter.confirmed_side(1) is None  # never "buffer"
    assert counter.update(2, 2 / FPS, [obj(1, 100, 70)]) == []
    assert counter.confirmed_side(1) == "-"  # initial side, no event


def test_frame_skipping_still_counts_once() -> None:  # [T18]
    counter = LineCounter(H_LINE)
    events: list[CrossingEvent] = []
    for frame_index, y in zip([0, 2, 4, 6], [130, 70, 70, 70]):
        events += counter.update(frame_index, frame_index / FPS, [obj(1, 100, y)])
    assert len(events) == 1
    assert events[0].frame_index == 4  # the real video frame, for the CSV
    assert events[0].time_s == pytest.approx(4 / FPS)


def test_duplicate_track_id_in_one_call_raises() -> None:  # [T19]
    counter = LineCounter(H_LINE)
    counter.update(0, 0.0, [obj(1, 100, 130)])
    with pytest.raises(ValueError, match="twice"):
        counter.update(1, 1 / FPS, [obj(1, 100, 70), obj(1, 100, 70)])
    # The failed call changed nothing: a normal crossing still needs 2 calls.
    assert counter.update(1, 1 / FPS, [obj(1, 100, 70)]) == []
    assert len(counter.update(2, 2 / FPS, [obj(1, 100, 70)])) == 1


# --------------------------------------------------------------------------
# LineCounter: input checks
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kwargs",
    [{"buffer_px": 0}, {"buffer_px": -1}, {"confirm_frames": 0}, {"forget_after_frames": -1}],
)
def test_invalid_config_raises(kwargs: dict[str, float]) -> None:
    with pytest.raises(ValueError):
        CounterConfig(**kwargs)  # type: ignore[arg-type]


@pytest.mark.parametrize("next_index", [5, 4])
def test_non_increasing_frame_index_raises(next_index: int) -> None:
    counter = LineCounter(H_LINE)
    counter.update(5, 0.0, [])
    with pytest.raises(ValueError, match="frame_index"):
        counter.update(next_index, 0.0, [])


def test_confirm_frames_one_counts_immediately() -> None:
    counter = LineCounter(H_LINE, CounterConfig(confirm_frames=1))
    events = run(counter, ys(1, 130, 70))
    assert [e.frame_index for e in events] == [1]


# --------------------------------------------------------------------------
# forget_after_frames vs the tracker's track_buffer
# --------------------------------------------------------------------------


def test_check_forget_after_warns_when_not_greater_than_track_buffer() -> None:
    with pytest.warns(UserWarning, match="track_buffer"):
        counting_module.check_forget_after(CounterConfig(forget_after_frames=30), track_buffer=30)


def test_check_forget_after_silent_when_greater() -> None:
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("error")  # any warning would fail the test
        counting_module.check_forget_after(CounterConfig(forget_after_frames=60), track_buffer=30)
