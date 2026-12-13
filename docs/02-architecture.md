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
| `counting.py` | Decide if a track crossed the line, once, with direction | per frame: list of `TrackedObject` | list of `CrossingEvent` |
| `detector.py` | Run YOLO + ByteTrack on one frame | BGR frame | list of `TrackedObject` |
| `video_io.py` | Read frames and fps; write browser-playable mp4 | path | frames / file |
| `annotate.py` | Draw overlay | frame, objects, line, counts | frame |
| `export.py` | Events to CSV | events | csv bytes |
| `pipeline.py` | Wire everything, report progress | video path + settings | `Result(events, counts, output_video, fps_stats)` |
| `app/streamlit_app.py` | UI only | user actions | calls `pipeline.run` |

## Counting logic (the part to master)
1. For each track, remember its previous center point.
2. Each frame compute `side(p) = sign(cross(b - a, p - a))` relative to the line a->b.
3. If side flips between previous and current point, and the movement segment actually intersects the line segment (not just its infinite extension), a crossing happened. Sign of the flip gives direction (in/out).
4. Store `(track_id)` in a "already counted" set so jitter near the line does not count twice. (Decision to revisit: allow re-count after N frames away?)
5. Points exactly on the line (side == 0) are treated as "no change" to avoid false flips.

Known weaknesses to test and document: ID switches, occlusion, objects stopping on the line, very low fps videos, two objects crossing in the same frame (handled, each has its own track).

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
