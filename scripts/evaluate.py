"""Run the counter on a hand-counted clip and compare with the ground truth (M5).

Usage (from the repo root, with the venv's python):
    python scripts/evaluate.py eval/ground_truth/sample.json
    python scripts/evaluate.py eval/ground_truth/sample.json --step 1

The line and the seconds come from the ground-truth JSON (the same file
render_line_only.py used), so system and person count the same line.
If the counts in the JSON are still null, only the system side is printed.
"""

import argparse
from pathlib import Path

from counter.evaluation import (
    NFR1_MAX_ERROR,
    GroundTruth,
    Row,
    compare,
    load_ground_truth,
    near_window_edge,
    nfr1_passes,
)
from counter.export import write_csv
from counter.pipeline import DEFAULT_FRAME_STEP, DEFAULT_WEIGHTS, Result, run

REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = REPO_ROOT / "data" / "outputs"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ground_truth", type=Path, help="eval/ground_truth/<clip>.json")
    parser.add_argument(
        "--video", type=Path, default=None, help="default: the JSON's video_file"
    )
    parser.add_argument(
        "--step", type=int, default=DEFAULT_FRAME_STEP, help="process every Nth frame"
    )
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="annotated video (default: data/outputs/eval_<clip>_step<N>.mp4)",
    )
    parser.add_argument(
        "--csv", type=Path, default=None, help="also write the events as CSV"
    )
    args = parser.parse_args()  # fmt: skip

    gt = load_ground_truth(args.ground_truth)
    video = args.video or REPO_ROOT / gt.video_file
    out = args.out or OUTPUT_DIR / f"eval_{gt.clip}_step{args.step}.mp4"

    # Every class the CLI allows (car, motorcycle, bus, truck): the person
    # counts every vehicle, so the system must look for every vehicle class.
    result = run(video, gt.line, frame_step=args.step, output_path=out,
                 weights=args.weights, max_seconds=gt.seconds)  # fmt: skip
    if args.csv is not None:
        write_csv(result.events, args.csv)
    report(gt, video, args.step, result, args.csv)


def fmt_row(row: Row) -> str:
    pct = "n/a" if row.pct is None else f"{row.pct:.1%}"
    return f"    {row.label:<18s} {row.system:>6d} {row.truth:>6d} {row.error:>+6d} {pct:>7s}"


def table(title: str, rows: list[Row]) -> None:
    print(title)
    print(f"    {'':<18s} {'system':>6s} {'truth':>6s} {'error':>6s} {'%':>7s}")
    for row in rows:
        print(fmt_row(row))


def report(
    gt: GroundTruth, video: Path, step: int, result: Result, csv_path: Path | None
) -> None:
    s = result.stats
    print()
    print(f"=== Evaluation: {gt.clip} ===")
    print(f"video        : {video} @ {s.source_fps:.2f} fps, first {gt.seconds:g} s "
          f"({s.source_frames} source frames)")  # fmt: skip
    print(
        f"line         : A=({gt.line.a.x:g}, {gt.line.a.y:g}) -> B=({gt.line.b.x:g}, {gt.line.b.y:g})"
    )
    print(f"frame step   : {step} ({s.frames_processed} frames processed, "
          f"{s.elapsed_s:.0f} s, {s.processing_fps:.2f} processed FPS)")  # fmt: skip
    print(f"output video : {result.output_video}")
    if csv_path is not None:
        print(f"events CSV   : {csv_path}")
    print(f"ground truth : counted by {gt.counted_by or '-'} on {gt.counted_on or '-'}")
    print()

    if gt.counts is None:
        print("WARNING: ground truth not filled in yet: system side only.")
        c = result.counts
        print(
            f"system       : A->B {c.by_direction['A->B']}, B->A {c.by_direction['B->A']}, total {c.total}"
        )
    else:
        rep = compare(result.events, gt)
        table(
            "counts (error = system - truth: + extra, - missed):",
            rep.directions + [rep.total],
        )
        if rep.by_class:
            print()
            table("per class:", rep.by_class)
        if rep.windows:
            print()
            table(f"per {gt.window_s:g} s window:", rep.windows)
        print()
        if gt.nfr1_target:
            verdict = "PASS" if nfr1_passes(rep) else "FAIL"
            print(f"NFR-1 (total error <= {NFR1_MAX_ERROR:.0%}): {verdict}")
        else:
            print("NFR-1: not judged on this clip (measured and documented only)")

    print()
    print(f"events ({len(result.events)}), class = track's majority class:")
    for e in result.events:
        print(
            f"    t={e.time_s:6.2f}s  frame {e.frame_index:5d}  #{e.track_id:<5d} {e.class_name:<10s} {e.direction}"
        )

    print()
    print(
        f"possible duplicates (clues only, check in the video): {len(s.possible_duplicates)}"
    )
    for p in s.possible_duplicates:
        print(f"    t={p.first.time_s:.2f}s #{p.first.track_id} ({p.first.class_name}) ~ "
              f"t={p.second.time_s:.2f}s #{p.second.track_id} ({p.second.class_name})  "
              f"dt={p.dt_s:.2f}s IoU={p.iou:.2f}")  # fmt: skip

    edge = near_window_edge(result.events, gt.window_s)
    print(f"events < 0.5 s from a {gt.window_s:g} s window edge (a +1/-1 there may be timing): "
          + (", ".join(f"{e.time_s:.2f}s" for e in edge) or "none"))  # fmt: skip
    print("unclear moments noted by the counter: "
          + (", ".join(f"{t:g}s" for t in gt.unclear_s) or "none"))  # fmt: skip


if __name__ == "__main__":
    main()
