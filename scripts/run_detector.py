"""M2 check: run the detector on the first N frames of a video, print what it
finds, and measure the speed on this machine (CPU).

Usage (from the repo root, with the venv's python):
    python scripts/run_detector.py data/sample.mp4 --frames 100

Weights are downloaded once to data/models/ (gitignored).
"""

import argparse
import time
from pathlib import Path

import cv2
import torch

from counter.counting import CounterConfig, check_forget_after
from counter.detector import Detector
from counter.pipeline import DEFAULT_WEIGHTS

REPO_ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video", type=Path)
    parser.add_argument("--frames", type=int, default=100)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()

    cap = cv2.VideoCapture(str(args.video))
    if not cap.isOpened():
        raise SystemExit(f"cannot open video: {args.video}")
    video_fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    detector = Detector(args.weights, imgsz=args.imgsz)  # one Detector per video
    check_forget_after(CounterConfig(), detector.track_buffer)

    times: list[float] = []  # seconds per frame, detector only (no video decoding)
    for index in range(args.frames):
        ok, frame = cap.read()
        if not ok:
            print(f"video ended after {index} frames")
            break
        start = time.perf_counter()
        objects = detector.track(frame)
        times.append(time.perf_counter() - start)

        print(f"frame {index:3d}: {len(objects)} tracked")
        for obj in objects:
            x1, y1, x2, y2 = (round(v) for v in obj.box)
            print(
                f"    id={obj.track_id:<3d} {obj.class_name:<10s} "
                f"conf={obj.confidence:.2f} box=({x1}, {y1}, {x2}, {y2})"
            )
    cap.release()

    # Frame 0 is a warm-up (first call is slow: memory setup, tracker init).
    measured = times[1:]
    if not measured:
        raise SystemExit("need at least 2 frames to measure speed")
    mean_s = sum(measured) / len(measured)
    print()
    print(f"video          : {args.video.name}, {width}x{height} @ {video_fps:.1f} fps")
    print(f"model          : {args.weights.name}, imgsz={args.imgsz}")
    print(f"torch          : {torch.__version__}, threads={torch.get_num_threads()}")
    print(f"track_buffer   : {detector.track_buffer}")
    print(f"first frame    : {times[0] * 1000:.0f} ms (warm-up, not counted)")
    print(f"frames timed   : {len(measured)}")
    print(f"mean per frame : {mean_s * 1000:.1f} ms")
    print(f"detector FPS   : {1 / mean_s:.1f}")


if __name__ == "__main__":
    main()
