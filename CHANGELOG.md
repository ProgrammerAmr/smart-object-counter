# Changelog

One entry per pull request, newest first. Dates are merge dates in Cairo time (UTC+2), taken from GitHub's merge time. Details per milestone: docs/03 and the PR itself.

## #14 M7: final documentation and cleanup (2026-12-15, open)
- New docs: 00 overview, 04 module guide, 07 limitations and future work, 08 team study guide, 09 troubleshooting, 10 development workflow, ADR index, this changelog.
- Tracking concepts moved from docs/04 to docs/11. docs/01: use cases UC-1..UC-5 and a traceability matrix. docs/02: 5 Mermaid diagrams and the import rules mapped to tests. docs/05: worked example printed by the real `LineCounter`. docs/06: final summary on top.
- Cleanup, no behavior change: `src/counter/constants.py` holds the class table and the allowed video suffixes (ADR-0016); `DIRECTIONS` and `Box` defined once in `types.py`; scripts import `DEFAULT_WEIGHTS`; script docstrings fixed.
- Statuses: owner tests of M6, M8, M9 done; M6.5 cancelled (items in docs/07).

## #13 M9: Flutter Web front end (v2) (2026-12-15)
- `flutter_app/`: upload, first frame, tap or typed line with letterbox mapping, classes, frame step, start, polling, counts, video with seek, CSV download.
- 55 Dart tests (mapping, JSON, API client with `MockClient`, widget tests with fakes). Flutter 3.50.1 and 5 exact package pins (ADR-0015).

## #12 M8: FastAPI backend (v2) (2026-12-15)
- `api/`: 6 endpoints, one job thread behind one lock, 400/404/409, 422 mapped to 400, CORS for `localhost:8080`, HTTP Range via `FileResponse` (ADR-0014).
- `video_io.encode_jpeg` in the core so `api/` never imports cv2. AST allow-list test for `api/`. Pins: fastapi, uvicorn, python-multipart, httpx.

## #11 M6: Streamlit UI (2026-12-15)
- `app/streamlit_app.py` + `app/ui_helpers.py`: upload, click/typed line with preview, settings form, progress and FPS, video, counts, CSV (ADR-0013).
- `pipeline.check_line`, `video_io.read_first_frame` in the core; AppTest tests; slow end-to-end test = 0 / 25 on `sample`. Pins: streamlit, streamlit-image-coordinates.

## #10 M5: CSV export + blind accuracy evaluation (2026-12-15)
- `export.py` (CSV), `evaluation.py`, `scripts/render_line_only.py`, `scripts/evaluate.py`, `scripts/measure_motion.py`, `eval/` ground truth (ADR-0012).
- Results: NFR-1 pass on `sample` (25/25 total, window errors cancel); `highway` 8/8 at step 1, 7/8 at step 3. Default `frame_step` changed 3 -> 1 (ADR-0009 amendment). Speed re-check: ~4.5x faster than M4, cause unknown.

## #9 Docs: v2 plan (2026-12-15)
- ADR-0011: Flutter Web + thin FastAPI as a second front end; M8, M9 added; order changed so v2 comes before M7.

## #8 M4: pipeline + browser-playable video (2026-12-15)
- `pipeline.run()`, `events.py` (majority class, counts, duplicate clues), H.264 writer through imageio-ffmpeg (ADR-0008), frame step (ADR-0009, then 3), majority class (ADR-0010), `scripts/run_pipeline.py`.

## #7 M3: visual tracking check (2026-12-15)
- `annotate.py`, `track_stats.py`, `scripts/check_tracking.py`, `configs/bytetrack_buffer60.yaml` (comparison only). Owner watched the videos; ByteTrack defaults kept (ADR-0002).

## #6 M2: detector + ByteTrack adapter (2026-12-15)
- `detector.py` (only module importing ultralytics), `scripts/run_detector.py`, CPU benchmark (docs/06). Pins: CPU torch via extra index (ADR-0007), ultralytics, lap, opencv-python.

## #5 Docs: ADR-0005 and ADR-0006 (2026-12-15)
- Editable install via `-e .` (ADR-0005); AGPL-3.0-only license and `LICENSE` file (ADR-0006), which unblocked M2.

## #4 M1: counting logic (2026-12-14)
- `types.py` and `counting.py` (`LineCounter`, pure Python), all tests from the docs/05 list. ADR-0003 amendment: "consecutive" = `update()` calls.

## #3 M0: scaffold (2026-12-14)
- `src/` layout, `pyproject.toml`, pinned `requirements.txt`, pytest runs, CLAUDE.md.

## #2 Design: tracking and counting (2026-12-14)
- Tracking concepts (now docs/11), counting algorithm spec (docs/05), ADR-0003 and ADR-0004, ADR-0002 updated.

## #1 Docs: initial (2026-12-14)
- Requirements, architecture, milestones, ADR template, ADR-0001 and a first ADR-0002.
