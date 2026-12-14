# ADR-0004: Counting consumes plain tracked objects, not Ultralytics results

- Status: accepted (owner requirement, 2026-12-14)
- Date: 2026-12-14

## Context
If `counting.py` reads `results[0].boxes.id` directly, it can only be tested with a real model and video, and replacing the tracker means rewriting the counter.

## Decision
- `src/counter/types.py` defines plain dataclasses with no library types:
  - `TrackedObject(track_id: int, class_id: int, class_name: str, box: tuple[float, float, float, float], confidence: float)` with `box` as `(x1, y1, x2, y2)` in pixels.
  - `Line(a: Point, b: Point)`, `Point(x: float, y: float)`.
  - `CrossingEvent(frame_index: int, time_s: float, track_id: int, class_name: str, direction: str)` with `direction` either `"A->B"` or `"B->A"`.
- This ADR is the single reference for these types. Other docs must match it; if a type changes, update this ADR first.
- `src/counter/detector.py` is the only module that imports `ultralytics`. It converts each frame's result into `list[TrackedObject]` (an adapter), skipping boxes without an ID. It does **not** filter by the UI confidence slider; counting must see every tracked object (see `docs/02-architecture.md`, Confidence boundary).
- `src/counter/counting.py` imports only the standard library and `types.py`. Its API: `LineCounter(line, config).update(frame_index, time_s, objects) -> list[CrossingEvent]`.

## Alternatives considered
- Pass Ultralytics `Boxes` straight in: less code, but couples counting to one library and makes tests need a model.
- Use supervision's `Detections` as the shared type: a well-designed format, but adds a dependency to the core logic.

## Trade-offs and consequences
A small conversion step per frame (cheap). Counting tests build `TrackedObject` lists by hand, so the hardest logic is testable in milliseconds. Swapping the tracker later only touches `detector.py`.
