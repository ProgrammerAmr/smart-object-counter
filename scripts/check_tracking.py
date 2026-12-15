"""M3 check: run the tracker on the start of a video, save an annotated video
to watch, and print track statistics that hint at ID switches.

Usage (from the repo root):
    python scripts/check_tracking.py data/sample.mp4 --seconds 20
    python scripts/check_tracking.py data/sample.mp4 --seconds 20 \
        --tracker configs/bytetrack_buffer60.yaml

The video is written with OpenCV's mp4v codec: fine for local players (VLC,
mpv), usually NOT playable in a browser. Browser-playable H.264 is M4.
Every frame is processed (no frame skipping; that is M4 too).
"""

import argparse
import statistics
import time
from pathlib import Path

import cv2

from counter.annotate import draw
from counter.counting import CounterConfig, check_forget_after
from counter.detector import Detector
from counter.track_stats import length_stats, summarize_tracks, touches_border
from counter.types import TrackedObject

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WEIGHTS = REPO_ROOT / "data" / "models" / "yolo26n.pt"
OUTPUT_DIR = REPO_ROOT / "data" / "outputs"
SHORT_BELOW = 10  # tracks seen in fewer processed frames than this are "short"


def stamp(frame, frame_index: int, fps: float) -> None:
    """Frame number and time in the bottom-left corner (in place), so notes
    taken while watching can point to an exact frame."""
    text = f"frame {frame_index}  t={frame_index / fps:.2f}s"
    y = frame.shape[0] - 12
    cv2.putText(
        frame, text, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 4, cv2.LINE_AA
    )
    cv2.putText(
        frame,
        text,
        (10, y),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video", type=Path)
    parser.add_argument("--seconds", type=float, default=20.0)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument(
        "--tracker",
        default="bytetrack.yaml",
        help="Ultralytics tracker name or path to a yaml file",
    )
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="output video (default: data/outputs/tracking_<video>_<tracker>.mp4)",
    )
    args = parser.parse_args()

    cap = cv2.VideoCapture(str(args.video))
    if not cap.isOpened():
        raise SystemExit(f"cannot open video: {args.video}")
    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        raise SystemExit(f"video reports fps={fps}; cannot convert seconds to frames")
    n_frames = round(args.seconds * fps)

    out_path = (
        args.out
        or OUTPUT_DIR / f"tracking_{args.video.stem}_{Path(args.tracker).stem}.mp4"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)

    detector = Detector(
        args.weights, tracker=args.tracker, imgsz=args.imgsz
    )  # one per video
    check_forget_after(CounterConfig(), detector.track_buffer)

    frames: list[tuple[int, list[TrackedObject]]] = []
    writer = None
    width = height = 0
    start = time.perf_counter()
    for index in range(n_frames):
        ok, frame = cap.read()
        if not ok:
            print(f"video ended after {index} frames")
            break
        if writer is None:
            # Size from the real frame, not CAP_PROP_*: if the writer size does not
            # match the frames, OpenCV silently writes a broken or empty file.
            height, width = frame.shape[:2]
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            writer = cv2.VideoWriter(str(out_path), fourcc, fps, (width, height))
            if not writer.isOpened():
                raise SystemExit(f"cannot open video writer for {out_path}")

        objects = detector.track(frame)
        frames.append((index, objects))

        annotated = draw(
            frame, objects
        )  # display_conf=0: show everything the tracker keeps
        stamp(annotated, index, fps)
        writer.write(annotated)

        if index % 120 == 0:
            print(f"  frame {index}/{n_frames} ({time.perf_counter() - start:.0f} s)")
    cap.release()
    if writer is not None:
        writer.release()
    elapsed = time.perf_counter() - start
    if not frames:
        raise SystemExit("no frames read")

    report(args, frames, fps, width, height, elapsed, out_path, detector.track_buffer)


def report(args, frames, fps, width, height, elapsed, out_path, track_buffer) -> None:
    last_index = frames[-1][0]
    summaries = summarize_tracks(frames)
    per_frame = [len(objs) for _, objs in frames]

    print()
    print("=== Tracking check ===")
    print(f"video            : {args.video.name}, {width}x{height} @ {fps:.1f} fps")
    print(f"tracker          : {args.tracker} (track_buffer={track_buffer})")
    print(f"frames processed : {len(frames)} ({len(frames) / fps:.1f} s of video)")
    print(
        f"run time         : {elapsed:.0f} s ({len(frames) / elapsed:.1f} FPS incl. drawing+writing)"
    )
    print(
        f"objects / frame  : median {statistics.median(per_frame)}, max {max(per_frame)}"
    )
    if not summaries:
        print("no tracks at all")
        return

    stats = length_stats(summaries.values(), short_below=SHORT_BELOW)
    print(f"unique IDs       : {stats.n_tracks} (highest ID {max(summaries)})")
    print(
        f"track length     : min {stats.min}, median {stats.median}, p90 {stats.p90}, "
        f"max {stats.max} (processed frames)"
    )
    print("length histogram :")
    for label, count in stats.histogram.items():
        print(f"    {label:>7} frames: {count:3d}  {'#' * count}")

    gapped = [s for s in summaries.values() if s.gaps > 0]
    flicker = [s for s in summaries.values() if len(s.class_names) > 1]
    print(f"tracks with gaps : {len(gapped)} (lost, then found again with the SAME id)")
    print(f"class flicker    : {len(flicker)} tracks changed class name")

    short = sorted(
        (s for s in summaries.values() if s.frames_seen < SHORT_BELOW),
        key=lambda s: s.first_frame,
    )
    print(f"short tracks     : {len(short)} (< {SHORT_BELOW} frames)")
    if short:
        print(
            "    id    class       seen  frames       time (s)       start-at-border end-at-border cut-by-clip"
        )
        for s in short:
            cut = (
                "start"
                if s.first_frame == 0
                else "end"
                if s.last_frame == last_index
                else "-"
            )
            print(
                f"    {s.track_id:<5d} {s.class_name:<10s} {s.frames_seen:4d}  "
                f"{s.first_frame:4d}-{s.last_frame:<4d}  "
                f"{s.first_frame / fps:6.2f}-{s.last_frame / fps:<6.2f}  "
                f"{'yes' if touches_border(s.first_box, width, height) else 'no':<15s} "
                f"{'yes' if touches_border(s.last_box, width, height) else 'no':<13s} {cut}"
            )

    print()
    print(
        "NOTE: these numbers are clues for ID switches, not proof. A short track can be"
    )
    print(
        "a car entering/leaving the frame, a car cut by the clip start/end, or a false"
    )
    print(
        "detection. Fewer IDs is not automatically better: it can also mean an old ID"
    )
    print(
        "was re-attached to a different car. Only watching the video confirms a switch."
    )

    # Self-check: read the written file back.
    check = cv2.VideoCapture(str(out_path))
    n_out = int(check.get(cv2.CAP_PROP_FRAME_COUNT))
    size_out = (
        int(check.get(cv2.CAP_PROP_FRAME_WIDTH)),
        int(check.get(cv2.CAP_PROP_FRAME_HEIGHT)),
    )
    check.release()
    print()
    print(
        f"output video     : {out_path} ({n_out} frames, {size_out[0]}x{size_out[1]}, mp4v)"
    )


if __name__ == "__main__":
    main()
