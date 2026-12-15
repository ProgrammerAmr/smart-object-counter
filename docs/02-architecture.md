# Architecture (v1.0, final state after M7)

Offline pipeline: video file -> frames -> detect + track -> count -> annotate -> outputs. One core package (`src/counter/`) does all the work. Two front ends use it: Streamlit (v1) imports it directly; Flutter Web (v2) reaches it through a thin FastAPI adapter. Decisions: ADR-0001 (core separated from the UI), ADR-0011 (two front ends). Module details for the team: docs/04-module-guide.md.

## (a) Components

```mermaid
flowchart LR
    user(["User in a browser"])
    subgraph v1["v1: Streamlit (app/)"]
        st["streamlit_app.py<br/>page, widgets, session_state"]
        uh["ui_helpers.py<br/>pure helpers, run_counting()"]
    end
    subgraph v2["v2: Flutter Web + FastAPI"]
        fl["flutter_app/lib/<br/>Dart, setState, http"]
        api["api/main.py<br/>6 endpoints, CORS, 400/404/409"]
        jobs["api/jobs.py<br/>JobManager: lock + 1 thread"]
    end
    subgraph core["Core: src/counter/ (no UI or web imports)"]
        pipe["pipeline.run()"]
        det["detector.py<br/>YOLO + ByteTrack"]
        cnt["counting.py<br/>LineCounter, pure Python"]
        evt["events.py<br/>majority class, counts, duplicates"]
        ann["annotate.py<br/>draw overlay"]
        vio["video_io.py<br/>read frames, H.264 writer, JPEG"]
        exp["export.py<br/>CSV"]
        evl["evaluation.py<br/>vs hand count"]
    end
    files[("data/<br/>uploads, outputs, jobs, models")]
    scripts["scripts/*.py<br/>CLI, evaluation"]

    user --> st
    user --> fl
    st --> uh --> pipe
    fl -->|HTTP: JSON, MP4, CSV| api --> jobs --> pipe
    scripts --> pipe
    scripts --> evl
    pipe --> det
    pipe --> cnt
    pipe --> evt
    pipe --> ann
    pipe --> vio
    uh --> exp
    jobs --> exp
    vio --> files
    exp --> files
    det -->|weights| files
```

## (b) Data flow for one processed frame

```mermaid
flowchart LR
    f["frame (BGR numpy array)<br/>+ frame_index, time_s"] --> d["Detector.track(frame)<br/>YOLO + ByteTrack, persist=True"]
    d --> o["list of TrackedObject<br/>track_id, class, box, confidence"]
    o --> c["LineCounter.update()<br/>anchor, signed distance, hysteresis, debounce"]
    c --> e["new CrossingEvent(s)<br/>frame_index, time_s, track_id, class, direction"]
    o --> v["class votes per track"]
    e --> a["annotate.draw()<br/>boxes, IDs, line, live counts"]
    o --> a
    a --> w["H264Writer.write()<br/>ffmpeg process"]
    e -.->|after the last frame| m["apply_majority_class()<br/>count_events(), possible_duplicates()"]
    v -.->|after the last frame| m
    m --> r["Result: events, counts, video path, stats"]
    r --> x["export.write_csv()"]
```

Plain text version: `frame -> detector.track(frame) -> [TrackedObject] -> line_counter.update(frame_index, time_s, objects) -> [CrossingEvent] -> annotate.draw(...) -> writer`. After the last frame: majority class per track (ADR-0010) -> counts -> duplicate clues -> CSV.

## (c) Sequence: one Streamlit run (UC-1)

```mermaid
sequenceDiagram
    actor U as User
    participant S as streamlit_app.py
    participant H as ui_helpers
    participant P as pipeline.run
    participant D as Detector
    participant C as LineCounter
    participant W as H264Writer
    U->>S: upload MP4
    S->>H: save_upload(name, bytes)
    S->>S: read_info + read_first_frame, default line
    U->>S: click A, click B (or type numbers)
    S->>S: check_line, draw preview
    U->>S: press Run (form submit)
    S->>H: run_counting(video, line, classes, step, conf, seconds)
    H->>P: run(..., progress=ProgressMeter)
    P->>P: read_info, check_line
    P->>D: new Detector(weights) (one per run)
    loop every processed frame
        P->>D: track(frame)
        D-->>P: TrackedObjects
        P->>C: update(frame_index, time_s, objects)
        C-->>P: CrossingEvents
        P->>W: write(draw(frame, ...))
        P-->>S: progress(fraction) updates bar and FPS
    end
    P->>W: close()
    P-->>H: Result (majority class, counts, stats)
    H->>H: write_csv into data/outputs/ui/
    H-->>S: RunOutput
    S->>S: session_state.results = output
    S-->>U: video, counts, per-class table, CSV button
```

## (d) Sequence: Flutter -> API -> job thread -> polling (UC-2)

```mermaid
sequenceDiagram
    actor U as User
    participant F as Flutter app
    participant A as FastAPI (api/main.py)
    participant J as JobManager
    participant T as Job thread
    participant P as pipeline.run
    U->>F: pick a video file
    F->>A: POST /videos (multipart)
    A->>J: add_video (save, read_info, read_first_frame)
    A-->>F: 201 video_id, width, height, fps
    F->>A: GET /videos/{id}/first-frame
    A-->>F: 200 JPEG
    U->>F: tap A and B, settings, Start
    F->>A: POST /videos/{id}/jobs (line, classes, frame_step, max_seconds)
    A->>A: 404 check, then check_job_input (400)
    A->>J: start_job (409 if one is running)
    J->>T: start thread
    A-->>F: 201 job_id
    T->>P: run(...)
    loop every 1 s until completed or failed
        F->>A: GET /jobs/{id}
        A-->>F: 200 status running, progress
    end
    P-->>T: Result
    T->>T: write_csv, then status completed
    F->>A: GET /jobs/{id}
    A-->>F: 200 status completed, counts
    F->>A: GET /jobs/{id}/video (Range requests)
    A-->>F: 206 parts of output.mp4
    U->>F: Download events CSV
    F->>A: GET /jobs/{id}/events.csv (new tab)
    A-->>F: 200 attachment events.csv
```

## (e) Job states (API)

```mermaid
stateDiagram-v2
    [*] --> running: POST /videos/{id}/jobs (201)
    running --> running: progress callback (0.0 to 1.0)
    running --> completed: run() returned and CSV written
    running --> failed: any exception, error text kept
    completed --> [*]
    failed --> [*]
```

- Only `completed` jobs serve the video and the CSV; `running` or `failed` -> 409.
- A job is never stuck in `running`: the thread catches every exception.
- Not a state: a server restart. All records are lost (they live in memory); old ids give 404.

## Dependency rules and the tests that enforce them

| Rule | Why | Enforced by |
|---|---|---|
| `src/counter/` never imports streamlit, fastapi, starlette, uvicorn | Core reusable by any front end (ADR-0001) | `tests/test_architecture.py::test_core_never_imports_ui_or_web_code` |
| `app/` never imports cv2, ultralytics, torch, torchvision | No CV logic in the UI (ADR-0011) | `test_app_never_imports_cv_libraries` |
| `api/` imports only the stdlib, fastapi, starlette, pydantic and `counter` (allow-list) | Thin adapter, no CV logic (ADR-0011, ADR-0014) | `test_api_imports_only_stdlib_fastapi_and_the_core` |
| Only `detector.py` imports ultralytics | Counting is tracker-agnostic (ADR-0004) | `test_detector.py::test_only_detector_imports_ultralytics` |
| `counting.py` imports only the stdlib and `counter` | Testable without video or model | `test_counting_imports_only_stdlib_and_own_package` |
| `export.py`, `evaluation.py` stdlib + `counter` only | Same | `test_export_imports_only_stdlib_and_counter`, `test_evaluation_imports_only_stdlib_and_counter` |
| `annotate.py`: stdlib, cv2, numpy, `counter` | Drawing only | `test_annotate_imports_only_stdlib_cv2_numpy_and_counter` |
| `ui_helpers.py` never imports streamlit | Unit-testable without Streamlit | `test_ui_helpers_does_not_import_streamlit` |
| Flutter talks to Python only over HTTP | Dart cannot import Python; one contract | By design (no test): `api_client.dart` is the only file with HTTP code (ADR-0015) |

The import tests read the source with `ast`, so a word in a comment is not a false alarm.

## Modules
| Module | Responsibility | Input | Output |
|---|---|---|---|
| `types.py` | Plain dataclasses shared by all modules. **ADR-0004 is the reference definition**: `Point(x, y)`, `Line(a, b)`, `TrackedObject(track_id, class_id, class_name, box, confidence)` with `box = (x1, y1, x2, y2)`, `CrossingEvent(frame_index, time_s, track_id, class_name, direction)` with `direction` in `{"A->B", "B->A"}`; also `DIRECTIONS` and `Box` | | |
| `constants.py` | Shared product rules (ADR-0016): `VEHICLE_CLASS_NAMES` {2 car, 3 motorcycle, 5 bus, 7 truck}, `VEHICLE_CLASSES`, `ALLOWED_VIDEO_SUFFIXES` (.mp4, .mpeg4), `check_video_name()` | file name | ValueError or nothing |
| `counting.py` | Emit an event for every genuine crossing, with direction (no library imports) | per frame: list of `TrackedObject` | list of `CrossingEvent` |
| `detector.py` | Run YOLO + ByteTrack on one frame; adapter to `TrackedObject` (only module importing ultralytics) | BGR frame | list of `TrackedObject` |
| `video_io.py` | Read frames (OpenCV, with `step`); `read_first_frame()` for the UI preview; `encode_jpeg()` for the API's first frame; write browser-playable H.264 mp4 through imageio-ffmpeg's ffmpeg (ADR-0008) | path | `(frame_index, frame)` / file |
| `events.py` | After the run: majority class per track (ADR-0010), counts from events, possible-duplicate clues (pure Python) | events, class votes, boxes | events, `Counts`, `DuplicatePair`s |
| `annotate.py` | Draw overlay on a copy; applies `display_conf` (only place) | frame, objects, display_conf, line, counts | new frame |
| `export.py` | Events to CSV (FR-9; stdlib `csv`) | events | CSV text (`frame_index,time_s,track_id,class_name,direction`, `time_s` with 3 decimals) |
| `evaluation.py` | Load a hand-counted ground truth (JSON), compare it with the events per direction / class / 10 s window, NFR-1 verdict (pure Python, ADR-0012) | events, ground-truth file | `Report` rows (system, truth, signed error, %) |
| `track_stats.py` | Track length / gap / class-change / speed statistics to spot tracker problems (M3, M5; pure Python) | per frame: list of `TrackedObject` | `TrackSummary` per ID, `LengthStats` |
| `pipeline.py` | Wire everything, report progress through a callback (no streamlit); `check_line()` rejects a zero-length line or a point outside the frame before the model loads | video path, line, classes, frame_step, display_conf, counter_config | `Result(events, counts, output_video, stats)` |
| `app/streamlit_app.py` | UI only (ADR-0013): upload, click/typed line with preview, settings form, progress, video, counts, CSV download | user actions | calls the core through `ui_helpers` |
| `app/ui_helpers.py` | Pure helpers of the UI, tested without Streamlit: display -> video pixels, two clicks -> A/B, uploads, `run_counting()` (= `pipeline.run` + CSV into `data/outputs/ui/`), live progress/FPS | clicks, uploaded bytes, settings | `Point`s, file paths, `RunOutput` |
| `api/main.py` (v2) | HTTP adapter for Flutter, no CV logic (ADR-0011, ADR-0014): the 6 endpoints, Pydantic body, CORS, errors -> 400/404/409 | HTTP requests | JSON, JPEG, MP4, CSV |
| `api/jobs.py` (v2) | `JobManager`: uploads + jobs in memory behind one lock, one background thread per job running `pipeline.run` + `export.write_csv`; `check_job_input()` | upload stream, line, classes, frame_step, max_seconds | `VideoRecord`, `Job` |
| `flutter_app/lib/` (v2, ADR-0015) | Flutter Web UI, HTTP only: `api_client.dart` (the only HTTP code), `models.dart` (JSON -> Dart, class table), `line_geometry.dart` (pure: `BoxFit.contain` tap mapping, A->B arrow, light line check), `line_painter.dart`, `counter_screen.dart` (the page, `setState`, polling loop), `video_view.dart` (play + seek), `counts_table.dart`, `config.dart` (base URL), `main.dart` | taps, typed numbers, picked file bytes | HTTP calls to `api/` |

## Counting logic (the part to master)
Full spec and a worked example with numbers: `docs/05-counting-algorithm.md`. Decisions: ADR-0003 (event-based with hysteresis and debounce), ADR-0004 (counting consumes plain `TrackedObject`s, only `detector.py` imports ultralytics). Tracking background: `docs/11-tracking-concepts.md`.

## Confidence boundary
Three different thresholds exist; only one is the user's:
1. **Tracker input**: `model.track()` keeps its default `conf=0.1`; ByteTrack's own `track_high_thresh`/`track_low_thresh`/`new_track_thresh` decide what becomes a track. We do not touch these from the UI.
2. **Counting input**: `detector.py` passes **every** tracked object that has an ID to `LineCounter`, whatever its confidence. A car whose score drops while it is partly hidden must keep its history, or it loses its side state and the crossing is missed.
3. **Display**: the Streamlit confidence slider (`display_conf`) is applied only in `annotate.py`, to hide low-score boxes in the output video. Not exposed in the API (stays 0.0).
Consequence: a crossing can be counted for a box that is hidden on screen at that moment. The on-screen counter still shows it. This is intended and documented.

## One Detector per video
`Detector.track()` uses `persist=True`, so ByteTrack keeps its state (track IDs, lost tracks) between calls and never resets itself (the reset only runs when `persist` is False). A new `Detector` gets a new model, predictor and tracker. Reusing one `Detector` on a second video would carry old track IDs into it. **`pipeline.run()` creates a new `Detector` (and a new `LineCounter`) for every run** (tests `test_new_detector_per_run`, `test_two_jobs_build_two_detectors`). This is also why the Streamlit app does not cache the model (ADR-0013).

## Frame skipping and the output video
- `frame_step = N` processes source frames 0, N, 2N, ... Default **1** (every frame; was 3 in M4, changed in M5, ADR-0009). `frame_index` and `time_s` are always the ORIGINAL index and `index / fps`.
- The output video contains only processed frames, written at `fps / N`, so it lasts as long as the source. Copying the skipped frames would show boxes lagging behind the cars.
- Live counts drawn on the video: A->B, B->A and total only. Per-class counts are final only after the run (majority vote, ADR-0010), so they are in `Result.counts`, not in the video.

## HTTP API for Flutter Web (v2; ADR-0011, ADR-0014)
| Method | Endpoint | Success | Returns |
|---|---|---|---|
| POST | /videos | 201 | `{video_id, width, height, fps}` (from `video_io.read_info`); multipart field `file` |
| GET | /videos/{id}/first-frame | 200 | JPEG |
| POST | /videos/{id}/jobs | 201 | `{job_id}`; body `{line, classes, frame_step, max_seconds}` |
| GET | /jobs/{id} | 200 | `{status, progress}`; + `counts` when `completed`; + `error` when `failed` |
| GET | /jobs/{id}/video | 200 / 206 | H.264 MP4 (ADR-0008), HTTP Range supported |
| GET | /jobs/{id}/events.csv | 200 | CSV in the format of `export.py` (FR-9), as a download |

- Body fields match `pipeline.run()`: `line` = `{"a": {"x", "y"}, "b": {"x", "y"}}` (`Line`/`Point`, floats); `classes` = list of COCO class **ids** (int, default `[2, 3, 5, 7]` = `VEHICLE_CLASSES`); `frame_step` = int >= 1, default 1 (ADR-0009); `max_seconds` = float >= 0, default 0 = whole video. `display_conf` is not exposed (stays 0.0).
- Ids are 32 hex characters (`uuid4`).
- `status`: `running` | `completed` | `failed`. `progress`: fraction 0.0-1.0, the value of `run()`'s progress callback (never 0-100).
- `progress` reaches 1.0 a moment before the job is done (stats and CSV come after it): clients wait for `status == "completed"`.
- `counts` = `Counts`: `{"by_direction": {"A->B": n, "B->A": n}, "by_class": {name: {"A->B": n, "B->A": n}}, "total": n}`. Only when `completed`.
- Errors: **400** invalid input, checked before the job starts (not an `.mp4`/`.mpeg4` name, empty or unreadable video, zero-length line, line outside the frame, empty or unknown classes (only 2, 3, 5, 7), `frame_step < 1`, `max_seconds < 0` or not finite, a body that does not match the schema: FastAPI's 422 is mapped to 400); **404** unknown id; **409** a job is already running, or video/CSV requested before the job is `completed` (also when it `failed`). Order for `POST /videos/{id}/jobs`: 404 -> 400 -> 409. Errors inside the run set `failed` with `error` = `"ExceptionType: message"`, not 400. Body of every error: `{"detail": ...}`.
- Line coordinates are in **original video pixels**. Flutter shows the frame with `BoxFit.contain`, so it maps a tap from display to video pixels with the scale AND the letterbox offset (the empty bars), not a plain multiply.
- CORS: only `http://localhost:8080` (Flutter's dev server, `flutter run -d chrome --web-port 8080`), methods GET and POST.
- Seeking needs HTTP Range (206). Starlette 1.10.0's `FileResponse` answers `Range` with 206 + `Content-Range` (test `test_video_supports_range_requests_for_seeking`), so there is no custom code. The CSV is sent with `Content-Disposition: attachment; filename="events.csv"`.
- One job at a time, records in memory (lost on restart), files never deleted automatically: ADR-0011, ADR-0014.

Example with curl (API running on port 8000; the sample clip, the M5 line, first 30 s; replace `<video_id>` and `<job_id>` with the ids you get back):
```bash
curl -F "file=@data/sample.mp4" http://localhost:8000/videos                   # -> {"video_id": "...", "width": 1280, ...}
curl -o first.jpg http://localhost:8000/videos/<video_id>/first-frame
curl -H "Content-Type: application/json" \
     -d '{"line": {"a": {"x": 200, "y": 560}, "b": {"x": 1080, "y": 560}}, "frame_step": 1, "max_seconds": 30}' \
     http://localhost:8000/videos/<video_id>/jobs                               # -> {"job_id": "..."}
curl http://localhost:8000/jobs/<job_id>                                       # poll until "status": "completed"
curl -o counted.mp4 http://localhost:8000/jobs/<job_id>/video
curl -o events.csv  http://localhost:8000/jobs/<job_id>/events.csv
```
Interactive docs (try every endpoint in the browser): http://localhost:8000/docs

## Ports
| What | Port | Where it is set |
|---|---|---|
| Streamlit | 8501 | Streamlit's default |
| FastAPI (uvicorn) | 8000 | `--port 8000` in the run command; Flutter's default `API_BASE_URL` (`config.dart`) |
| Flutter Web dev server | 8080 | `--web-port 8080`; the only CORS origin (`api/main.py` `ALLOWED_ORIGINS`) |

## Folder layout
```
smart-object-counter/
  README.md  CHANGELOG.md  CLAUDE.md  LICENSE  requirements.txt  pyproject.toml
  src/counter/   core package (pip install -e ., ADR-0005)
  app/           Streamlit UI (v1): streamlit_app.py, ui_helpers.py
  api/           FastAPI adapter (v2): main.py, jobs.py
  flutter_app/   Flutter Web (v2): lib/, test/, web/, pubspec.yaml + pubspec.lock
  scripts/       CLI tools: run_pipeline, run_detector, check_tracking, measure_motion, render_line_only, evaluate
  tests/         pytest (fast tests need no video or model; -m slow runs the real model)
  eval/          ground_truth/*.json (hand counts, numbers only) + counting guide
  configs/       bytetrack_buffer60.yaml (M3 comparison only, not used by the app)
  docs/          00-11, adr/ (ADR-0001..0016 + index)
  data/          gitignored, see below
```

## What lives in `data/` (gitignored, only `data/.gitkeep` is tracked)
| Path | Written by | Contents | Safe to delete? |
|---|---|---|---|
| `data/models/yolo26n.pt` | first run (Ultralytics download) | model weights (~5 MB) | yes, but the next run needs internet |
| `data/sample.mp4`, `data/clip2_download/` | you, by hand (docs/samples.md) | test clips | yes (download again) |
| `data/uploads/` | Streamlit | uploads, named by content hash | yes |
| `data/outputs/ui/` | Streamlit | `counted_<video>_<timestamp>.mp4/.csv` | yes |
| `data/outputs/` (top level) | scripts | `counted_*`, `eval_*`, `lineonly_*`, `tracking_*` videos and CSVs | yes (re-run the script) |
| `data/jobs/uploads/`, `data/jobs/<job_id>/` | API | uploads and job outputs | yes, when the API is stopped (records are lost on restart anyway) |

Nothing deletes these files automatically. Cleanup commands: README ("What lives in `data/` and how to clean it") and docs/09.
