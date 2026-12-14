# ADR-0002: Ultralytics YOLO with its built-in ByteTrack

- Status: accepted (owner decision, 2026-12-14). Re-check speed and ID stability in milestone M3.
- Date: 2026-12-14

## Context
We need detection + multi-object tracking on a CPU-only laptop, in a few hours, with parts the team can explain. Ultralytics code and its pretrained weights are offered under AGPL-3.0 (or a paid Enterprise license).

## Decision
- Detector: Ultralytics YOLO, nano size, COCO pretrained weights. The library's current default is `yolo26n.pt`.
- Tracker: ByteTrack through Ultralytics. No extra tracking dependency.
- Counting is NOT done by Ultralytics or supervision (see ADR-0003, ADR-0004).
- Annotation: plain OpenCV first; supervision (MIT) allowed for drawing only, if it clearly saves code.

## Verified API (ultralytics 8.4.237, read from the installed source on 2026-12-14)
Per-frame call, so our pipeline owns the loop:

```python
from ultralytics import YOLO
model = YOLO("yolo26n.pt")
results = model.track(frame, persist=True, tracker="bytetrack.yaml",
                      classes=[2, 3, 5, 7], verbose=False)   # car, motorcycle, bus, truck
boxes = results[0].boxes        # boxes.xyxy, boxes.cls, boxes.conf, boxes.id
```

Facts that matter for us:
- `persist=True` is required when calling frame by frame. Without it the tracker state can be reset and IDs restart.
- `boxes.id` can be `None` (no confirmed tracks in this frame). Our adapter must handle that.
- `track()` sets `conf=0.1` when we do not pass one, on purpose: ByteTrack's second stage needs low-confidence boxes. So the user's "confidence" slider must NOT be passed as `conf`. In the MVP it only filters what is drawn (see `docs/02-architecture.md`, Confidence boundary). Counting receives every tracked object.
- `bytetrack.yaml` defaults: `track_high_thresh 0.25`, `track_low_thresh 0.1`, `new_track_thresh 0.25`, `track_buffer 30`, `match_thresh 0.8`, `fuse_score True`. To tune, copy it into `configs/bytetrack.yaml` and pass its path.
- `track_buffer` is in frames and is not scaled by the video's fps in this version: 30 frames is 1 s at 30 fps but 2 s at 15 fps.
- Other trackers ship too (`botsort.yaml`, `ocsort.yaml`, `deepocsort.yaml`, ...). Switching is one argument.

Pin the exact version in `requirements.txt` at M0 and re-verify these facts if it changes.

## Alternatives considered
- Standalone `trackers` package (Apache-2.0): swappable trackers, cleaner license split, but one more dependency and API.
- RF-DETR (Apache-2.0 for N/S/M/L): permissive license, heavier on CPU.

## Trade-offs and consequences
Fewest moving parts. Detection and tracking are one library call, so we cannot easily feed another detector into this tracker. That is acceptable because ADR-0004 keeps counting independent of both. AGPL obligations are an open risk, see below.

## Licensing risk (open)
Keeping the repository public does **not** by itself settle every AGPL-3.0 obligation. AGPL has conditions on distribution and on offering the software to users over a network (for example a hosted demo), and they cover the combined work, model weights included as Ultralytics states them. For the MVP we only run it locally for a university demo. **Before any distribution or deployment** (publishing a packaged app, hosting a public demo, commercial use), someone must read the current Ultralytics license terms, decide the repo's own license accordingly, and record the result in a new ADR. Fallback if the terms do not fit: switch the detector to an Apache-2.0 option (ADR-0004 keeps that change inside `detector.py`).
