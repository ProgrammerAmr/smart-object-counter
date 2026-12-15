# ADR-0014: FastAPI adapter: job thread, file layout, validation and status codes

- Status: accepted
- Date: 2026-12-15

## Context
M8 builds the HTTP API of docs/02 for the Flutter Web app (M9). ADR-0011 already fixes the big picture: a thin adapter over `pipeline.run()`, one job at a time in one `threading.Thread`, records in memory, files in `data/jobs/`, no DB, queue, Docker or async. A few details were still open:
1. How is the job code split from the HTTP code, and how is "one job at a time" made safe?
2. How are tests run without the model and without the repo's `data/` folder?
3. Which inputs are "invalid" (400), and in which order are 404 / 400 / 409 checked?
4. Does video seeking (HTTP Range) need custom code?
5. Which versions fit into the venv that Streamlit already uses?

## Decision
- **Two modules.** `api/jobs.py` = `JobManager` + `check_job_input`, plain Python (no FastAPI). `api/main.py` = `create_app()`: routes, Pydantic body, CORS, and the mapping of errors to status codes. `api/` is a package (`api/__init__.py`), run from the repo root: `uvicorn api.main:app`.
- **One lock, one check.** All video/job records are in two dicts behind one `threading.Lock`. `start_job` checks "is a job running?" and adds the new job **inside the same lock**, so two requests at the same moment cannot both start a run. Job records are frozen dataclasses, replaced on each change: a request thread never sees a half-updated job.
- **`completed` only after the CSV is written.** The worker calls `pipeline.run()`, then `export.write_csv()`, and only then sets `completed` + `counts`. A client that sees `completed` can always download both files. Any exception sets `failed` with `error = "ExceptionType: message"` (and the traceback goes to the server log).
- **New Detector per job.** The manager passes `detector_factory=None` to `pipeline.run()` in production, so `run()` builds a new `Detector` per job (tracker state, ADR-0013). A test checks one detector per job.
- **App factory for tests.** `create_app(data_dir, detector_factory)`. Tests pass a temp folder and a fake detector. The module-level `app` reads `COUNTER_DATA_DIR` (same env var as the Streamlit app) or uses `<repo>/data`. Folders are created on first use, so importing `api.main` creates nothing.
- **Files and ids.** Uploads in `data/jobs/uploads/<video_id>.mp4`, outputs in `data/jobs/<job_id>/output.mp4` and `events.csv` (ADR-0011 layout). Ids are random `uuid4().hex` (32 hex characters): not guessable from a file name, and the user's file name never reaches the disk. The upload is streamed to disk (`shutil.copyfileobj`), not read into memory. It is then checked with `read_info` + `read_first_frame`; an empty or unreadable file is deleted again (400).
- **Validation (400).** `check_job_input()`: the core's `check_line()` (zero length, point outside the frame), `classes` empty or not in `VEHICLE_CLASSES` = {2, 3, 5, 7} (owner decision: same 4 classes as the Streamlit app and the M5 evaluation), `frame_step < 1`, `max_seconds < 0` or not finite (Python's json accepts `Infinity`). Pydantic checks only the types. FastAPI answers a body that does not match the schema with **422**; one exception handler maps it to **400** (docs/02 promises 400 for every invalid input), with FastAPI's usual `{"detail": [...]}` body.
- **Check order in `POST /videos/{id}/jobs`: 404 -> 400 -> 409.** Unknown video first, then the input, then "a job is already running". A bad request while busy gets 400: the client learns what to fix, not only "try later".
- **`max_seconds`** (body, float, default 0): same meaning as the Streamlit app's "first N seconds" (0 = whole video) -> `pipeline.run(max_seconds=...)`. It reproduces the M5 setup (sample, 30 s) and keeps CPU demos short.
- **Status codes.** Both POSTs answer **201 Created** (a new resource exists). Results of a job that is `running` or `failed` -> 409.
- **HTTP Range: no custom code.** Starlette 1.10.0's `FileResponse` already answers `Range: bytes=...` with 206 and `Content-Range` (and 416 for a bad range). The test `test_video_supports_range_requests_for_seeking` proves it.
- **CORS:** only `http://localhost:8080` (Flutter's fixed dev port, docs/02), methods GET and POST.
- **Pins:** `fastapi==0.168.1`, `httpx==0.29.0` (TestClient), and `uvicorn==0.57.0` / `python-multipart==0.0.34`, the **same** versions Streamlit 1.68.0 had already installed. `pip freeze` before/after: only new packages were added, no existing version changed: fastapi and httpx plus their dependencies `pydantic`, `pydantic_core`, `annotated-types`, `annotated-doc`, `typing-inspection`, `httpcore`, `opentelemetry-api` (a direct dependency of fastapi 0.168.1, the API package only, no exporter). `pip check` clean.

## Alternatives considered
- **Everything in one `main.py`:** shorter, but job logic and HTTP code mixed; the thread and lock rules are easier to read and explain on their own.
- **`BackgroundTasks` of FastAPI:** runs after the response in the same server worker; it has no "one at a time" rule and no state, so we would still need the manager. A plain thread is more explicit.
- **Pydantic `Field(ge=1)` for the value rules:** less code, but the rules would be split between Pydantic and `check_job_input`, and the messages would differ. Pydantic checks types only.
- **Keep FastAPI's 422:** standard for FastAPI clients, but docs/02 and Flutter would then need two "bad input" codes.
- **Content-hash video ids (like the Streamlit app):** dedupes re-uploads, but two uploads of the same file would share one id and one record; random ids are simpler for an API.
- **Custom Range code:** not needed, see the test.

## Trade-offs and consequences
- A server restart loses all records (files stay on disk, but the API no longer knows their ids). Fine for a local demo (ADR-0011).
- Files in `data/jobs/` are never deleted automatically: clean the folder by hand.
- No upload size limit in the API (localhost, one user). Add one if the API is ever exposed.
- No cancel endpoint: a long job must finish (or the server is stopped) before the next one starts.
- The worker thread is a daemon: stopping uvicorn kills a running job, leaving a half-written `output.mp4` in its folder.
- Progress is written under the lock once per processed frame: cheap compared with one YOLO call.
