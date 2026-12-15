# Module guide (for the team)

One section per file. For each: what it is responsible for, what goes in and out, the functions to know, the library calls that matter, the design decisions (with the ADR), how it is tested, and 2-3 likely exam questions with short answers.

Big picture first: docs/02 (diagrams). Counting rules in depth: docs/05. Words you don't know: glossary in docs/08.

Dependency direction: `app/`, `api/`, `scripts/` -> `src/counter/` (the core). Never the other way. Flutter -> `api/` over HTTP only.

---

## Core: `src/counter/`

### `types.py`: the shared data types
- **Responsibility:** small frozen dataclasses that every module uses: `Point`, `Line`, `TrackedObject`, `CrossingEvent`, plus `Direction`, `Side`, `DIRECTIONS`, `Box`.
- **In / out:** none, just definitions. `box` is `(x1, y1, x2, y2)` in pixels; `direction` is `"A->B"` or `"B->A"`.
- **Library calls:** `dataclasses.dataclass(frozen=True)`, `typing.Literal`.
- **Decisions:** ADR-0004 is the reference. No library types (no numpy, no Ultralytics), so tests can build objects by hand. `frozen=True` = values can't be changed by mistake after creation.
- **Tests:** `tests/test_types.py`.
- **Exam questions:**
  - *Why not pass Ultralytics `Boxes` directly to the counter?* It would tie counting to one library and make every test need a model. Plain types make the counter testable in milliseconds and the tracker swappable (ADR-0004).
  - *Why frozen?* Equal values = equal objects, safe to share between threads (API) and no accidental mutation.

### `constants.py`: shared product rules
- **Responsibility:** the vehicle class table `{2: car, 3: motorcycle, 5: bus, 7: truck}`, `VEHICLE_CLASSES`, allowed upload suffixes, `check_video_name()`.
- **Decisions:** ADR-0016 (M7): one source instead of copies in the app, the API and a script. Flutter keeps its own copy (Dart can't import Python).
- **Tests:** `tests/test_constants.py`.
- **Exam questions:**
  - *Why 2, 3, 5, 7?* Those are the COCO dataset ids of car, motorcycle, bus, truck; the pretrained YOLO model uses COCO ids.
  - *Why is `.mpeg4` allowed?* Streamlit's MP4 uploader lets it through; it is the same container, so both front ends accept it.

### `counting.py`: the line-crossing counter (the heart of the project)
- **Responsibility:** given tracked objects per frame, emit one `CrossingEvent` per genuine crossing of the segment A-B, with direction, and none for jitter.
- **In / out:** `LineCounter(line, config).update(frame_index, time_s, objects) -> list[CrossingEvent]`.
- **Key functions:** `bottom_center(box)` (anchor point), `signed_distance(point, line)` (2D cross product / line length = pixels, sign = side), `zone_of(dist, buffer_px)` (`+`, `-`, `buffer`), `path_crosses_segment(p0, p1, line)` (segment check), `CounterConfig` (buffer_px 10, confirm_frames 2, forget_after_frames 60), `check_forget_after()` (warns if the counter forgets before the tracker).
- **Library calls:** only `math`, `warnings`, `dataclasses`. No third-party imports (a test checks this).
- **Decisions:** ADR-0003 (events, hysteresis band, debounce, segment check), its M1 amendment ("consecutive" = consecutive `update()` calls, so frame skipping works). State per track: confirmed side and point, pending side and count.
- **Tests:** `tests/test_counting.py` (35 functions, 49 cases), one per row of the docs/05 test list. Worked example: docs/05 §5a.
- **Exam questions:**
  - *Why a buffer band and why debounce?* The buffer (hysteresis) stops 1-2 px box jitter near the line from flipping the side. Debounce (2 consecutive calls on the new side) stops a single noisy frame from counting.
  - *Why bottom-center?* It is where the wheels touch the road, the point a person would use; the center of a tall truck crosses too early.
  - *What happens on an ID switch inside the buffer?* The old ID never confirms the new side; the new ID starts with an unknown side, so the crossing is missed (limitation, docs/07).

### `detector.py`: YOLO + ByteTrack adapter
- **Responsibility:** run detection + tracking on one frame and convert the result to `list[TrackedObject]`. The **only** module that imports ultralytics.
- **In / out:** BGR frame (numpy array) -> `list[TrackedObject]`.
- **Key functions:** `Detector(weights, classes, tracker, imgsz)`, `Detector.track(frame)`, `Detector.track_buffer`, `results_to_tracked_objects(result)` (pure adapter).
- **Library calls:** `YOLO(weights)`, `model.track(frame, persist=True, tracker="bytetrack.yaml", classes=..., imgsz=640, verbose=False)`; `boxes.xyxy / cls / conf / id`.
- **Decisions:** ADR-0002 (YOLO nano + ByteTrack defaults, confirmed in M3), ADR-0004 (adapter). No `conf` argument: `track()` then uses 0.1, which ByteTrack's second matching round needs. Boxes without an ID are skipped. One `Detector` per video because `persist=True` keeps tracker state.
- **Tests:** `tests/test_detector.py` (a fake result object, no model); slow end-to-end tests use the real model.
- **Exam questions:**
  - *Why `persist=True`?* We call `track()` frame by frame; without it the tracker could reset and IDs restart every call.
  - *Why can `boxes.id` be None?* When no box in the frame belongs to a confirmed track; the adapter returns `[]`.
  - *Why not filter by the user's confidence here?* Counting must see every tracked object; a partly hidden car with a low score would lose its history (docs/02, Confidence boundary).

### `video_io.py`: reading and writing video
- **Responsibility:** read frames (with frame step), read video info and the first frame, encode a JPEG (for the API), and write a **browser-playable** H.264 MP4.
- **Key functions:** `read_info(path) -> VideoInfo(fps, width, height, frame_count)`, `iter_frames(path, step, max_frames)` yields `(original_index, frame)`, `read_first_frame`, `encode_jpeg`, `H264Writer(path, fps, size)` with `write()` and `close()`.
- **Library calls:** `cv2.VideoCapture` (`read()`, `grab()` for skipped frames), `cv2.imencode`; `imageio_ffmpeg.get_ffmpeg_exe()` + `subprocess.Popen` with flags `-c:v libx264 -pix_fmt yuv420p -movflags +faststart`.
- **Decisions:** ADR-0008: OpenCV's pip build cannot write H.264, and its mp4v output does not play in browsers, so we pipe raw frames to the ffmpeg binary inside imageio-ffmpeg. Odd sizes are padded, never resized. ffmpeg's stderr goes to a temp file so a full pipe can't block it.
- **Tests:** `tests/test_video_io.py` (round trip; `ffmpeg -i` output checked for H.264 and yuv420p; faststart, odd size, step).
- **Exam questions:**
  - *Why does mp4v not play in Chrome?* Browsers support H.264 (yuv420p) in MP4, not MPEG-4 Part 2.
  - *What does `+faststart` do?* Puts the index (moov atom) at the start, so the browser can start playing before the whole file is downloaded.
  - *Why `grab()` for skipped frames?* H.264 frames depend on earlier frames, so they must still be decoded; `grab()` skips the conversion to an array.

### `annotate.py`: drawing the overlay
- **Responsibility:** draw boxes, `class #id` labels, anchor points, the line with A, B and the A->B arrow, and live counts on a **copy** of the frame. Applies `display_conf` (the only place).
- **Key functions:** `draw(frame, objects, display_conf, line, counts)`, `visible_objects`, `direction_arrow(line)`, `color_for_id`, `draw_timestamp`.
- **Library calls:** `cv2.rectangle`, `putText`, `getTextSize`, `circle`, `line`, `arrowedLine`.
- **Decisions:** the arrow is perpendicular to the line and points from side + to side -, so "A->B" = crossing in the arrow's direction. A fixed color palette indexed by track id gives the same color every frame.
- **Tests:** `tests/test_annotate.py`.
- **Exam questions:**
  - *Why is the arrow perpendicular, not along the line?* Vehicles cross the line, so the direction that matters is across it; an arrow along A->B would suggest the wrong thing.
  - *Can a counted car be invisible in the video?* Yes: if its confidence is below `display_conf` it is hidden, but it is still counted.

### `events.py`: after-run processing
- **Responsibility:** majority class per track, counts from events, possible duplicate pairs.
- **Key functions:** `majority_class(votes)` (tie: first seen), `apply_majority_class(events, votes_by_track)`, `count_events(events) -> Counts(by_direction, by_class, total)`, `Counts.overlay()`, `iou(box1, box2)`, `possible_duplicates(event_boxes, max_dt_s=0.5, min_iou=0.5)`.
- **Library calls:** `collections.Counter.most_common` (stable for ties), `dataclasses.replace`.
- **Decisions:** ADR-0010: the class at the crossing frame can flicker (car/truck), so we use the most frequent class over the whole track. Counts are always recomputed from events, never kept as running totals.
- **Tests:** `tests/test_events.py`.
- **Exam questions:**
  - *Why are per-class counts not shown live in the video?* The majority class is only known when the track has ended.
  - *Is a "possible duplicate" a double count?* Not always. It is a clue (two IDs crossing within 0.5 s with overlapping boxes); a person checks the video.

### `export.py`: CSV
- **Responsibility:** events -> CSV text or file (FR-9).
- **Key functions:** `events_to_csv`, `write_csv`, `format_time` (3 decimals). Columns: `frame_index,time_s,track_id,class_name,direction`.
- **Library calls:** `csv.writer` (quoting), `open(..., newline="")`.
- **Tests:** `tests/test_export.py`.
- **Exam question:** *Why `newline=""`?* Without it, Python on Windows would turn the CSV's `\r\n` into `\r\r\n`.

### `evaluation.py`: compare with a hand count
- **Responsibility:** load and validate a ground-truth JSON, compare system events with it per direction, class and 10 s window, NFR-1 verdict.
- **Key functions:** `load_ground_truth`, `compare(events, gt) -> Report`, `system_windows`, `near_window_edge`, `nfr1_passes` (total error <= 10 %).
- **Decisions:** ADR-0012: blind count on a line-only video; count error, not per-vehicle matching; windows reveal errors that cancel in the total.
- **Tests:** `tests/test_evaluation.py`.
- **Exam questions:**
  - *Why count blind?* A person who sees the system's boxes tends to agree with it, so the error would look smaller.
  - *Why can 0 % total error still hide mistakes?* 2 missed + 2 extra = 0 in the total; the 10 s windows show it (-2 / -1 / +3 on `sample`).

### `track_stats.py`: tracker health numbers
- **Responsibility:** per-track summary (length, gaps, class changes, first/last box), length histogram, border check, speed in px/s and box heights/s.
- **Key functions:** `summarize_tracks`, `length_stats`, `touches_border`, `track_motion`.
- **Decisions:** clues, not proof (short tracks can be ID switches or cars entering the frame). It has its own 2-line `_bottom_center` on purpose, so it depends only on `events`/`types`.
- **Tests:** `tests/test_track_stats.py`.
- **Exam question:** *How did you show that `highway` traffic is faster?* `scripts/measure_motion.py`: median 5.3 box heights per second vs 0.34 on `sample` (docs/06 M5).

### `pipeline.py`: wiring it all together
- **Responsibility:** the one function every front end calls: `run(video_path, line, classes, frame_step, display_conf, counter_config, progress, *, output_path, weights, max_seconds, detector_factory) -> Result`.
- **Flow:** `read_info` -> `check_line` (before loading the model) -> new `Detector` + new `LineCounter` -> per frame: track, update, collect votes, draw, write -> after the loop: majority class, counts, duplicates, track stats.
- **Key names:** `DEFAULT_FRAME_STEP = 1`, `DEFAULT_WEIGHTS = data/models/yolo26n.pt`, `check_line`, `DetectorLike` (a `Protocol`, so tests pass a fake detector), `Stats`, `Result`.
- **Decisions:** ADR-0009 (step 1), ADR-0010, "one Detector per run" (docs/02). The progress callback keeps Streamlit out of the core (ADR-0001). The output video has only processed frames at `fps / step`, so it lasts as long as the source.
- **Tests:** `tests/test_pipeline.py` (fake detector + a tiny generated video).
- **Exam questions:**
  - *How does the pipeline report progress without importing Streamlit?* It calls a function it was given (`progress(fraction)`); Streamlit and the API pass their own.
  - *Why `detector_factory`?* Dependency injection: tests pass a fake detector, so they run in seconds without a model.
  - *Why is `check_line` called before the model loads?* A bad line fails in a second, not after a long run.

---

## Streamlit front end: `app/`

### `app/streamlit_app.py`: the page
- **Responsibility:** UI only: upload, first frame with click/typed line and preview, settings form, Run with progress, results (video, metrics, per-class table, duplicate warning, CSV download).
- **Library calls:** `st.file_uploader`, `streamlit_image_coordinates` (click position), `st.number_input`, `st.form`, `st.progress`, `st.video`, `st.download_button(on_click="ignore")`, `st.session_state`, `st.rerun`.
- **Decisions:** ADR-0013. Streamlit reruns the whole script on every action, so the video, the clicks and the results live in `st.session_state`, and the model runs only in the Run branch. The model is **not** cached (`st.cache_resource` would share one tracker between runs and tabs). The number inputs are the source of truth; clicks only fill them.
- **Tests:** `tests/test_streamlit_app.py` (Streamlit `AppTest`, headless; one slow end-to-end test = 0 / 25 on `sample`).
- **Exam questions:**
  - *What is a Streamlit rerun and how do you survive it?* Every widget change runs the script from the top; state that must survive goes in `st.session_state`.
  - *Why does one click not become both A and B?* The component returns its last click on every rerun; we only accept a click with a new `unix_time` (`is_new_click`).

### `app/ui_helpers.py`: testable helpers
- **Responsibility:** pure functions for the page: `display_to_video` (scale per axis, round, clamp), `is_new_click`, `add_click`, `default_line` (lower third, 15-85 % of the width), `save_upload` (content-hash file name), `run_counting` (= `pipeline.run` + CSV in `data/outputs/ui/`), `class_rows`, `ProgressMeter` (FPS from the progress calls).
- **Decisions:** no streamlit import (a test checks it), so all logic is unit-testable.
- **Tests:** `tests/test_ui_helpers.py`.
- **Exam question:** *Why name uploads by a hash of the content?* The same video always gets the same path (no rewrite on rerun) and user file names never reach the disk.

---

## HTTP API: `api/` (v2)

### `api/jobs.py`: jobs and uploads (no FastAPI here)
- **Responsibility:** `JobManager`: save uploads, keep video and job records in memory, run one job at a time in a background thread; `check_job_input()` (value rules -> 400).
- **Library calls:** `threading.Lock`, `threading.Thread(daemon=True)`, `uuid.uuid4().hex`, `shutil.copyfileobj` (stream the upload to disk), `dataclasses.replace`.
- **Decisions:** ADR-0011, ADR-0014. "Is a job running?" and "add the job" happen inside **one lock**, so two requests at the same moment can't both start. Job records are frozen and replaced, so a reader never sees half an update. `completed` is set only after the CSV is written. Every exception -> `failed` with `error`.
- **Tests:** `tests/test_api.py` (through HTTP, fake detector).
- **Exam questions:**
  - *What is a race condition here and how is it prevented?* Two POSTs could both see "no job running" and both start; the check and the insert are in the same `with self._lock:` block.
  - *Why a thread and not Celery/Redis?* One local user, one job at a time; a thread is enough and easy to explain (ADR-0011).

### `api/main.py`: the HTTP layer
- **Responsibility:** `create_app(data_dir, detector_factory)`: 6 routes, Pydantic request body (`JobIn`), CORS for `http://localhost:8080`, error mapping (ValueError -> 400, unknown id -> 404, busy / not completed -> 409, FastAPI's 422 -> 400).
- **Library calls:** `FastAPI`, `UploadFile`, `HTTPException`, `CORSMiddleware`, `FileResponse` (handles HTTP Range -> 206), `@app.exception_handler(RequestValidationError)`.
- **Decisions:** ADR-0014: order 404 -> 400 -> 409; both POSTs return 201; endpoints are plain `def` (FastAPI runs them in a thread pool; no async, CLAUDE.md rule 6). App factory so tests use a temp folder.
- **Tests:** `tests/test_api.py` (31 fast + 1 slow), `tests/test_architecture.py` (import allow-list).
- **Exam questions:**
  - *What do 201, 400, 404, 409 mean here?* Created; bad input; unknown id; conflict (a job is running, or results asked before `completed`).
  - *Why is CORS needed?* The page (port 8080) and the API (port 8000) are different origins; the browser blocks the call unless the API allows that origin.
  - *How does seeking work?* The browser asks for byte ranges; Starlette's `FileResponse` answers 206 Partial Content.

---

## Flutter Web app: `flutter_app/lib/` (v2)

### `config.dart`
- The API base URL, `http://localhost:8000` by default, overridable with `--dart-define=API_BASE_URL=...`. The only place.

### `models.dart`
- **Responsibility:** JSON -> Dart classes: `VideoInfo`, `JobState` (enum), `Counts`, `JobStatus`; `errorDetail()` reads `{"detail": ...}` as a string or a list; the class table `classNames` (copy of the core's, ADR-0015/0016).
- **Tests:** `models_test.dart`.
- **Exam question:** *Why `(json['width'] as num).toInt()`?* On Web, `60.0` from JSON arrives as a JavaScript number Dart sees as `int`; `as double` would fail.

### `api_client.dart`
- **Responsibility:** the only HTTP code: `uploadVideo` (multipart), `firstFrame`, `startJob`, `getJob`, `videoUrl`, `csvUrl`; checks 201/200 and turns everything else into `ApiException` with a readable message.
- **Library calls:** `package:http` (`Client`, `MultipartRequest`); tests use `MockClient`.
- **Tests:** `api_client_test.dart`.
- **Exam question:** *Why is the `http.Client` passed in?* So tests can pass a `MockClient` and run without a server.

### `line_geometry.dart`
- **Responsibility:** pure geometry: `containRect` (where `BoxFit.contain` draws the image), `displayToVideo` (tap -> video pixels, with scale **and** letterbox offset; null on the bars), `videoToDisplay`, `directionArrow` (same rule as `annotate.direction_arrow`), `defaultLine`, `addTap`, `parseLineInputs` (light check before Start).
- **Tests:** `line_geometry_test.dart` (arrow values computed with the Python function).
- **Exam question:** *Why is a plain multiply wrong?* With `BoxFit.contain` the image is centered with empty bars; you must subtract the bar offset before dividing by the scale.

### `line_painter.dart`, `counts_table.dart`, `video_view.dart`
- `LinePainter` (a `CustomPainter`): draws the line, A, B and the arrow on top of the first frame.
- `CountsTable` (`StatelessWidget`): A->B, B->A, total and per class, like Streamlit. Test: `counts_table_test.dart`.
- `VideoView` (`StatefulWidget`): owns a `VideoPlayerController.networkUrl` (created in `initState`, disposed in `dispose`), play/pause and a seek bar (`VideoProgressIndicator(allowScrubbing: true)`). Tested by hand in the browser (it needs a real `<video>`).
- **Exam question:** *Why must `VideoView` dispose the controller?* Otherwise the browser keeps the `<video>` element and its download alive.

### `counter_screen.dart`: the page
- **Responsibility:** the whole flow: pick file -> upload -> first frame -> taps/typed line -> classes, step, seconds -> Start -> polling -> results.
- **Key ideas:** state in a `StatefulWidget` with `setState` (no Provider/Bloc, ADR-0011). Polling is an `await` loop with a 1 s pause, not `Timer.periodic`, so requests never overlap. It stops on `completed`, `failed`, any error, `!mounted`, or when a new job replaces it. Everything external (API client, file picker, URL opener, video widget, poll interval) is injected so widget tests use fakes.
- **Tests:** `counter_screen_test.dart`.
- **Exam questions:**
  - *What does `mounted` protect against?* Calling `setState` after the page is gone (after an `await`), which throws.
  - *What is a `Future` and why `await`?* A value that arrives later (an HTTP answer); `await` waits for it without blocking the UI.

### `main.dart`
- `runApp(CounterApp())`: a `MaterialApp` with `CounterScreen(api: ApiClient())`. Run with `flutter run -d chrome --web-port 8080`.

---

## Scripts: `scripts/` (CLI, run from the repo root with the venv's python)
| Script | Purpose | Example |
|---|---|---|
| `run_pipeline.py` | Count crossings, write H.264 video (+ CSV) (UC-5) | `run_pipeline.py data/sample.mp4 --line 200,560,1080,560 --seconds 20` |
| `run_detector.py` | M2: detector on N frames, CPU speed | `run_detector.py data/sample.mp4 --frames 100` |
| `check_tracking.py` | M3: tracking video + track statistics | `check_tracking.py data/sample.mp4 --seconds 20` |
| `measure_motion.py` | M5: vehicle speed in a clip | `measure_motion.py data/sample.mp4 --seconds 10` |
| `render_line_only.py` | M5: line-only video for the blind hand count | `render_line_only.py eval/ground_truth/sample.json` |
| `evaluate.py` | M5: system vs hand count, NFR-1 | `evaluate.py eval/ground_truth/sample.json --step 1` |

## Tests: `tests/` and `flutter_app/test/`
- `pytest -m "not slow"`: 278 tests, ~5 s, no model, no real video (fakes and tiny generated videos).
- `pytest -m slow`: 2 end-to-end tests (Streamlit and API) with the real model on `data/sample.mp4`, ~2.5 min; skipped if the clip or weights are missing.
- `tests/test_architecture.py`: import rules (docs/02).
- `flutter analyze` + `flutter test`: 55 Dart tests on the Dart VM (no browser, no server).
