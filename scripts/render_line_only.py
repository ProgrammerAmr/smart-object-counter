"""Write a copy of a clip with ONLY the counting line, the A->B arrow and a
timestamp drawn: the video a person watches to count vehicles by hand (M5).

No boxes, no track IDs, no counts: the hand count must not be biased by the
system's output (ADR-0012).

The line and the seconds come from the ground-truth JSON, never from the
command line, so the person counts exactly the line that evaluate.py checks.

Usage (from the repo root, with the venv's python):
    python scripts/render_line_only.py eval/ground_truth/sample.json
Then follow the counting guide in eval/README.md.
"""

import argparse
from pathlib import Path

from counter.annotate import draw, draw_timestamp
from counter.evaluation import load_ground_truth
from counter.video_io import H264Writer, iter_frames, read_info

REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = REPO_ROOT / "data" / "outputs"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ground_truth", type=Path, help="eval/ground_truth/<clip>.json")
    parser.add_argument(
        "--video", type=Path, default=None, help="default: the JSON's video_file"
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="default: data/outputs/lineonly_<clip>.mp4",
    )
    args = parser.parse_args()

    gt = load_ground_truth(args.ground_truth)
    video = args.video or REPO_ROOT / gt.video_file
    out = args.out or OUTPUT_DIR / f"lineonly_{gt.clip}.mp4"
    info = read_info(video)
    max_frames = round(gt.seconds * info.fps)

    # Every source frame at the source fps: the person can step frame by frame.
    writer: H264Writer | None = None
    try:
        for index, frame in iter_frames(video, step=1, max_frames=max_frames):
            if writer is None:
                height, width = frame.shape[:2]
                writer = H264Writer(out, info.fps, (width, height))
            writer.write(draw_timestamp(draw(frame, [], line=gt.line), index, info.fps))
    finally:
        if writer is not None:
            writer.close()
    if writer is None:
        raise SystemExit(f"no frames could be read from {video}")

    print(f"clip        : {gt.clip} ({video.name}, {info.fps:.2f} fps)")
    print(
        f"line        : A=({gt.line.a.x:g}, {gt.line.a.y:g}) -> B=({gt.line.b.x:g}, {gt.line.b.y:g})"
    )
    print(
        f"written     : {out} ({writer.frames_written} frames = {writer.frames_written / info.fps:.1f} s, H.264)"
    )
    print(
        "next        : count by hand with eval/README.md, then fill in",
        args.ground_truth,
    )


if __name__ == "__main__":
    main()
