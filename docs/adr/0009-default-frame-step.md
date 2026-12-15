# ADR-0009: Default frame step: every frame (frame_step = 1); was 3 in M4

- Status: accepted, **amended in M5** (2026-12-15): default changed from 3 to 1. The M4 text below is kept as history; the amendment is at the end.
- Date: 2026-12-15

## Context
NFR-2: 30 s of 720p must be processed in <= 3 min on a CPU-only laptop. The sample is 60 fps; the whole pipeline processes ~5 frames per second (M2/M4, docs/06). Processing every frame of 30 s takes ~5.6 min. Skipping frames saves time, but vehicles move further between processed frames, which can make ByteTrack (IoU matching) switch IDs or miss crossings.

## Decision
- `pipeline.run(frame_step=...)` processes source frames 0, N, 2N, ... Skipped frames are only `grab()`bed. `frame_index`/`time_s` stay in original frames.
- Default `frame_step = 3` (`pipeline.DEFAULT_FRAME_STEP`, also the CLI default). **M4 only: changed to 1 in M5, see the amendment below.**
- The output video contains only processed frames, at `fps / step`, so it lasts as long as the source (docs/02).

## Evidence (docs/06, M4; first 20 s of `data/sample.mp4`, same lower-third line)
| Step | Time for 20 s | Extrapolated 30 s | Events | Unique IDs / short / with gaps |
|---|---|---|---|---|
| 1 | 224 s | 336 s (fails NFR-2) | 16 | 131 / 35 / 36 |
| 2 | 118 s | 177 s (98 % of budget) | 16 | 118 / 33 / 26 |
| 3 | 84 s | 126 s (70 % of budget) | 16 | 99 / 27 / 21 |

The 16 events are the same crossings at every step. The track clues do not get worse with a bigger step (caveats in docs/06).

Why 3 and not 2: step 2 meets NFR-2 by only 3 s on this laptop, with a 20 s extrapolation. Another CPU, a longer clip or the Streamlit app running alongside would push it over. Step 3 leaves a 30 % margin and showed no loss in counts or tracking on this clip.

## Alternatives considered
- Step 2: smallest step that passes on paper, but no margin.
- Smaller `imgsz` (e.g. 480) instead of skipping: faster detection but smaller far vehicles; not measured, would need its own run.
- ONNX/OpenVINO export: likely faster on CPU, new dependency and export step; later, if needed.
- Step chosen from the video's fps (e.g. aim for 20 processed fps): fairer across 30/60 fps videos. Possible later; today we only have one measured clip.

## Trade-offs and consequences
- Counting parameters count processed frames: `confirm_frames` 2 = 0.1 s and `forget_after_frames` 60 = 3 s at step 3 / 60 fps. ByteTrack's `track_buffer` 30 = 1.5 s. `check_forget_after()` still holds (both in processed frames).
- On a 30 fps video, step 3 = 10 processed fps: vehicles move twice as far per processed frame as in this test. Measure on fast traffic and on 30 fps clips in M5; lower the step if crossings are missed.
- The output video is choppier (20 fps for a 60 fps source); fine for checking counts.

## Amendment (M5, 2026-12-15): default changed to 1
**Decision:** `DEFAULT_FRAME_STEP = 1` (every frame). `frame_step` stays a parameter of `pipeline.run()` and `--step` in the scripts, so a user can still choose 2 or 3 for speed.

**Why** (docs/06, M5):
- **Step 3 loses fast vehicles.** On the 29.97 fps clip `highway`, step 1 matched the hand count 8/8 (every 10 s window). Step 3 found 7/8: it missed a dark van at 24.46 s. The van moves ~100 px between processed frames at step 3, the tracker output it in only one processed frame, so the counter never saw it on both sides of the line. This is the risk the M4 text above named ("lower the step if crossings are missed").
- **Step 1 now meets NFR-2.** The same commands now run ~4.5x faster than in M4. Measured: 20 s of `sample` at step 1 in 53.8 s (22.3 processed FPS) -> ~81 s for 30 s, 45 % of the 180 s budget; `highway` 28 s at step 1 in 39 s. Step 1 on `sample`, 30 s: 77 s (23.2 processed FPS, 43 % of the budget), counts 25 vs hand count 25, NFR-1 PASS.

**Trade-offs and what to watch:**
- **The speed gain has no known cause** (docs/06 "Speed re-check"). Under the M4 conditions (~5 FPS) step 1 took 224 s for 20 s and would **fail NFR-2** (~336 s for 30 s). If the slow condition comes back, step 1 fails NFR-2 and the user must pick step 2 or 3. Every new speed number should note AC/battery, power profile and system load.
- Counting parameters count processed frames, so at step 1 on a 60 fps video they cover less time: `confirm_frames` 2 = 33 ms, `forget_after_frames` 60 = 1 s, ByteTrack `track_buffer` 30 = 0.5 s. `check_forget_after()` still holds (60 > 30). M4 showed the same 16 events at steps 1, 2 and 3 on `sample`, so the shorter times did not change counts there.
- The output video is now as smooth as the source (all frames), and bigger.
- Later option (not done): choose the step from the video's fps (e.g. aim for ~20-30 processed fps).
