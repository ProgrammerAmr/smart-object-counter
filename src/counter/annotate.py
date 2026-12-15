"""Draw the overlay on a video frame: boxes, track IDs, anchor points, line, counts.

Rules (docs/02-architecture.md):
- Drawing only. No ultralytics, no streamlit. Input is plain counter.types.
- The input frame is never changed: draw() works on a copy.
- The UI confidence slider (display_conf) is applied HERE and nowhere else
  (Confidence boundary). It only hides boxes; tracking and counting never see it.

All cv2 calls used here were checked to exist in opencv-python 5.1.0.95:
rectangle, putText, getTextSize, circle, line, arrowedLine.
"""

import math
from collections.abc import Mapping, Sequence

import cv2
import numpy as np

from counter.counting import bottom_center
from counter.types import Line, Point, TrackedObject

# 20 easy-to-tell-apart colors, in BGR order (OpenCV's channel order).
# A fixed list, indexed by track_id, gives the same color for the same ID in
# every frame and every run. (random or hash() of a str would not.)
_PALETTE: tuple[tuple[int, int, int], ...] = (
    (180, 119, 31),
    (14, 127, 255),
    (44, 160, 44),
    (40, 39, 214),
    (189, 103, 148),
    (75, 86, 140),
    (194, 119, 227),
    (34, 189, 188),
    (207, 190, 23),
    (232, 199, 174),
    (120, 187, 255),
    (138, 223, 152),
    (150, 152, 255),
    (213, 176, 197),
    (148, 156, 196),
    (210, 182, 247),
    (141, 219, 219),
    (229, 218, 158),
    (0, 215, 255),
    (255, 0, 255),
)

_FONT = cv2.FONT_HERSHEY_SIMPLEX
_LINE_COLOR = (0, 255, 255)  # yellow
_TEXT_COLOR = (255, 255, 255)  # white
_PANEL_COLOR = (0, 0, 0)  # black background behind text


# --------------------------------------------------------------------------
# Pure helpers (no drawing)
# --------------------------------------------------------------------------


def visible_objects(
    objects: Sequence[TrackedObject], display_conf: float
) -> list[TrackedObject]:
    """Objects to DRAW: those with confidence >= display_conf (order kept).

    This is the only place display_conf is used. Counting gets every object.
    """
    if not 0.0 <= display_conf <= 1.0:
        raise ValueError(f"display_conf must be in [0, 1], got {display_conf}")
    return [obj for obj in objects if obj.confidence >= display_conf]


def color_for_id(track_id: int) -> tuple[int, int, int]:
    """Stable BGR color for a track ID. Same ID -> same color, always."""
    return _PALETTE[track_id % len(_PALETTE)]


def direction_arrow(line: Line, length_px: float = 40.0) -> tuple[Point, Point]:
    """Start and end of the arrow that shows the meaning of "A->B".

    docs/05: a crossing A->B goes from side "+" to side "-". So the arrow sits
    at the middle of the segment, perpendicular to it, and points from side +
    to side -. (An arrow ALONG the segment would suggest the wrong thing.)

    Side + is where counting.signed_distance() > 0. For a line with direction
    (dx, dy), the normal (-dy, dx) points to side +.
    """
    dx = line.b.x - line.a.x
    dy = line.b.y - line.a.y
    length = math.hypot(dx, dy)
    if length == 0:
        raise ValueError("line has zero length (A == B)")
    nx, ny = -dy / length, dx / length  # unit normal towards side +
    mx, my = (line.a.x + line.b.x) / 2, (line.a.y + line.b.y) / 2
    half = length_px / 2
    start = Point(mx + nx * half, my + ny * half)  # on side +
    end = Point(mx - nx * half, my - ny * half)  # on side -
    return start, end


def _px(point: Point) -> tuple[int, int]:
    """cv2 wants integer pixel coordinates."""
    return round(point.x), round(point.y)


# --------------------------------------------------------------------------
# In-place drawing helpers (private: only called on the copy made by draw())
# --------------------------------------------------------------------------


def _draw_text_box(
    img: np.ndarray, text: str, x: int, y: int, bg: tuple[int, int, int]
) -> None:
    """Text with a filled background. (x, y) is the top-left of the background."""
    scale, thickness, pad = 0.5, 1, 3
    (w, h), baseline = cv2.getTextSize(text, _FONT, scale, thickness)
    cv2.rectangle(
        img, (x, y), (x + w + 2 * pad, y + h + baseline + 2 * pad), bg, cv2.FILLED
    )
    cv2.putText(
        img,
        text,
        (x + pad, y + pad + h),
        _FONT,
        scale,
        _TEXT_COLOR,
        thickness,
        cv2.LINE_AA,
    )


def _draw_object(img: np.ndarray, obj: TrackedObject) -> None:
    """Box, "class #id" label and anchor point (bottom-center) of one object."""
    color = color_for_id(obj.track_id)
    x1, y1, x2, y2 = (round(v) for v in obj.box)
    cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)

    label = f"{obj.class_name} #{obj.track_id}"
    (_w, h), baseline = cv2.getTextSize(label, _FONT, 0.5, 1)
    label_h = h + baseline + 6
    # Above the box if there is room, otherwise just inside its top edge.
    label_y = y1 - label_h if y1 - label_h >= 0 else y1
    _draw_text_box(img, label, max(x1, 0), label_y, color)

    # The same point counting uses (counting.bottom_center), so what you see
    # crossing the line is exactly what the counter checks.
    cv2.circle(img, _px(bottom_center(obj.box)), 4, color, cv2.FILLED, cv2.LINE_AA)


def _draw_line(img: np.ndarray, line: Line) -> None:
    """Counting segment A-B, its end labels, and the A->B direction arrow."""
    a, b = _px(line.a), _px(line.b)
    cv2.line(img, a, b, _LINE_COLOR, 2, cv2.LINE_AA)
    cv2.putText(img, "A", (a[0] + 6, a[1] - 6), _FONT, 0.7, _LINE_COLOR, 2, cv2.LINE_AA)
    cv2.putText(img, "B", (b[0] + 6, b[1] - 6), _FONT, 0.7, _LINE_COLOR, 2, cv2.LINE_AA)

    start, end = direction_arrow(line)
    cv2.arrowedLine(img, _px(start), _px(end), _LINE_COLOR, 2, cv2.LINE_AA, 0, 0.3)
    ex, ey = _px(end)
    cv2.putText(img, "A->B", (ex + 6, ey + 6), _FONT, 0.5, _LINE_COLOR, 1, cv2.LINE_AA)


def _draw_counts(img: np.ndarray, counts: Mapping[str, int]) -> None:
    """One "name: value" row per entry, stacked in the top-left corner."""
    y = 10
    for name, value in counts.items():
        _draw_text_box(img, f"{name}: {value}", 10, y, _PANEL_COLOR)
        y += 24


# --------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------


def draw_timestamp(frame: np.ndarray, frame_index: int, fps: float) -> np.ndarray:
    """Return a COPY of the frame with "frame N  t=S.SSs" in the bottom-left corner.

    Used by videos a person watches to take notes (M3 tracking check, M5
    line-only video for hand counting): a note can then point to an exact
    frame. White text on a thicker black outline, readable on any background.
    """
    if fps <= 0:
        raise ValueError(f"fps must be > 0, got {fps}")
    out = frame.copy()
    text = f"frame {frame_index}  t={frame_index / fps:.2f}s"
    origin = (10, out.shape[0] - 12)
    cv2.putText(out, text, origin, _FONT, 0.6, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(out, text, origin, _FONT, 0.6, _TEXT_COLOR, 1, cv2.LINE_AA)
    return out


def draw(
    frame: np.ndarray,
    objects: Sequence[TrackedObject],
    display_conf: float = 0.0,
    line: Line | None = None,
    counts: Mapping[str, int] | None = None,
) -> np.ndarray:
    """Return an annotated COPY of a BGR frame. The input frame is not changed.

    - objects: every tracked object of this frame; only those with
      confidence >= display_conf are drawn.
    - line: optional counting segment (drawn with the A->B arrow).
    - counts: optional overlay, e.g. {"A->B": 3, "B->A": 1, "total": 4}.
    """
    out = frame.copy()
    if line is not None:
        _draw_line(out, line)
    for obj in visible_objects(objects, display_conf):
        _draw_object(out, obj)
    if counts:
        _draw_counts(out, counts)
    return out
