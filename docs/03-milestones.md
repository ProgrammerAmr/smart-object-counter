# Milestones

Each milestone: own branch, tests, review by the owner, explanation, 2-3 quiz questions. The first plan targeted a demo in ~4-5 focused hours; the "~Time" column is that first estimate, not the time it really took.

Final state (M7, 2026-12-15): **all planned milestones done, M6.5 cancelled.** PR numbers and dates: [CHANGELOG.md](../CHANGELOG.md).

| # | Goal | Acceptance criteria | ~Time | Status |
|---|---|---|---|---|
| M0 | Scaffold | Folder layout, requirements.txt pinned, pytest runs, CLAUDE.md in place | 20 min | done (PR #3) |
| M1 | Counting logic, pure Python | `types.py` + `LineCounter` implement docs/05-counting-algorithm.md and pass all tests listed there (19 after the M1 spec amendment); no third-party imports in counting.py | 60 min | done (PR #4) |
| M2 | Detector + tracker on a clip (unblocked: AGPL-3.0 licensing decided in ADR-0006) | `detector.py` runs YOLO + ByteTrack (`model.track`) and returns `TrackedObject`s; script prints tracked detections for 100 frames of a sample video; FPS measured and recorded (docs/06) | 40 min | done (PR #6) |
| M3 | Visual tracking check | Track IDs drawn on frames; ID stability visually checked on the sample clip; ADR-0002 confirmed or changed | 40 min | done (PR #7): ByteTrack defaults kept |
| M4 | Pipeline + annotated video | `pipeline.run()` returns events and an H.264 video that plays in a browser | 60 min | done (PR #8) |
| M5 | CSV + evaluation | CSV export; hand-counted ground truth compared against output, error % recorded | 30 min | done (PR #10): NFR-1 PASS on `sample` (total 0 %); `highway` 8/8 at step 1, 7/8 at step 3, so default `frame_step` changed to 1 (ADR-0009). Known issue: cancelling window errors on `sample` from duplicate boxes, future work (docs/06, docs/07) |
| M6 | Streamlit UI | Upload, draw line, choose classes, run, see video and counts, download CSV | 60 min | done (PR #11): clicks + number inputs (ADR-0013); app end-to-end on `sample` (30 s, step 1) = A->B 0, B->A 25, same as M5 (AppTest, `pytest -m slow`). **Owner browser test passed (2026-12-15): 0 / 25.** |
| M6.5 | Polish | Held-out test clip, re-count when the line changes, bigger A/B label | - | **cancelled** (owner decision, M7, no time). The three items moved to future work (docs/07) |
| M8 | FastAPI backend (v2, optional; ADR-0011, ADR-0014) | The 6 endpoints of docs/02 work. Tests with FastAPI `TestClient` and a fake pipeline (no model) cover upload, first frame, job start, polling, video, CSV, 400/404/409, a `failed` job (with `error`) when the fake raises, and the CORS origin. AST import test: `api/` imports only from `counter.*` (incl. `counter.pipeline`), never `ultralytics` or `cv2`. Job files land in `data/jobs/`. No DB, queue or Docker. New pins: fastapi, uvicorn, python-multipart, httpx. | 90 min | done (PR #12): 6 endpoints, 31 TestClient tests with a fake detector (+ 1 slow) + AST allow-list for `api/`; Range (206) works without custom code; real model through HTTP on `sample` (30 s, step 1) = A->B 0, B->A 25, same as M5/M6. **Owner manual test done before merge (2026-12-15).** |
| M9 | Flutter Web app (v2, optional; start only after M8) | Upload, first frame, draw line with correct display -> video pixel mapping (scale + `BoxFit.contain` letterbox offset), classes, frame_step, start, poll progress, counts shown when `completed`, play AND seek the MP4 in Chrome on Ubuntu, download CSV. No Python in Flutter; `setState` only. | 3 h | done (PR #13, ADR-0015): Flutter 3.50.1; 55 Dart tests (mapping, JSON, API client with `MockClient`, widget tests with fakes); `flutter build web` OK. **Owner manual browser test passed (2026-12-15):** file dialog upload, taps at several window sizes, `sample` 30 s step 1 = A->B 0, B->A 25, play + seek, CSV download on a real click, clear message when the API is down. API gaps accepted for later (ADR-0015, docs/07) |
| M7 | Wrap-up (moved to the end: documents v1 + v2 together) | README with run steps for the app AND the API, limitations measured on real clips, short architecture walkthrough for the team | 30 min | done in PR #14 (awaiting the owner's review): full doc set (docs/00-11, ADR index, CHANGELOG), cleanup with ADR-0016 (shared constants), no behavior change |

Order (owner decision, 2026-12-15): v2 (M8, M9) came before M7, so M7 documents v1 + v2 together.
Out of scope: live camera, multiple lines, segmentation, Docker, deployment.
M8-M9 (v2) are optional and not part of the university submission; the Streamlit path (M6) must keep working.
