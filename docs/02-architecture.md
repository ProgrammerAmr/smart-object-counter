# Architecture (v0.1, proposal)

## Big picture
Offline pipeline: video file -> frames -> detect -> track -> count -> annotate -> outputs.

```
 Streamlit UI (app/)            CV core (src/counter/)
 upload, draw line,    ---->    pipeline.run(video, line, classes, conf)
 pick classes, show             |
 results, download              |-- video_io   read frames, write H.264 video
                                |-- detector   YOLO + tracker -> tracked detections
                                |-- counting   LineCounter (pure logic, no CV libs)
                                |-- annotate   draw boxes, IDs, line, counters
                                `-- export     events -> CSV
```

## Modules
| Module | Responsibility | Input | Output |
|---|---|---|---|
| `types.py` | Small dataclasses: `Point`, `Line`, `TrackedObject(track_id, cls, box, center)`, `CrossingEvent(frame, time_s, track_id, cls, direction)` | | |
| `counting.py` | Emit an event for every genuine crossing, with direction (no library imports) | per frame: list of `TrackedObject` | list of `CrossingEvent` |
| `detector.py` | Run YOLO + ByteTrack on one frame; adapter to `TrackedObject` (only module importing ultralytics) | BGR frame | list of `TrackedObject` |
| `video_io.py` | Read frames and fps; write browser-playable mp4 | path | frames / file |
| `annotate.py` | Draw overlay | frame, objects, line, counts | frame |
| `export.py` | Events to CSV | events | csv bytes |
| `pipeline.py` | Wire everything, report progress | video path + settings | `Result(events, counts, output_video, fps_stats)` |
| `app/streamlit_app.py` | UI only | user actions | calls `pipeline.run` |

## Counting logic (the part to master)
Full spec: `docs/05-counting-algorithm.md`. Decisions: ADR-0003 (event-based with hysteresis and debounce), ADR-0004 (counting consumes plain `TrackedObject`s, only `detector.py` imports ultralytics). Tracking background: `docs/04-tracking-concepts.md`.

## Data flow per frame
`frame -> detector.track(frame) -> [TrackedObject] -> counting.update(frame_idx, objects) -> [CrossingEvent] -> annotate.draw(...) -> writer`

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
