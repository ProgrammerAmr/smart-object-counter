# Benchmarks

## Final summary (M7, 2026-12-15)

Everything below this summary is the history, kept as it was measured. All numbers: one laptop, Intel Xeon E-2176M (6 cores / 12 threads), 30 GB RAM, no GPU, Ubuntu, Python 3.12.3, torch 2.15.0+cpu, ultralytics 8.4.237, `yolo26n.pt` at imgsz 640, ByteTrack defaults, `CounterConfig()` defaults. Not measured on any other machine.

### Which clip is used for what (be honest about this)
| Clip | Role | What that means |
|---|---|---|
| `sample` (Pexels 2103099, 720p, 60 fps, slow dense traffic) | NFR-1 clip, also used during development (M2-M6) | Not unseen data: the line position and the design were tuned while looking at it |
| `highway` (Pexels 11014949, 1080p, 29.97 fps, fast traffic) | Validation: the default `frame_step` was **chosen** on it (M5) | Also not unseen data |
| held-out test clip | **none** | Planned in M6.5, cancelled. **How well the counter works on new videos is not measured.** |

### NFR-1: count error (hand count, blind, by the owner, 2026-12-15)
| Clip | Seconds | Step | System (A->B / B->A) | Truth | Total error | NFR-1 (<= 10 % on the easy clip) |
|---|---|---|---|---|---|---|
| sample | 0-30 | 1 (default) | 0 / 25 | 0 / 25 | 0 (0.0 %) | **pass**, but window errors -2 / -1 / +3 cancel out |
| sample | 0-30 | 3 | 0 / 25 | 0 / 25 | 0 (0.0 %) | pass, same window errors |
| highway | 0-28 | 1 (default) | 8 / 0 | 8 / 0 | 0 (0.0 %) | not judged (measured only); every window matches |
| highway | 0-28 | 3 | 7 / 0 | 8 / 0 | -1 (12.5 %) | not judged; misses a fast van at 24.46 s |

The 0 % on `sample` is luck from cancelling errors: per 10 s window at least 4 of 25 events are wrong (2 missed, 2 extra; one extra confirmed as a duplicate box on a van). Small samples: one vehicle = 4 % on `sample`, 12.5 % on `highway`.

### NFR-2: speed (30 s of 720p in <= 180 s)
Time = the whole `pipeline.run()` call (model load, warm-up, decoding, detection, tracking, counting, drawing, H.264 writing).

| Clip, length | Step | Condition | Time | Processed FPS | NFR-2 |
|---|---|---|---|---|---|
| sample, 30 s | 1 | M5, 2026-12-15, power state not recorded (measured, not extrapolated) | 77 s | 23.2 | **pass** (43 % of budget) |
| sample, 30 s | 3 | M5 blind run, 2026-12-15, started on battery | 26.3 s | 22.8 | pass |
| sample, 20 s | 1 / 2 / 3 | M5 re-check, AC | 53.8 / 30.3 / 17.9 s | 22.3 / 19.8 / 22.4 | pass (~81 / 45 / 27 s for 30 s, extrapolated) |
| sample, 20 s | 1 / 2 / 3 | M4, 2026-12-15 night (laptop on battery the whole period) | 224.1 / 118.0 / 83.7 s | 5.35 / 5.09 / 4.78 | step 1 **fails** (~336 s for 30 s), steps 2-3 pass (extrapolated) |
| highway, 28 s (1080p) | 1 | M5, power state not recorded | 39 s | - | not judged (1080p, not 720p) |
| sample, 30 s, twice | 1 | M7 check: `pytest -m slow` (Streamlit + API end-to-end), 2026-12-15 08:20, AC, `platform_profile` balanced, load average ~8.7 (other work running) | 159.7 s for both tests | - | consistent with ~80 s per run |
| sample, 30 s | 1 | M7 README quick start through the API (curl), 2026-12-15 ~08:40, AC (checked at 08:22), other work running | ~81 s (poll every 5 s) | - | pass; counts 0 / 25 |
| sample, 20 s | 1 | M7 README quick start, `run_pipeline.py`, same session | 52.4 s | 22.91 | pass (~79 s for 30 s, extrapolated); 16 events, same as M4 |

**Speed varies ~4.5x between M2-M4 and M5, and the cause is unknown.** Battery alone does not explain it (an M5 run that started on battery was fast). Power profile, CPU temperature and system load were not recorded at M2-M4. If the slow condition comes back, step 1 fails NFR-2 and the user should choose step 2 or 3.

### Known issues (details in docs/07)
- **Duplicate boxes:** the detector sometimes puts two strongly overlapping boxes (often `car` + `truck`) on one vehicle; both get track IDs and both can be counted. Confirmed once on `sample` (van at 29.05 / 29.20 s). The app lists such pairs as "possible duplicates" (a clue, not a fix).
- **Fast vehicles at step > 1:** at step 3 on 30 fps traffic a vehicle can move ~half its height between processed frames; the tracker loses it and the crossing is missed (`highway`, 24.46 s). That is why the default is step 1.
- **ID switches near the line** can lose a count (docs/05 §5a, example 3a). In M3 they were seen only in the far, dense top region.
- **Speed variance, cause unknown** (above).

## History

### M2: detector + tracker speed on CPU (2026-12-15)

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

### What this means for M4: frame skipping is likely needed
- The source is 60 fps; we process ~7 fps. That is about **8x slower than real time**.
- Full 60 s clip, every frame: 3600 frames / 7.2 FPS ≈ **8.3 minutes**, plus decoding, drawing and H.264 writing.
- Processing every 3rd frame (20 fps effective) would take ≈ 2.8 minutes. Cars move further between processed frames, which makes tracking harder; check ID stability (M3) before choosing the step.
- Frame skipping is already safe for counting: `confirm_frames` and `forget_after_frames` count processed frames (docs/05). But ByteTrack's `track_buffer` (30 calls) then covers more real time: 0.5 s at step 1, 1.5 s at step 3 (60 fps source).
- Other levers if needed: smaller `imgsz` (e.g. 480), fewer torch threads competing with video encoding, ONNX/OpenVINO export (needs a new ADR).

### M3: visual tracking check (2026-12-15)

Command (one run per tracker config, every frame processed, no frame skipping):
```bash
python scripts/check_tracking.py data/sample.mp4 --seconds 20
python scripts/check_tracking.py data/sample.mp4 --seconds 20 --tracker configs/bytetrack_buffer60.yaml
```
Videos are written to `data/outputs/` (gitignored, mp4v: open with VLC/mpv, not a browser). Do not publish frames from them: number plates are readable (docs/samples.md).

#### Track statistics (first 20 s = 1200 frames, `yolo26n.pt`, imgsz 640)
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

#### What to look for while watching
Watch at 0.25–0.5x speed. Jump first to the short tracks listed above (the frame number and time are stamped bottom-left of every frame). Watch both videos for the same moments.
1. **ID change on the same car**: the number on a car changes while it is clearly the same car.
2. **Swap between close cars**: two neighbours exchange IDs (often when boxes overlap or a car changes lane).
3. **Lost under occlusion**: a car hidden behind a truck comes back with a NEW id (same id = good).
4. **Boxes on non-vehicles**: signs, shadows, road marks; a box on only part of a car; one box over two cars.
5. **Class flicker**: the same id changes label (car <-> truck). Matters for per-class counts.
6. **Where it fails**: far/small cars (top of the image) vs near cars. This tells us where to put the counting line in M4.

#### Owner's findings (visual check, 2026-12-15)
Watched by: Amr (owner).

| Time (s) | IDs | Vehicle | Problem type (list above) | Where / notes |
|---|---|---|---|---|
| ~0.55 | #9 -> #62 | van | 1 (ID change) + 5 (class flicker bus <-> truck) | far region (top of the image), dense traffic |
| not noted | #13 -> #71 | car | 1 (ID change) | same far, dense region |

All ID switches seen were in the far, dense top region, where vehicles are small and close together.

**Conclusion: keep the ByteTrack defaults (`track_buffer` 30).** Consequence for M4: draw the counting line in the lower third of the frame, where vehicles are big and separated.

Note added during M4 (not part of the owner's observations): the M3 numbers agree with this conclusion. `track_buffer` 60 left the same 35 short tracks, so a longer buffer would not fix switches among small, crowded far vehicles. Class flicker (type 5) is handled in M4 by a majority vote of the class over each track's life (ADR-0010).

### M4: frame step, whole pipeline (2026-12-15)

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

**Decision: default `frame_step = 3`** (changed to 1 in M5, ADR-0009).

### M5: accuracy against a hand count (2026-12-15)

Hand counts by Amr (owner), blind (ADR-0012), per direction and per 10 s window, dated 2026-12-15, no unclear times noted. The system's numbers were not shown before the counts were saved. History: the first `highway.json` held a copy of the `sample` counts (A->B 0, B->A 25); the owner recounted it with windows, and the table below uses the recount.

Method (ADR-0012, guide in `eval/README.md`):
```bash
python scripts/render_line_only.py eval/ground_truth/sample.json   # video with line + arrow + timestamp only
# ... count by hand, fill in eval/ground_truth/sample.json ...
python scripts/evaluate.py eval/ground_truth/sample.json            # default frame_step 1 (ADR-0009)
```
- error = system - truth (`+` extra, `-` missed); % = |error| / truth; NFR-1 = total error <= 10 % on the easy clip.
- Same machine and model as M2-M4; classes car, motorcycle, bus, truck; ByteTrack defaults; `CounterConfig()` defaults (counting logic unchanged in M5).

#### Clips
| Clip | Ground truth | Seconds | Line | Role |
|---|---|---|---|---|
| `sample` (docs/samples.md) | `eval/ground_truth/sample.json` | 0-30 s | (200, 560) -> (1080, 560), lower third, near carriageway (same as M4) | easy clip, NFR-1 judged |
| `highway` (Pexels 11014949, docs/samples.md) | `eval/ground_truth/highway.json` | 0-28 s | (340, 720) -> (340, 1075): vertical, **near carriageway only** | measured only, steps 1 and 3 (ADR-0009 caveat) |

**Is clip 2's traffic really faster?** Yes. Command: `python scripts/measure_motion.py <video> --seconds 10` (tracker only, every frame, no line, no counting). Speed of each track = straight-line distance of its bottom-center point from its first to its last sighting / time; tracks seen for < 1 s are ignored. "Box heights" = that speed divided by the track's mean box height (what matters for ByteTrack's IoU matching, and fair between 720p and 1080p).

| First 10 s | Tracks measured | px / s (median / p75 / p90) | box heights / s (median / p75 / p90) | box heights per processed frame at step 3 (median) |
|---|---|---|---|---|
| `sample` (60 fps) | 39 of 65 IDs | 30 / 40 / 46 | 0.34 / 0.44 / 0.57 | 0.017 |
| `highway` (29.97 fps) | 9 of 67 IDs | 353 / 390 / 412 | 5.30 / 8.01 / 8.04 | **0.531** |

At step 3, a typical vehicle in `highway` moves about half its own height between two processed frames; in `sample` under 2 %. So `highway` does test the ADR-0009 caveat. Caveat: only 9 of 67 tracks lasted >= 1 s (fast vehicles cross the view quickly; trees hide parts of the road), so its numbers rest on few tracks. The camera tilt (about 2 px/s, docs/samples.md) is negligible next to 353 px/s.

**Why only the near carriageway:** the camera tilts about 55 px up over the clip, so every road slides 55 px in the image. A line end must stay in an empty area the whole time. The grass median between the two main carriageways is about 85 px tall, so A=(340, 720) stays in it; B is below the near road's edge. The far side has only a narrow rail (~20 px) next to a side road: a line end there would cover part of the side road, or miss a lane, for part of the clip. Trade-off: the near carriageway has light traffic, so expect few events.

#### Speed re-check: M2-M4 ran on battery (2026-12-15; battery alone does not explain the gap, see below)
The blind M5 run on `sample` reported **22.78 processed FPS** (600 frames in 26.3 s, step 3). M4 had reported **4.78** for the same clip and step. Same formula in both: `processing_fps = frames_processed / elapsed_s`, where `elapsed_s` is the whole `pipeline.run()` call (model load, warm-up, decoding, tracking, counting, drawing, H.264 writing), timed with `time.perf_counter()`.

It is **not** a reporting difference and **not** a change in what runs:
- No commit has touched `pipeline.py`, `detector.py` or `video_io.py` since M4 (`git log`). Same versions: torch 2.15.0+cpu, ultralytics 8.4.237.
- Same work: the exact M4 command (`--seconds 20 --step 3`) again processes **400 frames** (source frames 0, 3, ..., 1197), same 4 classes, same model, imgsz 640.
- The M2 detector-only benchmark (`run_detector.py --frames 100`, which uses no M4 code at all) is faster by the same factor.

| Measurement (same command) | Then | Now (on AC) |
|---|---|---|
| M2: `detector.track()` per frame, frames 1-99 | 136-141 ms = 7.1-7.3 FPS | 30.6 ms = 32.7 FPS |
| M2: warm-up (first frame) | 5.2-5.6 s | 1.08 s |
| M4 step 1, 20 s: 1200 frames | 224.1 s = 5.35 FPS | 53.8 s = 22.30 FPS |
| M4 step 2, 20 s: 600 frames | 118.0 s = 5.09 FPS | 30.3 s = 19.82 FPS |
| M4 step 3, 20 s: 400 frames | 83.7 s = 4.78 FPS | 17.9 s = 22.36 FPS (`/usr/bin/time`: 774 % CPU) |

**Cause: unknown.** First guess was the power state: upower's history shows the laptop on battery from 19:39 (Dec 14) to 03:21 (Dec 15), which covers M2-M4. **But the guess is contradicted:** the M5 evaluation of `sample` (04:44) started on battery (AC read 0, upower "discharging" from 04:32), at about the same charge as during M2/M3 (~61-63 %), and still ran at **22.81 processed FPS**. So battery alone does not explain it. Not recorded at M2-M4 time, so not checkable now: power profile, CPU temperature / throttling, other heavy programs running. From now on every speed number should note AC/battery, `platform_profile`, and system load.

Consequences (no change made; decision for the owner):
- **NFR-2 today**, extrapolated as in M4 (1800 / step / FPS): step 1 = 81 s, step 2 = 45 s, step 3 = 27 s, all far below 180 s. Under the M4 conditions only steps 2 and 3 passed.
- **ADR-0009** chose step 3 partly because step 1 failed NFR-2. That held under the M4 conditions, not today's. After M5 the default is 1 (ADR-0009 amendment).

#### Results
Commands: `python scripts/evaluate.py eval/ground_truth/<clip>.json --step N`. error = system - truth (`+` extra, `-` missed).

| Clip | Step | Direction | System | Truth | Error | % |
|---|---|---|---|---|---|---|
| sample | 3 | A->B | 0 | 0 | 0 | n/a |
| sample | 3 | B->A | 25 | 25 | 0 | 0.0 % |
| sample | 3 | **total** | **25** | **25** | **0** | **0.0 %** |
| sample | 1 (new default) | A->B | 0 | 0 | 0 | n/a |
| sample | 1 (new default) | B->A | 25 | 25 | 0 | 0.0 % |
| sample | 1 (new default) | **total** | **25** | **25** | **0** | **0.0 %** |
| highway | 1 | A->B | 8 | 8 | 0 | 0.0 % |
| highway | 1 | B->A | 0 | 0 | 0 | n/a |
| highway | 1 | total | 8 | 8 | 0 | 0.0 % |
| highway | 3 | A->B | 7 | 8 | -1 | 12.5 % |
| highway | 3 | B->A | 0 | 0 | 0 | n/a |
| highway | 3 | total | 7 | 8 | -1 | 12.5 % |

Per 10 s window (only the direction with traffic; the other is 0 vs 0 everywhere):

| Clip | Step | Window | System | Truth | Error |
|---|---|---|---|---|---|
| sample | 3 | B->A 0-10 s | 8 | 10 | -2 |
| sample | 3 | B->A 10-20 s | 8 | 9 | -1 |
| sample | 3 | B->A 20-30 s | 9 | 6 | +3 |
| sample | 1 | B->A 0-10 / 10-20 / 20-30 s | 8 / 8 / 9 | 10 / 9 / 6 | -2 / -1 / +3 |
| highway | 1 | A->B 0-10 / 10-20 / 20-28 s | 2 / 4 / 2 | 2 / 4 / 2 | 0 / 0 / 0 |
| highway | 3 | A->B 0-10 / 10-20 / 20-28 s | 2 / 4 / 1 | 2 / 4 / 2 | 0 / 0 / -1 |

**NFR-1 (total error <= 10 % on `sample`): PASS** (0.0 %) at step 3 and at the new default step 1, with the known issue below.

Step 1 on `sample` (run after the default change): 1800 frames in 77 s (23.23 processed FPS), so NFR-2 is met (43 % of 180 s). Same 25 events as step 3, each 0.02-0.07 s earlier (no wait for the next processed frame); the van double count appears again (28.98 / 29.10 s, IoU 0.81).

##### `sample`: the 0 % total hides errors that cancel out
- **The windows disagree: -2, -1, +3.** The total is 0 only because misses early and extras late cancel out (the ADR-0012 limit that windows were added for).
- Only one event is near a window edge (20.45 s, < 0.5 s from 20 s). Even if it really belongs to 10-20 s, the windows stay -2 / 0 / +2. So, if the window counts are right, the system **missed at least 2 vehicles in 0-10 s** and has **at least 2 extra events in 20-30 s**.
- **1 of the extras is verified:** the white van ("DRAINAGE DIVISION") is counted twice, as `truck #539` at 29.05 s and `truck #450` at 29.20 s (`evaluate.py` listed it as a possible duplicate: IoU 0.90, 0.15 s apart). Two boxes sat on the van, both stretched down over the car in front (#438), so both box bottoms reached the line. The van's real wheels cross the line between 29.2 and 29.4 s: one real crossing, counted twice. Same problem type as M3 ("second truck box on a vehicle").
- The other errors are **not located yet**: the hand count has no timestamps per vehicle. Close event pairs that `evaluate.py` did not flag (2.10/2.15 s, 14.60/14.65 s, 20.45/20.50 s) may be two vehicles side by side or more doubles; they need a frame-by-frame check.
- **What this means for NFR-1:** NFR-1 is defined on the total count, so it passes (0.0 %). Counted per vehicle, the windows show at least 4 wrong events in 25 (2 missed + 2 extra, 16 %), up to 6 (24 %) if the 20.45 s event is in the right window. The 0 % is luck from cancelling errors, not proof of a 0 % error rate.
- **Known issue (future work, not M5 scope; not investigated further):**
  - Per-window errors on `sample`: -2 / -1 / +3 (same at steps 1 and 3).
  - Confirmed: the van double count at 29.05 / 29.20 s (step 3; 28.98 / 29.10 s at step 1).
  - Unchecked suspects: three close event pairs, 2.10 / 2.15 s, 14.60 / 14.65 s, 20.45 / 20.50 s (step 3 times).
  - Likely cause: **duplicate boxes** on one vehicle, as in M3 ("second truck box on a vehicle"): the detector sometimes outputs two strongly overlapping boxes on one vehicle (often with different classes, e.g. `car` and `truck`), the tracker gives them two IDs, and both can cross the line.
  - Candidate fix: **class-agnostic dedup in the detector adapter** (`detector.py`): drop the lower-confidence box when two boxes of any class overlap strongly (e.g. IoU > 0.7), before counting. Must be re-measured with this evaluation (windows) after the change; the 2 missed vehicles in 0-10 s are not explained by it.
- M4 continuity: the first 20 s give the same 16 events as in M4.

##### `highway`: system and recount agree at step 1
- The first ground truth (a copy of `sample`: B->A 25) did not fit this road: near-road traffic moves left to right (= A->B), and it is light. The owner recounted: A->B 8, B->A 0, windows 2 / 4 / 2.
- **Step 1: 8 vs 8, every window matches.** This also means the 8 step-1 events below are the real crossings.
- **Step 3: 7 vs 8 (-1, 12.5 %),** in 20-28 s: the dark van at 24.46 s (traced below).
- Small sample: 8 vehicles on one carriageway. One error = 12.5 %, so these % values move a lot with each vehicle.

##### Step 1 vs step 3 on `highway` (system vs itself; valid without the ground truth)
| Step 1 event (s) | 3.64 | 6.51 | 11.11 | 11.41 | 14.05 | 19.25 | **24.46** | 26.63 |
|---|---|---|---|---|---|---|---|---|
| Step 3 event (s) | 3.70 | 6.61 | 11.21 | 11.51 | 14.11 | 19.32 | **none** | 26.73 |

**Step 3 misses 1 of the 8 crossings that step 1 finds** (12.5 %). The other 7 match within 0.1 s (step 3 confirms a processed frame later).

Why (traced with the detector/tracker on frames 711-747): a dark van on the near road.
- Step 1: one track (#1039) on every frame from 720 to 744; its bottom-center goes x = 53 -> 645 and crosses x = 340 between frames 726 and 729.
- Step 3: the same van is output **only in frame 726** (track #879, confidence 0.81) and in no other processed frame. The van moves ~100 px between processed frames (0.53 box heights at step 3, measured above), so the tracker never builds a lasting track, and the counter never gets two positions on both sides of the line.
- This is the ADR-0009 caveat: on fast traffic at ~30 fps, step 3 can lose crossings. **Owner's decision after M5: default changed to step 1** (ADR-0009 amendment); `frame_step` stays configurable.
