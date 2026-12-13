# ADR-0002: Ultralytics YOLO with its built-in ByteTrack; own counting logic

- Status: proposed (confirm after milestone M3 spike)
- Date: 2026-12-14

## Context
We need detection + multi-object tracking on CPU, in a few hours, with logic the team can explain. Ultralytics is licensed AGPL-3.0, so this repo must stay open source.

## Decision
- Detector: Ultralytics YOLO, smallest model (nano) with COCO pretrained weights.
- Tracker: `model.track(..., tracker="bytetrack.yaml")` from Ultralytics. No extra tracking dependency.
- Counting: our own code (`counting.py`), not a library's line counter, because it is the core idea the team must defend.
- Annotation: plain OpenCV drawing for now. Roboflow `supervision` (MIT) only if it clearly saves code.

## Alternatives considered
- Standalone `trackers` package (Apache-2.0, ByteTrack/SORT/OC-SORT): cleaner licensing separation and swappable trackers, but one more dependency and API to learn.
- RF-DETR (Apache-2.0 for N/S/M/L): permissive, but heavier on CPU and less beginner material.
- supervision LineZone: works, but hides the logic we must explain.

## Trade-offs and consequences
Fewest moving parts. Detector and tracker are coupled through one library call. We accept AGPL (public repo). Hide model access behind `detector.py` so it can be swapped.
