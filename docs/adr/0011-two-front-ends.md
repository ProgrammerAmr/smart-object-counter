# ADR-0011: Two front ends: Streamlit now, Flutter Web + thin FastAPI later

- Status: accepted (owner decision, 2026-12-15). v2 is optional: not needed for the university submission.
- Date: 2026-12-15

## Context
Streamlit (M6) is the MVP and the main university demo. For the portfolio, the owner also wants a Flutter front end. ADR-0001 already planned this: the CV core lives in `src/counter/` and has no UI imports. Flutter is written in Dart and cannot import Python, so it needs another way to reach the core.

## Decision
- `src/counter/` stays as it is. Streamlit (`app/`) imports the core directly, as before.
- Flutter Web (`flutter_app/`) calls a small FastAPI app (`api/`) over HTTP, and `api/` calls `counter.pipeline.run()`. FastAPI is an **adapter**, not a second implementation: no CV logic in `api/` or `flutter_app/`.
- Platform: **Flutter Web in Chrome, on the same laptop** as the API. Flutter plays the video from an HTTP URL (`VideoPlayerController.networkUrl`), not from a file.
- The API contract is in docs/02 (API section). Milestones are M8 (API) and M9 (Flutter).
- **Order changed (owner decision, 2026-12-15):** v2 (M8, M9) now comes before M7. M7 (docs wrap-up) moves to the end and documents v1 + v2 together. The Streamlit app must keep working. M6.5 (held-out test clip, re-count on line change, bigger A/B label) was planned to come after M8; **cancelled in M7** (owner decision), its items are future work in docs/07. M8 details: ADR-0014. M9 details: ADR-0015.

## Platform check: `video_player` (pub.dev, checked 2026-12-15)
Sources: https://pub.dev/packages/video_player and https://pub.dev/packages/video_player_web. Version 2.14.1, BSD-3-Clause (compatible with AGPL-3.0, ADR-0006).
- Supported: Android, iOS, macOS, Web. **Linux and Windows desktop are not listed**, so a Linux desktop app is not an option. We use Web.
- Web: `VideoPlayerController.file` throws `UnimplementedError` (no `dart:io`), so only network URLs work.
- Web seeking: if the server does not support HTTP Range requests, `seekTo` can jump back to the start. M8 checks Range support (docs/02).
- Web autoplay with sound is blocked without a user action. Playback starts from a button.
- Codec: the browser decides. Our output is H.264 yuv420p, which Chrome plays (ADR-0008).

## Job model (M8)
- `POST /videos/{id}/jobs` checks the input, then starts **one background thread** (`threading.Thread`) that runs `pipeline.run()`.
- Job records live in an in-memory dict, protected by a `threading.Lock`. The progress callback updates the job's `progress` under the lock.
- Files go in `data/jobs/` (gitignored by `data/*`): uploads in `data/jobs/uploads/<video_id>.mp4`, outputs in `data/jobs/<job_id>/` (`output.mp4`, `events.csv`).
- **One processing job at a time** (CPU-only, ADR-0007). Starting another one while a job is running returns 409.
- The thread wraps the whole run in `try/except`: any exception sets status `failed` with an `error` message. A job is never stuck in `running`.
- Endpoints are plain `def` functions, not `async def` (CLAUDE.md rule 6: no async).
- Known limit: a server restart loses all job records (files stay on disk but are no longer reachable through the API).

## Rejected for this scope (simpler choice used instead)
Each one can come back only for a concrete requirement.
- Database: in-memory dict + files on disk.
- Authentication: one local user on localhost.
- Celery / Redis / any task queue: one `threading.Thread`.
- Docker: the existing venv (ADR-0005).
- WebSockets / server-sent events: Flutter polls `GET /jobs/{id}`.
- Concurrent jobs: one job at a time, 409 otherwise.
- Flutter state-management libraries (Provider, Riverpod, Bloc): `setState`.
- Cloud deployment: localhost only (ADR-0006 must be reviewed before any hosting).

## Alternatives considered
- Streamlit only: enough for the university, but shows no API or second front end in the portfolio.
- Flutter desktop (Linux): `video_player` does not support it (above).
- Re-implement the pipeline in the API: two copies of the logic to keep in sync; breaks ADR-0001.
- Flask instead of FastAPI: also fine; FastAPI gives request validation and `TestClient` for less code.

## Trade-offs and consequences
- The core does not change for v2, except possibly one small helper in M8 for the first-frame JPEG, so `api/` never imports `cv2` (docs/03, M8).
- M8 adds dependencies, pinned only when M8 starts: `fastapi`, `uvicorn`, `python-multipart` (file uploads), `httpx` (needed by `TestClient`).
- Two front ends means two places that call the core. The Streamlit path must keep working; its tests are not changed by v2.
- The counting logic is reused as it is: ADR-0004 (types), ADR-0008 (H.264 output), ADR-0009 (`frame_step` default 1, changed from 3 in M5), ADR-0010 (final classes only after the run, so counts only when `completed`).
- AGPL-3.0 (ADR-0006): an HTTP service is exactly the case section 13 talks about. On localhost the only user is the owner; any hosting needs the "Source code" link in the Flutter UI too.
