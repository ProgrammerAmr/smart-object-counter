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

## M3: visual tracking check (2026-12-15)

Command (one run per tracker config, every frame processed, no frame skipping):
```bash
python scripts/check_tracking.py data/sample.mp4 --seconds 20
python scripts/check_tracking.py data/sample.mp4 --seconds 20 --tracker configs/bytetrack_buffer60.yaml
```
Videos are written to `data/outputs/` (gitignored, mp4v: open with VLC/mpv, not a browser). Do not publish frames from them: number plates are readable (docs/samples.md).

### Track statistics (first 20 s = 1200 frames, `yolo26n.pt`, imgsz 640)
| Metric | default `bytetrack.yaml` (track_buffer 30) | `bytetrack_buffer60.yaml` |
|---|---|---|
| Objects per frame | median 18, max 22 | median 18, max 22 |
| Unique track IDs | 131 (highest ID 746) | 129 (highest ID 737) |
| Track length (processed frames) | min 1, median 50, p90 533, max 1134 | min 1, median 50, p90 569, max 1134 |
| Histogram 1-4 / 5-9 / 10-29 / 30-119 / 120+ | 18 / 17 / 22 / 23 / 51 | 18 / 17 / 19 / 24 / 51 |
| Short tracks (< 10 frames) | 35 | 35 (same frames as default) |
| Tracks with gaps (lost, found again with the same id) | 36 | 39 |
| Tracks that changed class name | 36 | 36 |
| Run time, whole loop (decoding + ~5 s warm-up + tracking + drawing + mp4v writing) | 238 s = 5.0 FPS | 239 s = 5.0 FPS |

What the numbers suggest (to confirm by watching):
- **track_buffer 60 changes almost nothing here**: 2 fewer IDs, 3 more recovered gaps, and the **same 35 short tracks at the same frames**. So the short tracks are not caused by lost tracks expiring too early.
- **27 of the 35 short tracks are labelled truck or bus, and 28 of the 35 start and end in the middle of the image** (not at the border). Hypothesis: a second, short-lived "truck" box on top of a car that already has a track (problem type 4 below), not a car losing its id. Check e.g. t = 4.95 s (ids 176 + 177 appear together), 7.55-8.63 s (several short bus tracks), 19.30 s (ids 734 + 736 together).
- **36 tracks changed class name** (car <-> truck): matters for per-class counts in M4/M5.
- Only 6 short tracks touch the border at both ends (cars entering/leaving); 1 is cut by the clip end.
- Speed: 5.0 FPS for the whole loop vs 7.2 FPS for `detector.track()` alone (M2). The gap covers video decoding, the warm-up frame, drawing and writing together; they were not timed separately.

**These numbers are clues for ID switches, not proof.** A short track can be a car entering or leaving the frame, a car cut by the clip start/end, or a false detection. Fewer IDs is not automatically better: it can also mean an old ID was wrongly re-attached to a different car. Only watching the video confirms a switch.

### What to look for while watching
Watch at 0.25–0.5x speed. Jump first to the short tracks listed above (the frame number and time are stamped bottom-left of every frame). Watch both videos for the same moments.
1. **ID change on the same car**: the number on a car changes while it is clearly the same car.
2. **Swap between close cars**: two neighbours exchange IDs (often when boxes overlap or a car changes lane).
3. **Lost under occlusion**: a car hidden behind a truck comes back with a NEW id (same id = good).
4. **Boxes on non-vehicles**: signs, shadows, road marks; a box on only part of a car; one box over two cars.
5. **Class flicker**: the same id changes label (car <-> truck). Matters for per-class counts.
6. **Where it fails**: far/small cars (top of the image) vs near cars. This tells us where to put the counting line in M4.

### Owner's findings (visual check, 2026-12-15)
Watched by: Amr (owner).

| Time (s) | IDs | Vehicle | Problem type (list above) | Where / notes |
|---|---|---|---|---|
| ~0.55 | #9 -> #62 | van | 1 (ID change) + 5 (class flicker bus <-> truck) | far region (top of the image), dense traffic |
| not noted | #13 -> #71 | car | 1 (ID change) | same far, dense region |

All ID switches seen were in the far, dense top region, where vehicles are small and close together.

**Conclusion: keep the ByteTrack defaults (`track_buffer` 30).** Consequence for M4: draw the counting line in the lower third of the frame, where vehicles are big and separated.

Note added during M4 (not part of the owner's observations): the M3 numbers agree with this conclusion. `track_buffer` 60 left the same 35 short tracks, so a longer buffer would not fix switches among small, crowded far vehicles. Class flicker (type 5) is handled in M4 by a majority vote of the class over each track's life (ADR-0010).

## M4: frame step, whole pipeline (2026-12-15)

Command (same line for every run, in the lower third across the near carriageway):
```bash
python scripts/run_pipeline.py data/sample.mp4 --line 200,560,1080,560 --seconds 20 --step N
```
Same machine and model as M2/M3. Time = the whole `pipeline.run()` call: model loading, warm-up, decoding, tracking, counting, drawing, H.264 encoding (ADR-0008). Processed FPS = processed frames / that time. Note: a ~10 s pytest run overlapped with the step-1 run, so step 1 may be slightly slow.

| Step | Processed frames | Time (s) | Processed FPS | Source frames / s | Events A->B / B->A / total | Classes (majority) | Possible duplicates | Unique IDs | Short tracks (< 10 processed frames) | Tracks with gaps | Tracks that changed class |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1200 | 224.1 | 5.35 | 5.4 | 0 / 16 / 16 | 15 car, 1 bus | 0 | 131 | 35 | 36 | 36 |
| 2 | 600 | 118.0 | 5.09 | 10.2 | 0 / 16 / 16 | 15 car, 1 bus | 0 | 118 | 33 | 26 | 24 |
| 3 | 400 | 83.7 | 4.78 | 14.3 | 0 / 16 / 16 | 15 car, 1 bus | 0 | 99 | 27 | 21 | 23 |

**NFR-2 (30 s of 720p in <= 3 min = 180 s)**, extrapolated from 20 s as (1800 / step) / processed FPS. An extrapolation, not a 30 s run. It is slightly pessimistic: the fixed cost (model load + ~5 s warm-up) is spread over 20 s here, but would be spread over 30 s in a real 30 s run.

| Step | Extrapolated time for 30 s | NFR-2 |
|---|---|---|
| 1 | 1800 / 5.35 = 336 s | fails |
| 2 | 900 / 5.09 = 177 s | passes by 3 s (98 % of the budget) |
| 3 | 600 / 4.78 = 126 s | passes (70 % of the budget) |

What the numbers say:
- **Counts: identical.** All three steps give the same 16 crossings, at the same moments (within 0.05 s, one processed frame at step 3). Track IDs differ between runs (IDs are just labels), the vehicles do not.
- **Tracking: not worse with bigger steps** on these clues: fewer IDs, fewer short tracks, fewer gaps, fewer class changes. This is not proof that tracking is *better*: lengths are counted in processed frames, so "< 10 frames" means < 0.17 s at step 1 but < 0.5 s at step 3, and a short loss can fall into a skipped frame and never show as a gap. The point is that we see no sign of more ID switches near the line.
- Processed FPS drops a little with bigger steps: fixed costs (model load + ~5 s warm-up) are a bigger share of a shorter run, and skipped frames are still decoded (`grab()`).
- Output videos (H.264 High, yuv420p, 1280x720): 1200 frames @ 60 fps (6.9 MB), 600 @ 30 fps (6.2 MB), 400 @ 20 fps (5.7 MB), all exactly 20.0 s long.
- Browser check of the real outputs (test page with a `<video>` that writes its state into the page):
  - Headless Chrome, step 1 and step 3, starting at 10 s (`#t=10`): `LOADED t=10.00 readyState=4 1280x720 duration=20.00`, then 1.5 s after `play()` `currentTime=11.50`: the middle of the video decodes and the playback clock advances. 5 of 6 repeated runs advanced; one stayed at 10.00 (headless timing). Without `#t=`, headless virtual time does not move the media clock (`currentTime=0.00`), and an explicit seek never finished headless, so the `#t=10` start is the test we use.
  - Headless Firefox (snap): screenshot shows the first frame of step 3 with boxes, line and live counts.
  - Control: the M3 mp4v file fails in both (`DEMUXER_ERROR_NO_SUPPORTED_STREAMS`, `Failed to open media`).
- Limit of this test: the sample's near carriageway is a slow queue. Fast free-flowing traffic moves further between processed frames; re-check the step on such a clip in M5.

**Decision: default `frame_step = 3`** (ADR-0009).

## M5: accuracy against a hand count (2026-12-15, in progress)

**Status: awaiting the owner's blind hand count.** The system's counts for the M5 clips are held back until then (ADR-0012), so this section has no numbers yet.

Method (ADR-0012, guide in `eval/README.md`):
```bash
python scripts/render_line_only.py eval/ground_truth/sample.json   # video with line + arrow + timestamp only
# ... count by hand, fill in eval/ground_truth/sample.json ...
python scripts/evaluate.py eval/ground_truth/sample.json            # default frame_step 3
```
- error = system - truth (`+` extra, `-` missed); % = |error| / truth; NFR-1 = total error <= 10 % on the easy clip.
- Same machine and model as M2-M4; classes car, motorcycle, bus, truck; ByteTrack defaults; `CounterConfig()` defaults (counting logic unchanged in M5).

### Clips
| Clip | Ground truth | Seconds | Line | Role |
|---|---|---|---|---|
| `sample` (docs/samples.md) | `eval/ground_truth/sample.json` | 0-30 s | (200, 560) -> (1080, 560), lower third, near carriageway (same as M4) | easy clip, NFR-1 judged |
| clip 2 (30 fps, faster traffic) | proposed: Pexels 11014949, awaiting the owner's OK | 0-28 s | to choose | measured only (ADR-0009 caveat) |

Clip 2 candidate: Pexels 11014949 (29.97 fps, 28.4 s, free-flowing traffic). The camera drifts slowly (dy -55 px, dx -10 px by the end, measured with phase correlation). That does not affect the error (person and system count the same pixel line on the same frames) or step 1 vs 3, but the line slides ~55 px along the road. Details in docs/samples.md.

### Results
| Clip | Step | Direction | System | Truth | Error | % |
|---|---|---|---|---|---|---|
| sample | 3 | A->B | (held back) | (to count) | | |
| sample | 3 | B->A | (held back) | (to count) | | |
| sample | 3 | total | (held back) | (to count) | | |

NFR-1 verdict: pending.
