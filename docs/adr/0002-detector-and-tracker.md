# ADR-0002: Ultralytics YOLO with its built-in ByteTrack

- Status: accepted (owner decision, 2026-12-14). Confirmed after M3 (2026-12-15): ByteTrack defaults kept (`track_buffer` 30), based on the measured comparison AND the owner's visual check (docs/06, M3).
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

Pin the exact version in `requirements.txt` at M2 (when Ultralytics is first integrated), not earlier, and re-verify these facts if it changes.

**Pinned in M2 (2026-12-15):** `ultralytics==8.4.237`, `torch==2.15.0+cpu` (ADR-0007). Facts above re-checked in the installed source: `track()` still sets `conf=0.1` when none is given, `bytetrack.yaml` defaults unchanged (`track_buffer 30`). New facts:
- ByteTrack's matching needs the `lap` package; if missing, Ultralytics pip-installs it at the first `track()` call. Pinned in `requirements.txt`.
- With `persist=True` the tracker never resets itself (`trackers/track.py`: the reset only runs `if not persist`). A new `Detector` creates a new model, predictor and tracker. So one `Detector` = one video (see `docs/02-architecture.md`).
- Track IDs are not contiguous: `STrack.activate()` takes a new ID for every new candidate track, but only confirmed (`is_activated`) tracks are returned (`trackers/byte_tracker.py`), so unconfirmed candidates leave gaps. On the sample, 100 frames showed 25 distinct IDs with the highest being 71.

## M3 evidence: ByteTrack parameters (2026-12-15)
Commands and full numbers: `docs/06-benchmarks.md`, section M3. First 20 s of `data/sample.mp4` (1200 frames at 60 fps), every frame processed, `yolo26n.pt`, imgsz 640. Runs are deterministic on CPU, so both configs saw the exact same detections.

Why test `track_buffer` only: at 60 fps the default 30 frames is just 0.5 s of occlusion (M2 note in docs/06). It was the main suspected weakness. No other parameter was touched.

| Metric | default (`track_buffer` 30) | `configs/bytetrack_buffer60.yaml` |
|---|---|---|
| Unique track IDs | 131 | 129 |
| Short tracks (< 10 frames) | 35 | 35 (same frames) |
| Tracks with gaps (recovered with the same id) | 36 | 39 |
| Track length median / p90 | 50 / 533 | 50 / 569 |
| Tracks that changed class | 36 | 36 |

Reading the numbers (clues, not proof):
- Buffer 60 changes almost nothing on this clip: 2 fewer IDs, 3 more recovered gaps. The 35 short tracks are identical, so they do not come from tracks expiring too early.
- Fewer IDs would not prove buffer 60 is better anyway: a longer buffer can also re-attach an old ID to a different car.
- Buffer 60 has a cost outside the tracker: `CounterConfig.forget_after_frames` is 60 and `check_forget_after()` warns when `forget_after_frames <= track_buffer` (the buffer-60 run printed that warning). Adopting it would also mean raising `forget_after_frames` (e.g. 90-120), so the change touches tracker AND counter.

**Decision (final, 2026-12-15): keep the `bytetrack.yaml` defaults (`track_buffer` 30).** The evidence does not justify buffer 60. `configs/bytetrack_buffer60.yaml` stays in the repo only to reproduce this comparison; the code default is unchanged.

Owner's visual check (docs/06, M3, "Owner's findings"), which closes the open points:
- Two real ID switches were seen: #9 -> #62 (van, also bus <-> truck flicker) and #13 -> #71 (car). Both are in the far, dense top region of the frame, where vehicles are small and crowded. A longer `track_buffer` does not address that, so the defaults stay.
- Consequence: the counting line goes in the lower third of the frame, where vehicles are big and separated (README usage guideline, M4).
- Class flicker (36 tracks change class): per-class counts use each track's majority class over its whole life, not the class at the crossing frame. Decided in ADR-0010 (M4).
- The short "truck/bus" tracks hypothesis (duplicate boxes on tracked cars) is not tuned away here. M4 lists suspicious event pairs as "possible duplicates"; M5 measures real counting accuracy. If either shows a problem near the line, this ADR is reopened.

## Alternatives considered
- Standalone `trackers` package (Apache-2.0): swappable trackers, cleaner license split, but one more dependency and API.
- RF-DETR (Apache-2.0 for N/S/M/L): permissive license, heavier on CPU.

## Trade-offs and consequences
Fewest moving parts. Detection and tracking are one library call, so we cannot easily feed another detector into this tracker. That is acceptable because ADR-0004 keeps counting independent of both. AGPL obligations are handled by ADR-0006, see below.

## Licensing (resolved by ADR-0006, 2026-12-15)
Ultralytics states that using its code or YOLO models (trained weights included) requires either making the whole project available under AGPL-3.0 or obtaining an Enterprise License. AGPL Section 13 adds obligations when a modified version is offered to users over a network. Making the repository public is not, by itself, the whole answer: the question is under which terms the application itself is used and distributed.

**Decision (ADR-0006): the project complies with AGPL-3.0; the repo is licensed AGPL-3.0-only (`LICENSE` at the root). M2 is unblocked. Any later deployment (for example a hosted demo) or change in distribution model must still be reviewed separately.** Fallback if AGPL stops fitting: an Apache-2.0 detector (ADR-0004 keeps that change inside `detector.py`).

This is a summary of Ultralytics' published position (https://www.ultralytics.com/license), not legal advice.
