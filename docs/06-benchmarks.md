# Benchmarks

## M2: detector + tracker speed on CPU (2026-12-15)

Command: `python scripts/run_detector.py data/sample.mp4 --frames 100`

| Item | Value |
|---|---|
| Machine | Intel Xeon E-2176M (6 cores / 12 threads), 30 GB RAM, no GPU |
| Software | Python 3.12.3, torch 2.15.0+cpu (8 threads), ultralytics 8.4.237, opencv-python 5.1.0.95 |
| Model | `yolo26n.pt` (COCO), `imgsz=640`, classes car/motorcycle/bus/truck, ByteTrack defaults |
| Video | `data/sample.mp4` (docs/samples.md): 1280x720, **60 fps** |
| Timed | frames 1–99 (frame 0 is warm-up: ~5.2–5.6 s), `detector.track()` only, video decoding not included |
| **Result** | **136–141 ms per frame = 7.1–7.3 FPS** (two runs: 7.1 and 7.3) |

Detections: 15–19 tracked vehicles per frame (median 18); the two runs gave identical output (deterministic on CPU).

## What this means for M4: frame skipping is likely needed
- The source is 60 fps; we process ~7 fps. That is about **8x slower than real time**.
- Full 60 s clip, every frame: 3600 frames / 7.2 FPS ≈ **8.3 minutes**, plus decoding, drawing and H.264 writing.
- Processing every 3rd frame (20 fps effective) would take ≈ 2.8 minutes. Cars move further between processed frames, which makes tracking harder; check ID stability (M3) before choosing the step.
- Frame skipping is already safe for counting: `confirm_frames` and `forget_after_frames` count processed frames (docs/05). But ByteTrack's `track_buffer` (30 calls) then covers more real time: 0.5 s at step 1, 1.5 s at step 3 (60 fps source).
- Other levers if needed: smaller `imgsz` (e.g. 480), fewer torch threads competing with video encoding, ONNX/OpenVINO export (needs a new ADR).
