"""Simple statistics about tracks, to look for tracker problems (M3).

Pure Python (standard library + counter.types). Input is what the detector
gives per frame, so tests build it by hand, without a model or a video.

These numbers are CLUES, not proof:
- many short tracks can mean ID switches (one car split into several IDs),
  but also cars entering/leaving the frame, or false detections;
- a track with gaps disappeared and came back with the same ID, which is the
  tracker recovering after an occlusion (good), or attaching an old ID to a
  different car (bad). Only watching the video tells which.
"""

import math
import statistics
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from counter.events import majority_class
from counter.types import TrackedObject

Box = tuple[float, float, float, float]

# Track length buckets for the histogram, in processed frames: (low, high), high inclusive.
LENGTH_BUCKETS: tuple[tuple[int, int | None], ...] = (
    (1, 4),
    (5, 9),
    (10, 29),
    (30, 119),
    (120, None),
)


@dataclass(frozen=True)
class TrackSummary:
    """Everything we keep about one track ID over the processed frames."""

    track_id: int
    class_name: str  # most frequent class name for this ID
    class_names: frozenset[str]  # all names seen; > 1 means the class flickered
    first_frame: int
    last_frame: int
    frames_seen: int  # processed frames where this ID was present
    first_box: Box
    last_box: Box

    @property
    def span(self) -> int:
        """Frames from first to last appearance, both included."""
        return self.last_frame - self.first_frame + 1

    @property
    def gaps(self) -> int:
        """Frames inside the span where the ID was missing (lost, then found again)."""
        return self.span - self.frames_seen


@dataclass(frozen=True)
class LengthStats:
    """Distribution of track lengths (frames_seen) over all tracks."""

    n_tracks: int
    min: int
    median: float
    p90: int
    max: int
    histogram: dict[str, int]  # bucket label ("1-4", ..., "120+") -> number of tracks
    n_short: int  # tracks with frames_seen < short_below
    short_below: int


def summarize_tracks(
    frames: Iterable[tuple[int, Sequence[TrackedObject]]],
) -> dict[int, TrackSummary]:
    """Build one TrackSummary per track ID.

    frames: (frame_index, objects in that frame) pairs, in increasing frame order.
    """
    first: dict[int, tuple[int, Box]] = {}
    last: dict[int, tuple[int, Box]] = {}
    seen: Counter[int] = Counter()
    names: dict[int, Counter[str]] = {}

    for frame_index, objects in frames:
        for obj in objects:
            tid = obj.track_id
            first.setdefault(tid, (frame_index, obj.box))
            last[tid] = (frame_index, obj.box)
            seen[tid] += 1
            names.setdefault(tid, Counter())[obj.class_name] += 1

    return {
        tid: TrackSummary(
            track_id=tid,
            # Same rule as the final class of counted events (ADR-0010).
            class_name=majority_class(names[tid]),
            class_names=frozenset(names[tid]),
            first_frame=first[tid][0],
            last_frame=last[tid][0],
            frames_seen=seen[tid],
            first_box=first[tid][1],
            last_box=last[tid][1],
        )
        for tid in first
    }


def _bucket_label(low: int, high: int | None) -> str:
    return f"{low}+" if high is None else f"{low}-{high}"


def length_stats(
    summaries: Iterable[TrackSummary], short_below: int = 10
) -> LengthStats:
    """Min / median / p90 / max, histogram and short-track count of track lengths.

    p90 uses the nearest-rank method: the smallest length such that at least
    90 % of tracks are that long or shorter.
    """
    lengths = sorted(s.frames_seen for s in summaries)
    if not lengths:
        raise ValueError("no tracks to summarize")

    histogram = {_bucket_label(lo, hi): 0 for lo, hi in LENGTH_BUCKETS}
    for n in lengths:
        for lo, hi in LENGTH_BUCKETS:
            if n >= lo and (hi is None or n <= hi):
                histogram[_bucket_label(lo, hi)] += 1
                break

    return LengthStats(
        n_tracks=len(lengths),
        min=lengths[0],
        median=statistics.median(lengths),
        p90=lengths[math.ceil(0.9 * len(lengths)) - 1],
        max=lengths[-1],
        histogram=histogram,
        n_short=sum(1 for n in lengths if n < short_below),
        short_below=short_below,
    )


def touches_border(box: Box, width: int, height: int, margin: float = 5.0) -> bool:
    """True if the box is within `margin` pixels of any image edge.

    A short track whose first or last box touches the border is probably a car
    entering or leaving the frame. One that starts and ends in the middle of
    the image is more suspicious (maybe an ID switch).
    """
    x1, y1, x2, y2 = box
    return x1 <= margin or y1 <= margin or x2 >= width - margin or y2 >= height - margin


# --------------------------------------------------------------------------
# How fast vehicles move (M5: is a clip's traffic faster than another's?)
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class TrackMotion:
    """Average speed of one track, from its first to its last sighting.

    px_per_s: speed of the bottom-center point (the point counting uses).
    heights_per_s: the same speed in box heights per second. ByteTrack matches
    boxes by overlap (IoU), so what matters is how far a vehicle moves
    compared with its own size. This also makes 720p and 1080p clips fair.
    """

    track_id: int
    px_per_s: float
    heights_per_s: float


def _bottom_center(box: Box) -> tuple[float, float]:
    # Same point as counting.bottom_center; repeated here (2 lines) so this
    # module keeps depending only on events/types.
    return (box[0] + box[2]) / 2, box[3]


def track_motion(
    summary: TrackSummary, fps: float, min_span_s: float = 1.0
) -> TrackMotion | None:
    """Straight-line speed from the first to the last box of a track.

    summary.first_frame/last_frame must be SOURCE frame indices (so that
    frames / fps is time). Net displacement (first to last) is used instead
    of summing every small step, so box jitter does not add fake speed.
    Returns None for tracks seen over less than min_span_s (too short to tell).
    """
    duration = (summary.last_frame - summary.first_frame) / fps
    if duration < min_span_s:
        return None
    (x0, y0), (x1, y1) = _bottom_center(summary.first_box), _bottom_center(summary.last_box)
    px_per_s = math.hypot(x1 - x0, y1 - y0) / duration
    heights = [summary.first_box[3] - summary.first_box[1], summary.last_box[3] - summary.last_box[1]]
    mean_height = sum(heights) / 2
    if mean_height <= 0:
        return None
    return TrackMotion(summary.track_id, px_per_s, px_per_s / mean_height)
