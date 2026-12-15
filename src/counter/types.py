"""Plain data types shared by all modules of the counter.

ADR-0004 is the reference definition. These types use only the standard
library, so any module (and any test) can build them by hand, without a
model, a video or a tracker library.
"""

from dataclasses import dataclass
from typing import Literal

# Direction of a crossing. A->B means from side "+" to side "-" (docs/05 §2).
Direction = Literal["A->B", "B->A"]
DIRECTIONS: tuple[Direction, ...] = ("A->B", "B->A")

# A box in pixels: (x1, y1, x2, y2) = top-left and bottom-right corners.
Box = tuple[float, float, float, float]

# A confirmed side of the line. The buffer zone is never stored as a side.
Side = Literal["+", "-"]


@dataclass(frozen=True)
class Point:
    """A point in image pixels. y grows downward (image convention)."""

    x: float
    y: float


@dataclass(frozen=True)
class Line:
    """The counting segment, from point a (A) to point b (B)."""

    a: Point
    b: Point


@dataclass(frozen=True)
class TrackedObject:
    """One tracked object in one frame, as produced by the detector adapter.

    box is (x1, y1, x2, y2) in pixels: top-left and bottom-right corners.
    """

    track_id: int
    class_id: int
    class_name: str
    box: tuple[float, float, float, float]
    confidence: float


@dataclass(frozen=True)
class CrossingEvent:
    """One genuine crossing of the line by one track.

    frame_index and time_s are for reporting (CSV, UI) only; the counting
    logic never uses them to decide anything.
    """

    frame_index: int
    time_s: float
    track_id: int
    class_name: str
    direction: Direction
