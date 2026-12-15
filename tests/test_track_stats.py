"""Tests for counter.track_stats. Hand-built frames, no model, no video."""

import pytest

from counter.track_stats import (
    TrackSummary,
    length_stats,
    summarize_tracks,
    touches_border,
)
from counter.types import TrackedObject


def obj(
    track_id: int, name: str = "car", box=(10.0, 10.0, 50.0, 50.0)
) -> TrackedObject:
    return TrackedObject(
        track_id=track_id, class_id=2, class_name=name, box=box, confidence=0.9
    )


def summary(track_id: int, frames_seen: int) -> TrackSummary:
    box = (0.0, 0.0, 1.0, 1.0)
    return TrackSummary(
        track_id=track_id,
        class_name="car",
        class_names=frozenset({"car"}),
        first_frame=0,
        last_frame=frames_seen - 1,
        frames_seen=frames_seen,
        first_box=box,
        last_box=box,
    )


# --------------------------------------------------------------------------
# summarize_tracks()
# --------------------------------------------------------------------------


def test_summarize_counts_frames_span_and_gaps() -> None:
    frames = [
        (0, [obj(1), obj(2)]),
        (1, [obj(1)]),
        (2, []),  # id 1 lost here...
        (3, [obj(1)]),  # ...and found again
        (4, [obj(1), obj(2)]),
    ]
    s = summarize_tracks(frames)
    assert set(s) == {1, 2}

    assert (s[1].first_frame, s[1].last_frame) == (0, 4)
    assert s[1].frames_seen == 4
    assert s[1].span == 5
    assert s[1].gaps == 1

    assert s[2].frames_seen == 2
    assert s[2].span == 5
    assert s[2].gaps == 3


def test_summarize_keeps_first_and_last_box() -> None:
    frames = [
        (10, [obj(5, box=(0.0, 0.0, 1.0, 1.0))]),
        (11, [obj(5, box=(2.0, 2.0, 3.0, 3.0))]),
        (12, [obj(5, box=(4.0, 4.0, 5.0, 5.0))]),
    ]
    s = summarize_tracks(frames)[5]
    assert s.first_box == (0.0, 0.0, 1.0, 1.0)
    assert s.last_box == (4.0, 4.0, 5.0, 5.0)


def test_summarize_class_is_most_frequent_and_flicker_is_visible() -> None:
    frames = [(0, [obj(1, "car")]), (1, [obj(1, "truck")]), (2, [obj(1, "truck")])]
    s = summarize_tracks(frames)[1]
    assert s.class_name == "truck"
    assert s.class_names == frozenset({"car", "truck"})


def test_summarize_class_tie_takes_first_seen() -> None:
    frames = [(0, [obj(1, "bus")]), (1, [obj(1, "car")])]
    assert summarize_tracks(frames)[1].class_name == "bus"


def test_summarize_empty_input() -> None:
    assert summarize_tracks([]) == {}
    assert summarize_tracks([(0, []), (1, [])]) == {}


# --------------------------------------------------------------------------
# length_stats()
# --------------------------------------------------------------------------


def test_length_stats_numbers() -> None:
    lengths = [1, 3, 5, 9, 10, 29, 30, 119, 120, 500]
    stats = length_stats([summary(i, n) for i, n in enumerate(lengths)])
    assert stats.n_tracks == 10
    assert stats.min == 1
    assert stats.max == 500
    assert stats.median == 19.5  # mean of 10 and 29
    assert stats.p90 == 120  # nearest rank: 9th of 10 sorted values
    assert stats.histogram == {"1-4": 2, "5-9": 2, "10-29": 2, "30-119": 2, "120+": 2}
    assert stats.n_short == 4  # 1, 3, 5, 9 (< 10)


def test_length_stats_short_threshold_is_configurable() -> None:
    stats = length_stats([summary(1, 4), summary(2, 5)], short_below=5)
    assert stats.n_short == 1
    assert stats.short_below == 5


def test_length_stats_rejects_empty() -> None:
    with pytest.raises(ValueError):
        length_stats([])


# --------------------------------------------------------------------------
# touches_border()
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "box, expected",
    [
        ((500.0, 300.0, 600.0, 400.0), False),  # middle of the image
        ((2.0, 300.0, 100.0, 400.0), True),  # left
        ((500.0, 0.0, 600.0, 100.0), True),  # top
        ((1200.0, 300.0, 1278.0, 400.0), True),  # right
        ((500.0, 650.0, 600.0, 719.0), True),  # bottom
        ((6.0, 6.0, 1273.0, 713.0), False),  # just outside the 5 px margin
    ],
)
def test_touches_border(box, expected: bool) -> None:
    assert touches_border(box, width=1280, height=720) is expected


# ---------------------------------------------------------------- motion (M5)


def _summary(first_frame: int, last_frame: int, first_box, last_box):
    from counter.track_stats import TrackSummary

    return TrackSummary(1, "car", frozenset({"car"}), first_frame, last_frame,
                        last_frame - first_frame + 1, first_box, last_box)  # fmt: skip


def test_track_motion_speed_in_px_and_box_heights() -> None:
    from counter.track_stats import track_motion

    # Bottom-center moves from (50, 100) to (50, 400): 300 px in 60 frames at 30 fps = 2 s.
    s = _summary(0, 60, (0, 50, 100, 100), (0, 300, 100, 400))
    m = track_motion(s, fps=30)
    assert m is not None
    assert m.px_per_s == 150.0
    assert m.heights_per_s == 150.0 / 75.0  # mean box height (50 + 100) / 2


def test_track_motion_ignores_short_tracks() -> None:
    from counter.track_stats import track_motion

    assert track_motion(_summary(0, 20, (0, 0, 10, 10), (0, 50, 10, 60)), fps=30) is None


def test_track_motion_standing_vehicle_is_zero() -> None:
    from counter.track_stats import track_motion

    m = track_motion(_summary(0, 90, (0, 0, 10, 10), (0, 0, 10, 10)), fps=30)
    assert m is not None and m.px_per_s == 0.0
