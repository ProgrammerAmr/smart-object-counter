"""Tests for counter.events: majority class, counts from events, duplicate clues."""

from collections import Counter

import pytest

from counter.events import (
    apply_majority_class,
    count_events,
    iou,
    majority_class,
    possible_duplicates,
)
from counter.types import CrossingEvent


def ev(track_id: int, time_s: float = 0.0, cls: str = "car", direction: str = "A->B") -> CrossingEvent:
    return CrossingEvent(
        frame_index=round(time_s * 10),
        time_s=time_s,
        track_id=track_id,
        class_name=cls,
        direction=direction,  # type: ignore[arg-type]
    )


# ---- majority class ------------------------------------------------------


def test_majority_picks_most_frequent() -> None:
    assert majority_class(Counter(["truck", "car", "car", "car", "truck"])) == "car"


def test_majority_tie_goes_to_first_seen() -> None:
    assert majority_class(Counter(["truck", "car", "car", "truck"])) == "truck"
    assert majority_class(Counter(["car", "truck", "truck", "car"])) == "car"


def test_majority_empty_raises() -> None:
    with pytest.raises(ValueError):
        majority_class(Counter())


def test_apply_majority_fixes_flicker_at_crossing_frame() -> None:
    # The track was "truck" exactly at the crossing frame, but "car" most of its life.
    events = [ev(1, cls="truck"), ev(2, cls="bus")]
    votes = {1: Counter({"car": 40, "truck": 3}), 2: Counter({"bus": 10})}
    fixed = apply_majority_class(events, votes)
    assert [e.class_name for e in fixed] == ["car", "bus"]
    assert fixed[0].track_id == 1 and fixed[0].time_s == events[0].time_s
    assert events[0].class_name == "truck"  # input not changed


def test_apply_majority_keeps_class_without_votes() -> None:
    assert apply_majority_class([ev(7, cls="truck")], {})[0].class_name == "truck"


# ---- counts --------------------------------------------------------------


def test_counts_empty() -> None:
    counts = count_events([])
    assert counts.by_direction == {"A->B": 0, "B->A": 0}
    assert counts.by_class == {}
    assert counts.total == 0


def test_counts_per_direction_class_and_total() -> None:
    events = [
        ev(1, cls="car", direction="A->B"),
        ev(2, cls="car", direction="A->B"),
        ev(3, cls="car", direction="B->A"),
        ev(4, cls="truck", direction="B->A"),
    ]
    counts = count_events(events)
    assert counts.by_direction == {"A->B": 2, "B->A": 2}
    assert counts.by_class == {"car": {"A->B": 2, "B->A": 1}, "truck": {"A->B": 0, "B->A": 1}}
    assert counts.total == 4
    # The three views always agree.
    assert sum(counts.by_direction.values()) == counts.total
    assert sum(sum(d.values()) for d in counts.by_class.values()) == counts.total


def test_overlay_has_directions_and_total_only() -> None:
    counts = count_events([ev(1, cls="truck", direction="B->A")])
    assert counts.overlay() == {"A->B": 0, "B->A": 1, "total": 1}


# ---- IoU -----------------------------------------------------------------


def test_iou_values() -> None:
    assert iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    assert iou((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0
    assert iou((0, 0, 10, 10), (10, 0, 20, 10)) == 0.0  # touching edges
    assert iou((0, 0, 10, 10), (5, 0, 15, 10)) == pytest.approx(50 / 150)


# ---- possible duplicates ---------------------------------------------------

BOX = (100.0, 100.0, 200.0, 200.0)
NEAR = (105.0, 100.0, 205.0, 200.0)  # IoU 0.905 with BOX


def test_duplicate_found_close_in_time_and_space() -> None:
    pairs = possible_duplicates([(ev(1, 1.0), BOX), (ev(2, 1.3, cls="truck"), NEAR)])
    assert len(pairs) == 1
    assert (pairs[0].first.track_id, pairs[0].second.track_id) == (1, 2)
    assert pairs[0].dt_s == pytest.approx(0.3)
    assert pairs[0].iou > 0.9


def test_duplicate_time_boundary_is_inclusive() -> None:
    assert len(possible_duplicates([(ev(1, 1.0), BOX), (ev(2, 1.5), NEAR)])) == 1
    assert possible_duplicates([(ev(1, 1.0), BOX), (ev(2, 1.6), NEAR)]) == []


def test_no_duplicate_when_boxes_do_not_overlap_enough() -> None:
    far = (150.0, 100.0, 250.0, 200.0)  # IoU 1/3
    assert possible_duplicates([(ev(1, 1.0), BOX), (ev(2, 1.1), far)]) == []


def test_same_track_is_never_a_duplicate() -> None:
    assert possible_duplicates([(ev(1, 1.0), BOX), (ev(1, 1.2, direction="B->A"), BOX)]) == []


def test_input_order_does_not_matter() -> None:
    pairs = possible_duplicates([(ev(2, 1.3), NEAR), (ev(1, 1.0), BOX)])
    assert [(p.first.track_id, p.second.track_id) for p in pairs] == [(1, 2)]
