"""Tests for the shared data types (counter.types)."""

import dataclasses

import pytest

from counter.types import CrossingEvent, Line, Point, TrackedObject


def test_point_and_line_hold_their_values() -> None:
    line = Line(Point(0, 100), Point(200, 100))
    assert line.a == Point(0, 100)
    assert line.b.x == 200


def test_tracked_object_fields() -> None:
    obj = TrackedObject(
        track_id=7, class_id=2, class_name="car", box=(10, 20, 30, 40), confidence=0.9
    )
    assert obj.track_id == 7
    assert obj.box == (10, 20, 30, 40)


def test_types_are_frozen() -> None:
    # Frozen = immutable: no module can change shared data by accident.
    point = Point(1, 2)
    with pytest.raises(dataclasses.FrozenInstanceError):
        point.x = 5  # type: ignore[misc]


def test_equal_values_mean_equal_objects() -> None:
    a = CrossingEvent(
        frame_index=3, time_s=0.1, track_id=1, class_name="car", direction="A->B"
    )
    b = CrossingEvent(
        frame_index=3, time_s=0.1, track_id=1, class_name="car", direction="A->B"
    )
    assert a == b
    assert hash(a) == hash(b)
