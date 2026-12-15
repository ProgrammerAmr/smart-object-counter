"""Small, pure helpers for the Streamlit app (app/streamlit_app.py).

Why a separate module: Streamlit code is hard to unit-test (it reruns the
whole script on every click). Everything here is plain Python that pytest
can test without a browser, a model or Streamlit:
- display pixels -> video pixels (the first frame is shown smaller than the video),
- two clicks -> line points A and B (with the "same click again" filter),
- default line, upload saving, class names, results table,
- run_counting(): the exact core calls the Run button makes,
- ProgressMeter: live FPS / elapsed time from the pipeline's progress callback.

Rules (CLAUDE.md, ADR-0011): no streamlit import here, no CV logic (no cv2,
no ultralytics). The counting work is done by the core (counter.*).
"""

import hashlib
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from counter.export import write_csv
from counter.pipeline import DetectorLike, Result, run
from counter.types import Line, Point

# COCO class ids -> names for the class multiselect (same ids as VEHICLE_CLASSES).
# A test checks that the keys equal VEHICLE_CLASSES (the core's default).
CLASS_NAMES: dict[int, str] = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}

# FR-1: MP4 only in the MVP. Streamlit's uploader with type=["mp4"] also lets
# ".mpeg4" through (same container), so we accept it too and save it as .mp4.
ALLOWED_SUFFIXES = (".mp4", ".mpeg4")


# --------------------------------------------------------------------------
# Line input
# --------------------------------------------------------------------------


def display_to_video(
    x: float,
    y: float,
    display_size: tuple[float, float],
    video_size: tuple[int, int],
) -> Point:
    """Map a click on the SHOWN image to ORIGINAL video pixels.

    The click component returns pixels of the image as displayed (e.g. 640 px
    wide for a 1280 px video) plus the displayed size. The image keeps its
    aspect ratio and has no empty bars, so a plain scale per axis is enough.
    The result is rounded to whole pixels and clamped to the frame, because a
    click on the very last displayed pixel can scale to just past the edge.
    """
    display_w, display_h = display_size
    video_w, video_h = video_size
    if display_w <= 0 or display_h <= 0:
        raise ValueError(f"display size must be > 0, got {display_size}")
    vx = round(x * video_w / display_w)
    vy = round(y * video_h / display_h)
    return Point(float(min(max(vx, 0), video_w)), float(min(max(vy, 0), video_h)))


def is_new_click(click: Mapping[str, Any] | None, last_click_time: int | None) -> bool:
    """True only for a click we have not handled yet.

    The component returns its LAST click again on every rerun of the script
    (any widget change reruns it). Each click carries 'unix_time' (ms), so a
    value with the time we already handled is the old click, not a new one.
    Without this check one click would become both A and B.
    """
    return click is not None and click.get("unix_time") != last_click_time


def add_click(points: tuple[Point, ...], point: Point) -> tuple[Point, ...]:
    """Two-click line drawing: 1st click = A, 2nd = B, 3rd starts a new line at A."""
    if len(points) == 1:
        return (points[0], point)
    return (point,)


def default_line(width: int, height: int) -> Line:
    """A horizontal line in the middle of the lower third (README: where
    vehicles are big and well separated), from 15 % to 85 % of the width."""
    y = round(height * 5 / 6)
    return Line(Point(round(width * 0.15), y), Point(round(width * 0.85), y))


# --------------------------------------------------------------------------
# Files
# --------------------------------------------------------------------------


def save_upload(name: str, data: bytes, dest_dir: str | Path) -> Path:
    """Save uploaded bytes as <sha256 prefix>.mp4 in dest_dir and return the path.

    - Only .mp4 names are accepted (ValueError otherwise). The file is still
      checked by actually reading it later (read_first_frame).
    - The name comes from the CONTENT, not the user's file name: the same
      video always gets the same path, so a rerun does not write it again,
      and odd characters in user file names never reach the file system.
    """
    if Path(name).suffix.lower() not in ALLOWED_SUFFIXES:
        raise ValueError(f"{name!r} is not an MP4 file (allowed: .mp4, .mpeg4)")
    if not data:
        raise ValueError(f"{name!r} is empty")
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / f"{hashlib.sha256(data).hexdigest()[:16]}.mp4"
    if not path.exists():
        path.write_bytes(data)
    return path


# --------------------------------------------------------------------------
# Running and showing results
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class RunOutput:
    result: Result
    csv_text: str
    csv_path: Path


def run_counting(
    video_path: str | Path,
    line: Line,
    class_ids: Sequence[int],
    frame_step: int,
    display_conf: float,
    max_seconds: float,
    out_dir: str | Path,
    progress: Callable[[float], None] | None = None,
    detector_factory: Callable[[], DetectorLike] | None = None,
) -> RunOutput:
    """What the Run button does: pipeline.run() + CSV, outputs in out_dir.

    - max_seconds <= 0 means the whole video.
    - The video and the CSV get the same time-stamped name, so runs never
      overwrite each other (and never land in /tmp, pipeline's default).
    - detector_factory: only for tests (a fake detector, no model).
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stem = f"counted_{Path(video_path).stem}_{datetime.now():%Y%m%d_%H%M%S_%f}"
    result = run(
        video_path,
        line,
        classes=class_ids,
        frame_step=frame_step,
        display_conf=display_conf,
        progress=progress,
        output_path=out / f"{stem}.mp4",
        max_seconds=max_seconds if max_seconds > 0 else None,
        detector_factory=detector_factory,
    )
    csv_path = write_csv(result.events, out / f"{stem}.csv")
    return RunOutput(result, csv_path.read_text(encoding="utf-8"), csv_path)


def class_rows(by_class: Mapping[str, Mapping[str, int]]) -> list[dict[str, Any]]:
    """Counts.by_class as table rows: class, A->B, B->A, total."""
    return [
        {
            "class": name,
            "A->B": dirs["A->B"],
            "B->A": dirs["B->A"],
            "total": dirs["A->B"] + dirs["B->A"],
        }
        for name, dirs in by_class.items()
    ]


class ProgressMeter:
    """Turns the pipeline's progress(fraction) calls into live UI updates.

    pipeline.run() calls progress once per processed frame (and once more
    with 1.0 at the end). It only passes a fraction, so this class counts the
    calls and measures time itself. To keep the page responsive it calls
    on_update only when the whole percent changes (about 100 updates per run,
    not one per frame) and at 1.0.

    The live numbers are approximate: the time includes model loading, like
    Stats.processing_fps, and the frame count can be 1 short at the end (the
    last frame may already report 1.0). The exact numbers come from Result.stats.
    """

    def __init__(
        self,
        on_update: Callable[[float, int, float], None],
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        """on_update(fraction, frames_done, elapsed_s)."""
        self._on_update = on_update
        self._clock = clock
        self._start = clock()
        self._last_percent = -1
        self.frames = 0

    def __call__(self, fraction: float) -> None:
        if fraction < 1.0:
            self.frames += 1  # the extra final call(1.0) is not a frame
        percent = int(fraction * 100)
        if percent != self._last_percent or fraction >= 1.0:
            self._last_percent = percent
            self._on_update(fraction, self.frames, self.elapsed)

    @property
    def elapsed(self) -> float:
        return self._clock() - self._start

    @property
    def fps(self) -> float:
        return self.frames / self.elapsed if self.elapsed > 0 else 0.0
