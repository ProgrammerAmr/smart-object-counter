"""How fast do vehicles move in a clip? Tracker only: no line, no counting (M5).

Used to check that a clip really has faster traffic than another one before
using it to test frame skipping (ADR-0009 caveat). Prints per-track speed
statistics in px/s and in box heights per second, and what that means per
processed frame at a given step.

Usage (from the repo root, with the venv's python):
    python scripts/measure_motion.py data/sample.mp4 --seconds 10
"""

import argparse
import statistics
from pathlib import Path

from counter.detector import Detector
from counter.pipeline import DEFAULT_WEIGHTS
from counter.track_stats import summarize_tracks, track_motion
from counter.types import TrackedObject
from counter.video_io import iter_frames, read_info


def pct(values: list[float], q: float) -> float:
    """Nearest-rank percentile of a non-empty list."""
    ordered = sorted(values)
    return ordered[max(0, round(q * len(ordered)) - 1)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video", type=Path)
    parser.add_argument("--seconds", type=float, default=10.0)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--min-span", type=float, default=1.0,
                        help="ignore tracks seen for less than this many seconds")  # fmt: skip
    parser.add_argument("--steps", default="1,3", help="steps to translate speeds into")
    args = parser.parse_args()

    info = read_info(args.video)
    detector = Detector(args.weights)  # every frame (step 1): best tracking
    frames: list[tuple[int, list[TrackedObject]]] = []
    for index, frame in iter_frames(args.video, 1, round(args.seconds * info.fps)):
        frames.append((index, detector.track(frame)))  # SOURCE frame index

    summaries = summarize_tracks(frames)
    motions = [m for s in summaries.values()
               if (m := track_motion(s, info.fps, args.min_span)) is not None]  # fmt: skip
    if not motions:
        raise SystemExit("no track lasted long enough to measure")
    px = [m.px_per_s for m in motions]
    rel = [m.heights_per_s for m in motions]

    print(f"video   : {args.video.name}, {info.width}x{info.height} @ {info.fps:.2f} fps, "
          f"first {args.seconds:g} s ({len(frames)} frames, every frame tracked)")  # fmt: skip
    print(
        f"tracks  : {len(summaries)} IDs, {len(motions)} seen for >= {args.min_span:g} s"
    )
    print(f"{'':<22s} {'median':>8s} {'p75':>8s} {'p90':>8s}")
    print(
        f"{'px / s':<22s} {statistics.median(px):8.0f} {pct(px, 0.75):8.0f} {pct(px, 0.9):8.0f}"
    )
    print(
        f"{'box heights / s':<22s} {statistics.median(rel):8.2f} {pct(rel, 0.75):8.2f} {pct(rel, 0.9):8.2f}"
    )
    for step in (int(s) for s in args.steps.split(",")):
        k = step / info.fps  # seconds between processed frames
        print(f"{f'box heights / frame @ step {step}':<22s} "
              f"{statistics.median(rel) * k:8.3f} {pct(rel, 0.75) * k:8.3f} {pct(rel, 0.9) * k:8.3f}")  # fmt: skip


if __name__ == "__main__":
    main()
