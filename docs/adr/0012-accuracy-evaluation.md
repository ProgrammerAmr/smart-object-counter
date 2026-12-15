# ADR-0012: Accuracy evaluation: blind hand count, count error per direction and 10 s window

- Status: accepted (M5, 2026-12-15)
- Date: 2026-12-15

## Context
NFR-1 asks for a count error <= 10 % on an easy clip. To measure it we need a ground truth that does not come from the system. Three questions:
1. How does the person count without being influenced by the system?
2. What do we compare: totals, or each vehicle?
3. Where do the line and the time range live, so that the person and the system count the same thing?

## Decision
- **Blind count.** The person counts on a video that shows only the line, the A->B arrow and a timestamp (`scripts/render_line_only.py`): no boxes, no IDs, no counts. The system's numbers for a clip stay out of the PR, docs/06 and chat until the hand count is in.
- **One JSON file per clip** (`eval/ground_truth/<clip>.json`, committed, numbers only). It is the **only** source of the line and the seconds: both `render_line_only.py` and `evaluate.py` read it. A typo can't make the person and the system count different lines.
- **Count error, not per-vehicle matching.** Per direction and total: `error = system - truth` (`+` = extra, `-` = missed) and `% = |error| / truth`. NFR-1 is judged on the **total** of the clip marked `nfr1_target`.
- **Optional per-10 s windows** (per direction). They show where the errors are, and they reveal errors that cancel out in the total.
- Pure logic in `counter/evaluation.py` (stdlib only, tested without video); running and printing in `scripts/evaluate.py`.

## Alternatives considered
- **Per-vehicle matching** (the person notes every crossing time, then we match events within ±0.5 s): gives exact missed / extra lists, but it is slow to count (one time per vehicle) and matching needs its own rules. Windows give most of the benefit for much less work.
- **Count on the system's annotated video**: faster, but the person sees the system's boxes and counts. They tend to agree with it, so the error looks smaller than it is.
- **MOT-style metrics (MOTA, IDF1)**: need a box for every vehicle in every frame. Far too much labelling for this project, and they measure tracking, not counting.

## Trade-offs and consequences
- Errors that cancel **inside** one window stay hidden (1 missed + 1 extra in 0-10 s = 0). Shorter windows reduce this but make counting slower.
- **Event time = confirmation time**: the system emits an event a few processed frames after the wheels cross (`confirm_frames`). A vehicle crossing at 9.9 s may land in the next window. `evaluate.py` lists events less than 0.5 s from a window edge, so such a `+1 / -1` pair can be recognised.
- **Clip end**: the system processes frames up to `seconds` (at step N, the last one is up to N - 1 source frames earlier). A vehicle crossing in the last fraction of a second may be counted by the person but not confirmed by the system. The guide asks the person to note such crossings in `unclear_s`.
- One person, one count: human counts have errors too. The guide asks for a second count (or a teammate's).
- % error is undefined when the truth is 0 (shown as "n/a"); NFR-1 cannot pass on a clip with no vehicles.
