# Architecture (v0.1, proposal)

## Big picture
Offline pipeline: video file -> frames -> detect -> track -> count -> annotate -> outputs.

```
 Streamlit UI (app/)            CV core (src/counter/)
 upload, draw line,    ---->    pipeline.run(video, line, classes, frame_step, display_conf, ...)
 pick classes, show             |
 results, download              |-- video_io   read frames, write H.264 video
                                |-- detector   YOLO + tracker -> tracked detections
                                |-- events     majority class, counts, duplicate clues
                                |-- counting   LineCounter (pure logic, no CV libs)
                                |-- annotate   draw boxes, IDs, line, counters
                                `-- export     events -> CSV
```

## Modules
| Module | Responsibility | Input | Output |
|---|---|---|---|
| `types.py` | Plain dataclasses shared by all modules. **ADR-0004 is the reference definition**: `Point(x, y)`, `Line(a, b)`, `TrackedObject(track_id, class_id, class_name, box, confidence)` with `box = (x1, y1, x2, y2)`, `CrossingEvent(frame_index, time_s, track_id, class_name, direction)` with `direction` in `{"A->B", "B->A"}` | | |
| `counting.py` | Emit an event for every genuine crossing, with direction (no library imports) | per frame: list of `TrackedObject` | list of `CrossingEvent` |
| `detector.py` | Run YOLO + ByteTrack on one frame; adapter to `TrackedObject` (only module importing ultralytics) | BGR frame | list of `TrackedObject` |
| `video_io.py` | Read frames (OpenCV, with `step`); write browser-playable H.264 mp4 through imageio-ffmpeg's ffmpeg (ADR-0008) | path | `(frame_index, frame)` / file |
| `events.py` | After the run: majority class per track (ADR-0010), counts from events, possible-duplicate clues (pure Python) | events, class votes, boxes | events, `Counts`, `DuplicatePair`s |
| `annotate.py` | Draw overlay on a copy; applies `display_conf` (only place) | frame, objects, display_conf, line, counts | new frame |
| `export.py` | Events to CSV | events | csv bytes |
| `track_stats.py` | Track length / gap / class-change statistics to spot tracker problems (M3, reused for M5 evaluation; pure Python) | per frame: list of `TrackedObject` | `TrackSummary` per ID, `LengthStats` |
| `pipeline.py` | Wire everything, report progress through a callback (no streamlit) | video path, line, classes, frame_step, display_conf, counter_config | `Result(events, counts, output_video, stats)` |
| `app/streamlit_app.py` | UI only | user actions | calls `pipeline.run` |

## Counting logic (the part to master)
Full spec: `docs/05-counting-algorithm.md`. Decisions: ADR-0003 (event-based with hysteresis and debounce), ADR-0004 (counting consumes plain `TrackedObject`s, only `detector.py` imports ultralytics). Tracking background: `docs/04-tracking-concepts.md`.

## Confidence boundary (MVP)
Three different thresholds exist; only one is the user's:
1. **Tracker input**: `model.track()` keeps its default `conf=0.1`; ByteTrack's own `track_high_thresh`/`track_low_thresh`/`new_track_thresh` decide what becomes a track. We do not touch these from the UI.
2. **Counting input**: `detector.py` passes **every** tracked object that has an ID to `LineCounter`, whatever its confidence. A car whose score drops while it is partly hidden must keep its history, or it loses its side state and the crossing is missed.
3. **Display**: the UI's confidence slider (`display_conf`) is applied only in `annotate.py`, to hide low-score boxes in the output video.
Consequence: a crossing can be counted for a box that is hidden on screen at that moment. The on-screen counter still shows it. This is intended and documented.

## One Detector per video
`Detector.track()` uses `persist=True`, so ByteTrack keeps its state (track IDs, lost tracks) between calls and never resets itself (the reset only runs when `persist` is False). A new `Detector` gets a new model, predictor and tracker. Reusing one `Detector` on a second video would carry old track IDs into it. **`pipeline.run()` must create a new `Detector` (and a new `LineCounter`) for every run.**

## Frame skipping and the output video (M4)
- `frame_step = N` processes source frames 0, N, 2N, ... (ADR-0009). `frame_index` and `time_s` are always the ORIGINAL index and `index / fps`.
- The output video contains only processed frames, written at `fps / N`, so it lasts as long as the source. Copying the skipped frames would show boxes lagging behind the cars.
- Live counts drawn on the video: A->B, B->A and total only. Per-class counts are final only after the run (majority vote, ADR-0010), so they are in `Result.counts`, not in the video.

## Data flow per frame
`frame -> detector.track(frame) -> [TrackedObject] -> line_counter.update(frame_index, time_s, objects) -> [CrossingEvent] -> annotate.draw(...) -> writer`

## Folder layout
```
smart-object-counter/
  CLAUDE.md  README.md  requirements.txt
  src/counter/   (core)
  app/           (streamlit)
  tests/         (pytest; test_counting.py needs no video or model)
  docs/          (requirements, architecture, milestones, adr/)
  data/          (gitignored: sample videos, outputs)
```

## Risks to spike early
1. Browser playback: OpenCV `mp4v` often does not play in browsers; verify H.264 output (ffmpeg/imageio-ffmpeg).
2. Line drawing in Streamlit: verify a click-on-image approach works, fallback is 4 number inputs.
3. CPU speed: measure FPS of YOLO nano at 640 px on the owner's laptop.
