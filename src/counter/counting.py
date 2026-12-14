"""Line-crossing counter: pure Python, no third-party imports.

Specification: docs/05-counting-algorithm.md. Decisions: ADR-0003, ADR-0004.

The module has two layers:
1. Small geometry helpers (pure functions, easy to test alone).
2. LineCounter, which keeps per-track state and emits CrossingEvents.
"""

import math
import warnings
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from counter.types import CrossingEvent, Direction, Line, Point, Side, TrackedObject

# Where an anchor point is relative to the line: one side, the other, or
# inside the buffer band around the line (side unknown).
Zone = Literal["+", "-", "buffer"]


# --------------------------------------------------------------------------
# Geometry helpers
# --------------------------------------------------------------------------


def bottom_center(box: tuple[float, float, float, float]) -> Point:
    """Anchor point of a box: middle of its bottom edge (where wheels touch the road)."""
    x1, _y1, x2, y2 = box
    return Point((x1 + x2) / 2, y2)


def signed_distance(point: Point, line: Line) -> float:
    """Distance in pixels from point to the infinite line through A and B.

    The sign tells the side: > 0 is side "+", < 0 is side "-", 0 is on the line.
    It is the 2D cross product of (B - A) and (point - A), divided by |B - A|
    so the result is in pixels whatever the line's length or angle.
    """
    dx = line.b.x - line.a.x
    dy = line.b.y - line.a.y
    length = math.hypot(dx, dy)
    if length == 0:
        raise ValueError("line has zero length (A == B)")
    cross = dx * (point.y - line.a.y) - dy * (point.x - line.a.x)
    return cross / length


def zone_of(dist: float, buffer_px: float) -> Zone:
    """Classify a signed distance: "+" or "-" outside the buffer band, else "buffer"."""
    if dist >= buffer_px:
        return "+"
    if dist <= -buffer_px:
        return "-"
    return "buffer"


def path_crosses_segment(p0: Point, p1: Point, line: Line) -> bool:
    """True if the straight path p0 -> p1 crosses the drawn segment A-B.

    Steps:
    1. d0, d1 = signed distances of p0 and p1. Same sign: no crossing at all.
    2. s = d0 / (d0 - d1) is how far along p0 -> p1 the path meets the
       infinite line (0 = at p0, 1 = at p1). q is that meeting point.
    3. t = projection of q onto A-B (0 = at A, 1 = at B). Inside the drawn
       segment only if 0 <= t <= 1. The endpoints A and B count.
    """
    d0 = signed_distance(p0, line)
    d1 = signed_distance(p1, line)
    if d0 * d1 > 0 or d0 == d1:
        return False  # both on the same side, or the path runs along the line

    s = d0 / (d0 - d1)
    qx = p0.x + s * (p1.x - p0.x)
    qy = p0.y + s * (p1.y - p0.y)

    dx = line.b.x - line.a.x
    dy = line.b.y - line.a.y
    t = ((qx - line.a.x) * dx + (qy - line.a.y) * dy) / (dx * dx + dy * dy)
    return 0.0 <= t <= 1.0


# --------------------------------------------------------------------------
# Line counter
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class CounterConfig:
    """Tuning parameters (ADR-0003). Frame counts are in processed frames
    (update() calls), so their length in seconds depends on fps and frame skipping.
    """

    buffer_px: float = 10.0  # half-width of the buffer band around the line
    confirm_frames: int = 2  # consecutive calls on the new side to confirm it
    forget_after_frames: int = (
        60  # calls without seeing a track before its state is dropped
    )

    def __post_init__(self) -> None:
        # buffer_px > 0 keeps the rule "anchor exactly on the line is in the buffer".
        if self.buffer_px <= 0:
            raise ValueError(f"buffer_px must be > 0, got {self.buffer_px}")
        if self.confirm_frames < 1:
            raise ValueError(f"confirm_frames must be >= 1, got {self.confirm_frames}")
        if self.forget_after_frames < 0:
            raise ValueError(
                f"forget_after_frames must be >= 0, got {self.forget_after_frames}"
            )


def check_forget_after(config: CounterConfig, track_buffer: int) -> None:
    """Warn if the counter would forget a track before the tracker does.

    The tracker keeps a lost track alive for track_buffer calls (ByteTrack
    default: 30). If forget_after_frames <= track_buffer, a car that comes back
    after an occlusion with its OLD id has no side history left here, so its
    crossing can be missed. Both numbers count processed frames, so the
    comparison stays valid with frame skipping.

    A warning, not an error: tests use small values on purpose. The pipeline
    (M4) calls this once per run with Detector.track_buffer.
    """
    if config.forget_after_frames <= track_buffer:
        warnings.warn(
            f"forget_after_frames ({config.forget_after_frames}) should be greater than "
            f"the tracker's track_buffer ({track_buffer}); otherwise tracks that come "
            "back after an occlusion lose their side history and crossings can be missed",
            UserWarning,
            stacklevel=2,
        )


@dataclass
class _TrackState:
    """What the counter remembers about one track ID (docs/05 §3)."""

    last_seen_step: int
    confirmed_side: Side | None = None
    confirmed_point: Point | None = None
    pending_side: Side | None = None
    pending_count: int = 0
    pending_last_step: int | None = None

    def reset_pending(self) -> None:
        self.pending_side = None
        self.pending_count = 0
        self.pending_last_step = None


class LineCounter:
    """Emits one CrossingEvent per genuine crossing of a line segment.

    Usage, once per processed frame:
        events = counter.update(frame_index, time_s, tracked_objects)
    """

    def __init__(self, line: Line, config: CounterConfig | None = None) -> None:
        if line.a == line.b:
            raise ValueError("line has zero length (A == B)")
        self._line = line
        self._config = config if config is not None else CounterConfig()
        self._states: dict[int, _TrackState] = {}
        self._step = 0  # number of update() calls so far
        self._last_frame_index: int | None = None

    # ---- public API ------------------------------------------------------

    def update(
        self, frame_index: int, time_s: float, objects: Iterable[TrackedObject]
    ) -> list[CrossingEvent]:
        """Process one frame's tracked objects and return the new crossing events.

        Raises ValueError (and changes nothing) if frame_index does not increase
        or the same track_id appears twice.
        """
        objects = list(objects)
        self._check_input(frame_index, objects)
        self._last_frame_index = frame_index
        self._step += 1

        events: list[CrossingEvent] = []
        for obj in objects:
            event = self._update_track(obj, frame_index, time_s)
            if event is not None:
                events.append(event)

        self._forget_old_tracks()
        return events

    def confirmed_side(self, track_id: int) -> Side | None:
        """Confirmed side of a track, or None if unknown or not tracked (for tests/debugging)."""
        state = self._states.get(track_id)
        return state.confirmed_side if state is not None else None

    @property
    def tracked_ids(self) -> frozenset[int]:
        """IDs the counter currently keeps state for."""
        return frozenset(self._states)

    # ---- internals -------------------------------------------------------

    def _check_input(self, frame_index: int, objects: list[TrackedObject]) -> None:
        if self._last_frame_index is not None and frame_index <= self._last_frame_index:
            raise ValueError(
                f"frame_index must increase: got {frame_index} after {self._last_frame_index}"
            )
        seen: set[int] = set()
        for obj in objects:
            if obj.track_id in seen:
                raise ValueError(f"track_id {obj.track_id} appears twice in one frame")
            seen.add(obj.track_id)

    def _update_track(
        self, obj: TrackedObject, frame_index: int, time_s: float
    ) -> CrossingEvent | None:
        """The four branches of docs/05 §4, for one object."""
        state = self._states.get(obj.track_id)
        if state is None:
            state = _TrackState(last_seen_step=self._step)
            self._states[obj.track_id] = state
        state.last_seen_step = self._step

        point = bottom_center(obj.box)
        zone = zone_of(signed_distance(point, self._line), self._config.buffer_px)

        # (1) Inside the buffer: no side information. Cancel any pending change.
        if zone == "buffer":
            state.reset_pending()
            return None

        # (2) First time we know its side: remember it, no event.
        if state.confirmed_side is None or state.confirmed_point is None:
            state.confirmed_side = zone
            state.confirmed_point = point
            return None

        # (3) Still on its confirmed side.
        if zone == state.confirmed_side:
            state.reset_pending()
            state.confirmed_point = point
            return None

        # (4) On the opposite side: count consecutive calls (debounce).
        if state.pending_side == zone and state.pending_last_step == self._step - 1:
            state.pending_count += 1
        else:
            state.pending_side = zone
            state.pending_count = 1
        state.pending_last_step = self._step

        if state.pending_count < self._config.confirm_frames:
            return None

        # Side change confirmed. It is an event only if the path hit the drawn segment.
        event = None
        if path_crosses_segment(state.confirmed_point, point, self._line):
            direction: Direction = "A->B" if zone == "-" else "B->A"
            event = CrossingEvent(
                frame_index=frame_index,
                time_s=time_s,
                track_id=obj.track_id,
                class_name=obj.class_name,
                direction=direction,
            )
        # The side changes even when the path missed the segment.
        state.confirmed_side = zone
        state.confirmed_point = point
        state.reset_pending()
        return event

    def _forget_old_tracks(self) -> None:
        """Drop tracks not seen for more than forget_after_frames calls."""
        oldest_kept = self._step - self._config.forget_after_frames
        self._states = {
            tid: s for tid, s in self._states.items() if s.last_seen_step >= oldest_kept
        }
