# CLAUDE.md: rules for AI agents working on this repo

Project: Smart Object Counter. Upload a traffic video, draw a line, count vehicles crossing it (YOLO + ByteTrack + our own counting logic).
The owner is a student who must understand and explain every line. Teach while building.

## Status (after M7, 2026-12-15)
- All milestones done (M0-M9, M7 last); M6.5 cancelled. v1 = Streamlit, v2 = FastAPI + Flutter Web (optional, not for the university submission).
- No milestone is open. New work = an item from docs/07 (future work), only after the owner picks it and a plan is approved.

## Read first
- docs/00-overview.md (story), docs/01 (requirements + traceability), docs/02 (architecture + diagrams), docs/03 (milestones), docs/adr/README.md (decisions), docs/04 (module guide), docs/07 (limitations, future work).

## Environment
- Python venv OUTSIDE the repo: /home/amor/venvs/smart-counter. Always use /home/amor/venvs/smart-counter/bin/python and its pip. Never create a venv inside the repo.
- Target machine is CPU-only. Do not add GPU-only code paths.
- Flutter 3.50.1 (Dart 3.14.0) at ~/devolpment/flutter, outside the repo. Do not `flutter upgrade`.
- Every new dependency: pinned in requirements.txt (or exact in pubspec.yaml + pubspec.lock) and justified in the PR.

## Structure
- `src/counter/`: core (types, constants, counting, detector, video_io, annotate, events, export, evaluation, track_stats, pipeline).
- `app/`: Streamlit (streamlit_app.py, ui_helpers.py). `api/`: FastAPI (main.py, jobs.py). `flutter_app/lib/`: Flutter Web.
- `scripts/`: CLI tools. `tests/`: pytest. `eval/`: hand-count JSON. `data/`: gitignored (models, clips, uploads, outputs, jobs).

## Run (from the repo root)
- Streamlit: `/home/amor/venvs/smart-counter/bin/streamlit run app/streamlit_app.py` (port 8501)
- API: `/home/amor/venvs/smart-counter/bin/uvicorn api.main:app --port 8000`
- Flutter: `cd flutter_app && flutter run -d chrome --web-port 8080`, open http://localhost:8080 (CORS allows only this origin)
- CLI: `/home/amor/venvs/smart-counter/bin/python scripts/run_pipeline.py data/sample.mp4 --line 200,560,1080,560 --seconds 20`

## Test
- `/home/amor/venvs/smart-counter/bin/python -m pytest -m "not slow"` (~5 s, no model)
- `... -m pytest -m slow` (real model on data/sample.mp4, ~2.5 min; expects A->B 0, B->A 25)
- `cd flutter_app && flutter analyze && flutter test`

## Working rules
1. One task or milestone at a time. Do not start the next one.
2. Before coding, state a short plan and wait for approval.
3. Small commits on a branch `mN-short-name` (or a short topic name); never commit to main directly. The owner merges.
4. Every module gets tests (pytest / flutter test). Counting logic must be pure Python and tested without video or models.
5. The core (`src/counter/`) must NEVER import streamlit, fastapi or any UI/web code. `app/` and `api/` import the core, never the other way round, and never import cv2/ultralytics (`tests/test_architecture.py`).
   Flutter talks to Python only through the HTTP API (docs/02). No CV or counting logic in `app/`, `api/` or `flutter_app/` (ADR-0011).
6. Keep it simple. No databases, cloud, Docker or async unless the owner asks.
7. After finishing, explain each new module: responsibility, inputs/outputs, how it talks to other modules, key library calls, design decisions, alternatives, how to test it.
8. Be honest in reports: separate "implemented", "tested (with output)", and "planned". Never claim something works without running it. Speed numbers need the machine, date, AC/battery and load.
9. Any important decision (library, algorithm, structure) gets an ADR in docs/adr/ (template 0000) and a row in docs/adr/README.md.
10. Do not copy-paste large unexplained code. Prefer readable code over clever code.
11. Shared values live in one place: `counter/constants.py` (classes, video suffixes), `pipeline.DEFAULT_FRAME_STEP` / `DEFAULT_WEIGHTS` (ADR-0016). Flutter's class table in models.dart is a known copy.
12. Do not publish frames of `data/sample.mp4`: number plates are readable (docs/samples.md).

## Open decisions
- Screenshots / GIF for the README: owner records them (file names in README; highway clip or blurred plates).
- Which docs/07 item comes next (recommended: held-out test clip, then class-agnostic duplicate removal).
- Not verified: Windows (NFR-3), a fresh install from requirements.txt, Mermaid rendering on GitHub (check after push).
