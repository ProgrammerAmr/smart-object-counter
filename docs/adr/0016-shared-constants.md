# ADR-0016: One core module for shared product rules (classes, video suffixes)

- Status: accepted (owner decision, M7, 2026-12-15)
- Date: 2026-12-15

## Context
The M7 audit found the same rule copied in several places:
- the vehicle class table (COCO id -> name): `CLASS_NAMES` in `app/ui_helpers.py`, `CLASS_IDS` in `scripts/run_pipeline.py`, the text "(car, motorcycle, bus, truck)" in `api/jobs.py`, and `VEHICLE_CLASSES` in `detector.py`;
- the allowed upload suffixes `(".mp4", ".mpeg4")` and their check: in `app/ui_helpers.py` and in `api/jobs.py`;
- `DIRECTIONS` in `events.py` and `evaluation.py`, and the `Box` type in `events.py` and `track_stats.py`;
- `DEFAULT_WEIGHTS` in `pipeline.py` and again in two scripts.

A copy can drift: change the classes in one front end and the other one silently disagrees.

## Decision
- New module `src/counter/constants.py` (standard library only): `VEHICLE_CLASS_NAMES`, `VEHICLE_CLASSES` (built from the table), `ALLOWED_VIDEO_SUFFIXES` and `check_video_name()`.
- `detector.py`, `pipeline.py`, `app/`, `api/` and `scripts/run_pipeline.py` import from it. `counter.detector.VEHICLE_CLASSES` still exists (imported), so old imports keep working.
- `DIRECTIONS` and `Box` live in `types.py`, next to `Direction`.
- Scripts import `DEFAULT_WEIGHTS` from `counter.pipeline`.
- Behavior does not change: same values, same error messages (`tests/test_constants.py` plus the existing UI and API tests).

## Alternatives considered
- Leave the copies and add tests that compare them: catches drift, but keeps two places to edit.
- Put the table in `detector.py` only: it imports ultralytics, a strange home for a list of names.
- A config file (YAML/JSON): one more format and loader for four fixed values.

## Trade-offs and consequences
- One more small file in the core.
- Not solved: Flutter keeps its own copy in `flutter_app/lib/models.dart` (Dart cannot import Python). A `GET /classes` endpoint would remove it; listed as an API v2.1 gap (ADR-0015, docs/07).
- Not solved: `default_line` exists in Python (`ui_helpers.py`) and Dart (`line_geometry.dart`), for the same reason. It is only a starting suggestion.
- `api/` still loads torch at import time, because it imports `counter.pipeline`, which imports `detector`. This ADR does not change that.
