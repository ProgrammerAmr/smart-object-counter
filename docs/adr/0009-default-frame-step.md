# ADR-0009: Process every 3rd frame by default (frame_step = 3)

- Status: accepted (M4, 2026-12-15)
- Date: 2026-12-15

## Context
NFR-2: 30 s of 720p must be processed in <= 3 min on a CPU-only laptop. The sample is 60 fps; the whole pipeline processes ~5 frames per second (M2/M4, docs/06). Processing every frame of 30 s takes ~5.6 min. Skipping frames saves time, but vehicles move further between processed frames, which can make ByteTrack (IoU matching) switch IDs or miss crossings.

## Decision
- `pipeline.run(frame_step=...)` processes source frames 0, N, 2N, ... Skipped frames are only `grab()`bed. `frame_index`/`time_s` stay in original frames.
- Default `frame_step = 3` (`pipeline.DEFAULT_FRAME_STEP`, also the CLI default).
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

## Note (M5, 2026-12-15): two findings against this decision
- **Speed:** the same commands now run about 4.5x faster than in M4 (cause unknown; not battery alone, docs/06 "Speed re-check"). Today step 1 would take ~81 s for 30 s of video and pass NFR-2 easily.
- **Fast traffic:** on the 29.97 fps clip `highway`, step 3 missed 1 of the 8 hand-counted crossings, while step 1 found all 8 (docs/06, M5): the tracker lost a fast van between processed frames.
The decision is **not** changed here: the default stays 3 until the owner reviews these numbers.
