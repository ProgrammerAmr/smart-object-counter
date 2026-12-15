# Milestones (target: first demo in ~4-5 focused hours)

Each milestone: own branch, tests, review by owner, explanation, 2-3 quiz questions.

| # | Goal | Acceptance criteria | ~Time | Status |
|---|---|---|---|---|
| M0 | Scaffold | Folder layout, requirements.txt pinned, pytest runs, CLAUDE.md in place | 20 min | done |
| M1 | Counting logic, pure Python | `types.py` + `LineCounter` implement docs/05-counting-algorithm.md and pass all tests listed there (19 after the M1 spec amendment); no third-party imports in counting.py | 60 min | done |
| M2 | Detector + tracker on a clip (unblocked: AGPL-3.0 licensing decided in ADR-0006) | `detector.py` runs YOLO + ByteTrack (`model.track`) and returns `TrackedObject`s; script prints tracked detections for 100 frames of a sample video; FPS measured and recorded (docs/06) | 40 min | done |
| M3 | Visual tracking check | Track IDs drawn on frames; ID stability visually checked on the sample clip; ADR-0002 confirmed or changed | 40 min | done |
| M4 | Pipeline + annotated video | `pipeline.run()` returns events and an H.264 video that plays in a browser | 60 min | done |
| M5 | CSV + evaluation | CSV export; hand-counted ground truth compared against output, error % recorded | 30 min | done: NFR-1 PASS on `sample` (total 0 %); `highway` 8/8 at step 1, 7/8 at step 3, so default `frame_step` changed to 1 (ADR-0009). Known issue: cancelling window errors on `sample` from duplicate boxes, future work (docs/06) |
| M6 | Streamlit UI | Upload, draw line, choose classes, run, see video and counts, download CSV | 60 min | done, owner browser test pending: clicks + number inputs (ADR-0013); app end-to-end on `sample` (30 s, step 1) = A->B 0, B->A 25, same as M5 (AppTest, `pytest -m slow`) |
| M6.5 | Polish (planned, can come after M8) | Held-out test clip, re-count when the line changes, bigger A/B label | - | planned |
| M8 | FastAPI backend (v2, optional; ADR-0011, ADR-0014) | The 6 endpoints of docs/02 work. Tests with FastAPI `TestClient` and a fake pipeline (no model) cover upload, first frame, job start, polling, video, CSV, 400/404/409, a `failed` job (with `error`) when the fake raises, and the CORS origin. AST import test: `api/` imports only from `counter.*` (incl. `counter.pipeline`), never `ultralytics` or `cv2` (a first-frame JPEG helper goes in the core if needed). Job files land in `data/jobs/`. No DB, queue or Docker. New pins: fastapi, uvicorn, python-multipart, httpx. | 90 min | done: 6 endpoints, 31 TestClient tests with a fake detector (+ 1 slow) + AST allow-list for `api/`; Range (206) works without custom code; real model through HTTP on `sample` (30 s, step 1) = A->B 0, B->A 25, same as M5/M6 (`pytest -m slow tests/test_api.py`). Owner manual test pending |
| M9 | Flutter Web app (v2, optional; start only after M8) | Upload, first frame, draw line with correct display -> video pixel mapping (scale + `BoxFit.contain` letterbox offset), classes, frame_step, start, poll progress, counts shown when `completed`, play AND seek the MP4 in Chrome on Ubuntu, download CSV. No Python in Flutter; `setState` only. | 3 h | done (ADR-0015): Flutter 3.50.1; spikes in real Chrome passed (bytes upload 201, preflight + job 201, seek with 206, CSV saved); 55 Dart tests (mapping, JSON, API client with `MockClient`, widget tests with fakes); `flutter build web` OK and the page loads in Chrome without console errors. Owner manual browser test pending (file dialog, taps at several window sizes, play/seek, CSV, `sample` 30 s step 1 = A->B 0, B->A 25). API gaps accepted for later (ADR-0015) |
| M7 | Wrap-up (moved to the end: documents v1 + v2 together) | README with run steps for the app AND the API, limitations measured on real clips, short architecture walkthrough for the team | 30 min | planned (after M9) |

Order (owner decision, 2026-12-15): v2 (M8, M9) comes before M7. M7 moves to the end and documents v1 + v2 together. M6.5 can come after M8.
Out of scope: live camera, multiple lines, segmentation, Docker, deployment.
M8-M9 (v2) are optional and not part of the university submission; the Streamlit path (M6) must keep working.
