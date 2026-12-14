"""Line-crossing counter: pure Python, no third-party imports.

Specification: docs/05-counting-algorithm.md. Decisions: ADR-0003, ADR-0004.

The module has two layers:
1. Small geometry helpers (pure functions, easy to test alone).
2. LineCounter, which keeps per-track state and emits CrossingEvents.
"""

import math
from typing import Literal

from counter.types import Line, Point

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
