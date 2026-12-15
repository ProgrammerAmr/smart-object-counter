"""Pure post-processing of crossing events: final class, counts, duplicate clues.

Standard library + counter.types only, so every function is tested with
hand-made events (no video, no model). The pipeline calls these AFTER the
whole video is processed, because the final class of a track is only known
when the track has ended.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from counter.types import CrossingEvent, Direction

Box = tuple[float, float, float, float]
DIRECTIONS: tuple[Direction, ...] = ("A->B", "B->A")


# --------------------------------------------------------------------------
# Class per track: majority vote (ADR-0010)
# --------------------------------------------------------------------------


def majority_class(votes: Counter[str]) -> str:
    """Most frequent class name. On a tie, the class seen FIRST wins.

    Counter keeps insertion order and most_common() is stable for equal
    counts, so "first seen" is the tie-break, and the result never depends
    on luck. Raises ValueError for an empty Counter.
    """
    if not votes:
        raise ValueError("no class votes")
    return votes.most_common(1)[0][0]


def apply_majority_class(
    events: Iterable[CrossingEvent], votes_by_track: Mapping[int, Counter[str]]
) -> list[CrossingEvent]:
    """Return the events with class_name replaced by their track's majority class.

    votes_by_track: track_id -> class name counts over the track's whole life
    (every processed frame it appeared in, before AND after the crossing).
    An event whose track has no votes keeps its own class_name.
    Events are frozen dataclasses, so we build new ones with replace().
    """
    result = []
    for event in events:
        votes = votes_by_track.get(event.track_id)
        if votes:
            event = replace(event, class_name=majority_class(votes))
        result.append(event)
    return result


# --------------------------------------------------------------------------
# Counts, always computed from the events (never kept as running totals)
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Counts:
    """Counts derived from a list of events.

    by_direction: {"A->B": n, "B->A": n}, both keys always present.
    by_class: class name -> {"A->B": n, "B->A": n}, only classes that crossed.
    total: number of events.
    """

    by_direction: dict[str, int]
    by_class: dict[str, dict[str, int]]
    total: int

    def overlay(self) -> dict[str, int]:
        """The rows drawn on the video: directions and total only (no classes,
        because the final class of a track is not known while the video runs)."""
        return {**self.by_direction, "total": self.total}


def count_events(events: Iterable[CrossingEvent]) -> Counts:
    """Count events per direction, per class and direction, and in total."""
    by_direction = {d: 0 for d in DIRECTIONS}
    by_class: dict[str, dict[str, int]] = {}
    total = 0
    for event in events:
        by_direction[event.direction] += 1
        by_class.setdefault(event.class_name, {d: 0 for d in DIRECTIONS})[
            event.direction
        ] += 1
        total += 1
    # Sorted class names: the same events always give the same dict order.
    return Counts(by_direction, dict(sorted(by_class.items())), total)


# --------------------------------------------------------------------------
# Possible duplicates: clues, not proof
# --------------------------------------------------------------------------


def iou(box1: Box, box2: Box) -> float:
    """Intersection over union of two (x1, y1, x2, y2) boxes, in [0, 1]."""
    ix1, iy1 = max(box1[0], box2[0]), max(box1[1], box2[1])
    ix2, iy2 = min(box1[2], box2[2]), min(box1[3], box2[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
    area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])
    union = area1 + area2 - inter
    return inter / union if union > 0 else 0.0


@dataclass(frozen=True)
class DuplicatePair:
    """Two events that MAY be the same vehicle counted twice."""

    first: CrossingEvent
    second: CrossingEvent
    dt_s: float  # second.time_s - first.time_s (>= 0)
    iou: float  # overlap of their boxes at their crossing frames


def possible_duplicates(
    event_boxes: Sequence[tuple[CrossingEvent, Box]],
    max_dt_s: float = 0.5,
    min_iou: float = 0.5,
) -> list[DuplicatePair]:
    """Pairs of events that look like one vehicle counted under two track IDs.

    A pair is listed when the two events have DIFFERENT track IDs, crossed
    within max_dt_s seconds of each other (inclusive), and their boxes at the
    crossing frames overlap with IoU > min_iou. Typical cause (M3): a short
    second box ("truck") on a car that already has a track.

    The direction is not compared: a duplicate box sits on the same vehicle,
    so it crosses the same way anyway.

    These are CLUES for a human to check in the video. Two different cars can
    also match (e.g. a car right behind a truck). Real accuracy is measured
    against hand-counted ground truth in M5.
    """
    ordered = sorted(event_boxes, key=lambda eb: eb[0].time_s)
    pairs = []
    for i, (first, box1) in enumerate(ordered):
        for second, box2 in ordered[i + 1 :]:
            dt = second.time_s - first.time_s
            if dt > max_dt_s:
                break  # sorted by time: every later event is even further away
            if second.track_id == first.track_id:
                continue
            overlap = iou(box1, box2)
            if overlap > min_iou:
                pairs.append(DuplicatePair(first, second, dt, overlap))
    return pairs
