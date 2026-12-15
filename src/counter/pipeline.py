"""Run the whole counter on one video: read -> detect+track -> count -> draw -> write.

This is the one function the UI (M6) and the CLI (scripts/run_pipeline.py)
call. It never imports streamlit (ADR-0001): the UI passes a progress
callback instead.

Per processed frame (docs/02-architecture.md, Data flow):
    frame -> detector.track -> LineCounter.update -> annotate.draw -> H264Writer
After the last frame (events.py, ADR-0010):
    majority class per track -> counts -> possible duplicates -> track stats
"""

import math
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from counter.annotate import draw
from counter.counting import CounterConfig, LineCounter, check_forget_after
from counter.constants import VEHICLE_CLASSES
from counter.detector import Detector
from counter.events import (
    Counts,
    DuplicatePair,
    apply_majority_class,
    count_events,
    possible_duplicates,
)
from counter.track_stats import TrackSummary, summarize_tracks
from counter.types import Box, CrossingEvent, Line, TrackedObject
from counter.video_io import H264Writer, iter_frames, read_info

# Measured choice, see ADR-0009 and docs/06 (M4, M5): every frame. Step 3 lost a
# fast vehicle on a 30 fps clip in M5. Callers can still pass a bigger step.
DEFAULT_FRAME_STEP = 1

# Editable install (ADR-0005): src/counter/pipeline.py -> repo root is parents[2].
DEFAULT_WEIGHTS = Path(__file__).resolve().parents[2] / "data" / "models" / "yolo26n.pt"


class DetectorLike(Protocol):
    """What the pipeline needs from a detector. The real one is
    counter.detector.Detector; tests pass a fake with the same two members."""

    @property
    def track_buffer(self) -> int: ...

    def track(self, frame: np.ndarray) -> list[TrackedObject]: ...


def check_line(line: Line, width: int, height: int) -> None:
    """Raise ValueError if the counting line cannot work on a width x height video.

    Checked before the model is loaded, so a bad line fails in a second, not
    after a long run (docs/02, API errors: zero-length line, line outside the frame).
    - zero length: A == B has no direction, so no side and no crossing.
    - outside the frame: every point must be in [0, width] x [0, height]
      (edges included). A point outside usually means coordinates were typed
      for another video size, or display pixels were not mapped to video pixels.
    """
    if line.a == line.b:
        raise ValueError("line has zero length (A == B): choose two different points")
    for name, point in (("A", line.a), ("B", line.b)):
        if not (0 <= point.x <= width and 0 <= point.y <= height):
            raise ValueError(
                f"point {name}=({point.x:g}, {point.y:g}) is outside the frame "
                f"(0..{width} x 0..{height})"
            )


@dataclass(frozen=True)
class Stats:
    """How the run went. Frame counts below are PROCESSED frames unless named 'source'."""

    source_fps: float
    frame_step: int
    source_frames: int  # source frames covered (last processed index + 1)
    frames_processed: int
    elapsed_s: float  # whole run() call: model loading/warm-up, decoding, encoding
    processing_fps: float  # frames_processed / elapsed_s
    output_fps: float  # source_fps / frame_step: output lasts as long as the source
    possible_duplicates: list[DuplicatePair]
    # Per track ID; first_frame/last_frame/frames_seen count processed frames,
    # so lengths and gaps compare fairly between frame steps.
    tracks: dict[int, TrackSummary]


@dataclass(frozen=True)
class Result:
    events: list[CrossingEvent]  # class_name = the track's majority class
    counts: Counts
    output_video: Path
    stats: Stats


def run(
    video_path: str | Path,
    line: Line,
    classes: Sequence[int] = VEHICLE_CLASSES,
    frame_step: int = DEFAULT_FRAME_STEP,
    display_conf: float = 0.0,
    counter_config: CounterConfig | None = None,
    progress: Callable[[float], None] | None = None,
    *,
    output_path: str | Path | None = None,
    weights: str | Path = DEFAULT_WEIGHTS,
    max_seconds: float | None = None,
    detector_factory: Callable[[], DetectorLike] | None = None,
) -> Result:
    """Count line crossings in a video and write the annotated H.264 video.

    - classes: COCO class ids to detect (default car, motorcycle, bus, truck).
    - frame_step: process every Nth frame (1 = every frame). The output video
      contains only the processed frames, at source_fps / frame_step, so it
      lasts as long as the source. (Copying the skipped frames would show
      boxes lagging behind the cars.)
    - display_conf: only hides low-confidence boxes in the video; counting
      always sees every tracked object (docs/02, Confidence boundary).
    - progress: called with a fraction in [0, 1] after each processed frame,
      and with 1.0 at the end.
    - line: must pass check_line() for this video (ValueError before any work).
    - output_path: where to write the video (default: a new temp .mp4 file).
    - max_seconds: process only the start of the video.
    - detector_factory: builds the detector; default Detector(weights, classes).
      It is called once per run: a new detector per video, because the
      tracker keeps state between frames (persist=True, docs/02).
    """
    start = time.perf_counter()
    if frame_step < 1:
        raise ValueError(f"frame_step must be >= 1, got {frame_step}")
    if not classes:
        raise ValueError("classes must not be empty")
    config = counter_config if counter_config is not None else CounterConfig()

    info = read_info(video_path)
    check_line(line, info.width, info.height)
    max_frames = round(max_seconds * info.fps) if max_seconds is not None else None
    n_source = (
        info.frame_count if max_frames is None else min(info.frame_count, max_frames)
    )
    expected = max(1, math.ceil(n_source / frame_step))  # for progress only

    if detector_factory is None:
        detector: DetectorLike = Detector(weights, classes=classes)
    else:
        detector = detector_factory()
    check_forget_after(config, detector.track_buffer)
    counter = LineCounter(line, config)  # new per run, like the detector

    if output_path is None:
        with tempfile.NamedTemporaryFile(
            prefix="counted_", suffix=".mp4", delete=False
        ) as tmp:
            output_path = tmp.name
    output_fps = info.fps / frame_step

    events: list[CrossingEvent] = []
    event_boxes: list[Box] = []  # box of each event's track at its crossing frame
    votes: dict[int, Counter[str]] = {}  # track_id -> class names over its life
    per_frame: list[tuple[int, list[TrackedObject]]] = []  # for track stats
    writer: H264Writer | None = None
    last_index = -1
    try:
        for frame_index, frame in iter_frames(video_path, frame_step, max_frames):
            objects = detector.track(frame)
            new_events = counter.update(frame_index, frame_index / info.fps, objects)

            boxes = {obj.track_id: obj.box for obj in objects}
            for event in new_events:
                events.append(event)
                event_boxes.append(boxes[event.track_id])
            for obj in objects:
                votes.setdefault(obj.track_id, Counter())[obj.class_name] += 1
            per_frame.append((len(per_frame), objects))

            if writer is None:  # size from the real frame, not the header
                height, width = frame.shape[:2]
                writer = H264Writer(output_path, output_fps, (width, height))
            # Live overlay: directions + total only (final classes come at the end).
            overlay = count_events(events).overlay()
            writer.write(draw(frame, objects, display_conf, line, overlay))

            last_index = frame_index
            if progress is not None:
                progress(min(len(per_frame) / expected, 1.0))
    finally:
        if writer is not None:
            writer.close()
    if not per_frame:
        raise ValueError(f"no frames could be read from {video_path}")

    final_events = apply_majority_class(events, votes)
    duplicates = possible_duplicates(list(zip(final_events, event_boxes)))
    elapsed = time.perf_counter() - start
    if progress is not None:
        progress(1.0)

    stats = Stats(
        source_fps=info.fps,
        frame_step=frame_step,
        source_frames=last_index + 1,
        frames_processed=len(per_frame),
        elapsed_s=elapsed,
        processing_fps=len(per_frame) / elapsed,
        output_fps=output_fps,
        possible_duplicates=duplicates,
        tracks=summarize_tracks(per_frame),
    )
    return Result(final_events, count_events(final_events), Path(output_path), stats)
