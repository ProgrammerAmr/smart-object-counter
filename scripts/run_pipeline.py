"""Count vehicles crossing a line in a video and write the annotated H.264 video.

Usage (from the repo root, with the venv's python):
    python scripts/run_pipeline.py data/sample.mp4 --line 200,560,1080,560 --seconds 20
    python scripts/run_pipeline.py data/sample.mp4 --line 200,560,1080,560 --csv data/outputs/events.csv

The line goes from A=(x1, y1) to B=(x2, y2) in pixels of the original video.
"A->B" means crossing from the side the arrow starts on to the side it points
to (the arrow is drawn in the video). Draw it in the lower third of the frame,
where vehicles are big and separated (M3 finding, README).
"""

import argparse
from pathlib import Path

from counter.constants import VEHICLE_CLASS_NAMES
from counter.counting import CounterConfig
from counter.export import write_csv
from counter.pipeline import DEFAULT_FRAME_STEP, DEFAULT_WEIGHTS, Result, run
from counter.types import Line, Point

REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = REPO_ROOT / "data" / "outputs"

# Class name -> COCO id, e.g. "car" -> 2 (counter.constants, docs/01 FR-3).
CLASS_IDS = {name: class_id for class_id, name in VEHICLE_CLASS_NAMES.items()}


def parse_line(text: str) -> Line:
    """'x1,y1,x2,y2' -> Line. argparse shows the ValueError message on bad input."""
    parts = text.split(",")
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("--line needs 4 numbers: x1,y1,x2,y2")
    try:
        x1, y1, x2, y2 = (float(p) for p in parts)
    except ValueError:
        raise argparse.ArgumentTypeError(f"--line has a non-number in {text!r}")
    if (x1, y1) == (x2, y2):
        raise argparse.ArgumentTypeError("--line: A and B must be different points")
    return Line(Point(x1, y1), Point(x2, y2))


def parse_classes(text: str) -> list[int]:
    names = [n.strip() for n in text.split(",") if n.strip()]
    unknown = [n for n in names if n not in CLASS_IDS]
    if unknown or not names:
        raise argparse.ArgumentTypeError(
            f"unknown class(es) {unknown}; choose from {', '.join(CLASS_IDS)}"
        )
    return [CLASS_IDS[n] for n in names]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video", type=Path)
    parser.add_argument("--line", type=parse_line, required=True, help="x1,y1,x2,y2")
    parser.add_argument(
        "--seconds", type=float, default=None, help="only the first N seconds"
    )
    parser.add_argument(
        "--step", type=int, default=DEFAULT_FRAME_STEP, help="process every Nth frame"
    )
    parser.add_argument(
        "--classes", type=parse_classes, default=list(CLASS_IDS.values()),
        help="comma-separated: car,motorcycle,bus,truck (default: all four)",
    )  # fmt: skip
    parser.add_argument(
        "--display-conf",
        type=float,
        default=0.0,
        help="hide boxes below this confidence (video only)",
    )
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="default: data/outputs/counted_<video>_step<N>.mp4",
    )
    parser.add_argument(
        "--csv", type=Path, default=None, help="also write the events to this CSV file"
    )
    args = parser.parse_args()

    out = args.out or OUTPUT_DIR / f"counted_{args.video.stem}_step{args.step}.mp4"
    last_tenth = -1

    def progress(fraction: float) -> None:
        nonlocal last_tenth
        if int(fraction * 10) > last_tenth:
            last_tenth = int(fraction * 10)
            print(f"  {fraction:4.0%}", flush=True)

    result = run(
        args.video,
        args.line,
        classes=args.classes,
        frame_step=args.step,
        display_conf=args.display_conf,
        counter_config=CounterConfig(),
        progress=progress,
        output_path=out,
        weights=args.weights,
        max_seconds=args.seconds,
    )
    report(args, result)
    if args.csv is not None:
        print(f"\nevents CSV       : {write_csv(result.events, args.csv)}")


def report(args: argparse.Namespace, result: Result) -> None:
    s = result.stats
    line = args.line
    print()
    print("=== Pipeline run ===")
    print(f"video            : {args.video.name} @ {s.source_fps:.1f} fps, "
          f"{s.source_frames} source frames ({s.source_frames / s.source_fps:.1f} s)")  # fmt: skip
    print(
        f"line             : A=({line.a.x:g}, {line.a.y:g}) -> B=({line.b.x:g}, {line.b.y:g})"
    )
    print(f"frame step       : {s.frame_step} -> {s.frames_processed} frames processed")
    print(f"run time         : {s.elapsed_s:.1f} s, {s.processing_fps:.2f} processed FPS "
          f"(whole run: model load, warm-up, decoding, drawing, H.264 writing)")  # fmt: skip
    print(f"output video     : {result.output_video} (H.264, {s.output_fps:g} fps)")

    print()
    c = result.counts
    print(
        f"counts           : A->B {c.by_direction['A->B']}, B->A {c.by_direction['B->A']}, total {c.total}"
    )
    for name, per_dir in c.by_class.items():
        print(f"    {name:<10s}: A->B {per_dir['A->B']}, B->A {per_dir['B->A']}")

    print()
    print(f"events ({len(result.events)}), class = track's majority class:")
    for e in result.events:
        print(
            f"    t={e.time_s:6.2f}s  frame {e.frame_index:5d}  #{e.track_id:<5d} {e.class_name:<10s} {e.direction}"
        )

    tracks = s.tracks.values()
    short = sum(1 for t in tracks if t.frames_seen < 10)
    gapped = sum(1 for t in tracks if t.gaps > 0)
    flicker = sum(1 for t in tracks if len(t.class_names) > 1)
    print()
    print(f"tracks           : {len(s.tracks)} unique IDs, {short} short (< 10 processed frames), "
          f"{gapped} with gaps, {flicker} changed class")  # fmt: skip

    print(
        f"possible duplicates (clues only, <= 0.5 s apart and IoU > 0.5): {len(s.possible_duplicates)}"
    )
    for p in s.possible_duplicates:
        print(f"    #{p.first.track_id} ({p.first.class_name}, t={p.first.time_s:.2f}s) ~ "
              f"#{p.second.track_id} ({p.second.class_name}, t={p.second.time_s:.2f}s)  "
              f"dt={p.dt_s:.2f}s IoU={p.iou:.2f}")  # fmt: skip


if __name__ == "__main__":
    main()
