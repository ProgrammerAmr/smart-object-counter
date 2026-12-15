# Counting algorithm (design spec for `counting.py`)

Decisions: ADR-0003 (event-based, hysteresis, debounce) and ADR-0004 (tracker-agnostic input). This file is the specification M1 implements and tests.

## 1. Problem
Given, for every frame, a list of objects with stable IDs and boxes, emit one event each time an object genuinely crosses the segment A-B, with its direction, and never for jitter.

## 2. Building blocks (the maths, kept small)

**Anchor point.** Bottom-center of the box: `p = ((x1 + x2) / 2, y2)`. Why bottom and not center? On a road filmed from above at an angle, the bottom of the box is where the car meets the road, so it crosses a line drawn on the road at the right moment. The center of a tall truck is "in the air" and crosses earlier than its wheels.

**Signed distance to the line.** With `d = B - A` and `v = p - A`:
`cross = d.x * v.y - d.y * v.x` and `dist = cross / |d|`.
- `dist > 0`: one side, `dist < 0`: the other, `0`: on the line.
- Dividing by `|d|` turns it into pixels, so `buffer_px` means the same thing for any line length or angle. This is why diagonal lines need no special case.
- Image y grows downward, so "positive" is not "left" in the usual sense. We never name sides left/right; we name them **side +** and **side -**, and the UI draws an arrow for direction A->B (side + to side -) and B->A.

**Zone with hysteresis.**
- `dist >= +buffer_px` -> zone `+`
- `dist <= -buffer_px` -> zone `-`
- otherwise -> zone `buffer`. The buffer does not change the confirmed side or confirmed point, but it resets pending confirmation. It is never stored as a side.

**Segment check.** The infinite line extends past A and B; a car passing beside the drawn line must not count. When a side change is confirmed, take the path from the last confirmed position `p0` to the current `p1`, find where it meets the infinite line, and compute its position along A-B as `t` (0 at A, 1 at B). Count only if `0 <= t <= 1`.

## 3. State

**Processed frames, not frame indices.** `LineCounter` keeps one counter, `step`, increased by 1 on every `update()` call. "Consecutive" always means consecutive `update()` calls (processed frames). `frame_index` and `time_s` are only copied into `CrossingEvent` for reporting; the logic never compares them. Why: if the pipeline skips frames (indices 0, 2, 4, ...) for CPU speed, a rule based on `frame_index + 1` would never confirm a crossing. This also matches ByteTrack, whose `track_buffer` counts calls too.

Consequence: `confirm_frames` and `forget_after_frames` are in **processed frames**. Their length in seconds is `frames * frame_step / fps` (`frame_step` = 1 without skipping, 2 when every 2nd frame is processed).

State per track ID:

| Field | Meaning |
|---|---|
| `confirmed_side` | `+`, `-` or `None` (not known yet) |
| `confirmed_point` | anchor where the side was last confirmed |
| `pending_side`, `pending_count` | candidate new side and how many consecutive `update()` calls we saw it |
| `pending_last_step` | `step` of the last pending observation, to detect gaps |
| `last_seen_step` | `step` when the track was last seen, for cleanup |

## 4. Per-frame update
`confirmed_side` and `pending_side` only ever hold `+`, `-` or `None`. Never `buffer`.

Input checks first, before any state changes (a failed call leaves the counter untouched): `frame_index` must be strictly greater than in the previous call, and a `track_id` may appear at most once per call (a duplicate is a tracker bug and would silently corrupt the state). Both raise `ValueError`.

Config rules, checked when `CounterConfig` is created (`ValueError` otherwise): `buffer_px > 0` (so an anchor exactly on the line is always in the buffer), `confirm_frames >= 1`, `forget_after_frames >= 0`. Defaults: 10, 2, 60.

Cross-check with the tracker (a warning, not a `ValueError`, because tests use small values on purpose): `forget_after_frames` should be **greater than** ByteTrack's `track_buffer` (30). `check_forget_after(config, track_buffer)` emits a `UserWarning` otherwise. Both values count processed frames, so the rule holds with frame skipping.

Then `step += 1`, and for each object in the frame (illustrative pseudocode, not code to copy):

```
state = states.get_or_create(track_id)
state.last_seen_step = step
point = bottom_center(box)
zone  = zone_of(point)                       # "+", "-" or "buffer"

if zone == "buffer":                         # (1) no side information this frame
    reset_pending(state)
    continue                                 # stop processing this object for this frame

if state.confirmed_side is None:             # (2) first time we know its side
    state.confirmed_side  = zone
    state.confirmed_point = point
    continue                                 # no event: we do not know where it came from

if zone == state.confirmed_side:             # (3) still on its known side
    reset_pending(state)
    state.confirmed_point = point
    continue

# (4) zone is the opposite side
if state.pending_side == zone and step == state.pending_last_step + 1:
    state.pending_count += 1
else:
    state.pending_side, state.pending_count = zone, 1
state.pending_last_step = step

if state.pending_count >= confirm_frames:
    if path_crosses_segment(state.confirmed_point, point, line):
        emit CrossingEvent(direction = "A->B" if zone == "-" else "B->A")
    state.confirmed_side  = zone             # side changes even if the path missed the segment
    state.confirmed_point = point
    reset_pending(state)
```

After all objects: delete states with `last_seen_step < step - forget_after_frames`. So a track missing for exactly `forget_after_frames` calls is kept; one call later it is gone.

Order matters: the buffer check runs before initialisation, so a track first seen inside the buffer stays `confirmed_side = None` until it leaves the buffer.

**Debounce rule in one sentence:** the new side must be observed in `confirm_frames` *consecutive `update()` calls*, with no buffer observation, no return to the old side, and no missing observation in between. Any of those three restarts the confirmation.

Missing observations (an `update()` call in which the track ID is absent, e.g. occlusion or a missed detection): they reset only the *pending* confirmation. The *confirmed side* and `confirmed_point` survive, so when the car reappears on the far side it starts a fresh pending run and is counted after `confirm_frames` frames there. Why not let a gap keep the count going? Because then two isolated noisy frames far apart could confirm a crossing, which is exactly what debounce is meant to stop.

Reverse crossing: after a confirmed `+` -> `-`, the next confirmed `-` -> `+` is a new event with the opposite direction. That is the "count every genuine crossing" decision.

## 5. Edge cases and what happens
| Case | Behaviour | Correct? |
|---|---|---|
| Jitter of a few px around the line | Stays in buffer, no event | Yes |
| Jitter that pokes out of the buffer for 1 frame | Debounce needs 2 frames, no event | Yes |
| Opposite side, buffer, opposite side (jitter around the buffer edge) | Buffer resets pending, no event | Yes |
| Opposite side, missing observation (ID absent in one `update()` call), opposite side | Gap resets pending; event only after 2 consecutive calls on the new side | Yes (slight delay) |
| Frame skipping (`frame_index` 0, 2, 4, ...) | Consecutive calls still count as consecutive; counted normally | Yes |
| Same `track_id` twice in one call | `ValueError`, state unchanged | Yes (tracker bug made visible) |
| Detector drops the car every other frame for the whole crossing | Never 2 consecutive `update()` calls on the new side, missed count | Limitation |
| Car seen once on new side, then lost for good | Never confirmed, no event | Limitation |
| Fast car jumps from `+` to `-` in one frame (low fps) | Still a side change, confirmed after debounce | Yes |
| Two cars cross in the same frame | Separate IDs, separate states, two events | Yes |
| Car first appears on the far side | Initial side only, no event | Yes |
| Car first appears inside the buffer, then leaves | First side outside buffer becomes initial, no event | Can miss one count (limitation) |
| Car stops on the line forever | Stays in buffer, no event until it leaves | Yes |
| Car passes beside the segment, not through it | Segment check fails, no event | Yes |
| ID switch while far from the line | New ID gets an initial side, counts normally | Yes |
| ID switch while inside the buffer | Old ID never confirms; new ID starts in buffer -> missed count | Limitation |
| Tracker swaps IDs of two cars near the line | Possible wrong direction or double count | Limitation, measure |
| Anchor exactly on the line (`dist == 0`) | In buffer | Yes |
| Zero-length line (A == B) | Rejected when creating `LineCounter` | Yes |

Limitations were measured in M5 on real clips (docs/06) and are listed in docs/07-limitations-and-future-work.md.

## 5a. Worked example with numbers (checked against `counting.py`, M7)

The tables below were printed by running the real `LineCounter` with `CounterConfig()` defaults (`buffer_px` 10, `confirm_frames` 2, `forget_after_frames` 60) in a small script during M7 (2026-12-15). They are output, not hand calculations.

Setup for every example:
- Line A = (0, 100), B = (200, 100): horizontal, pointing right.
- Every box is 40 px wide around x = 100, so the anchor is (100, bottom y).
- `dist = cross / |d|` = `(200 * (y - 100) - 0 * (x - 0)) / 200` = `y - 100`. So **side + is below the line** (bigger y), side - is above.
- A->B means side + to side -, so here A->B = a vehicle moving **up** the image.
- "call" = one `update()` call (one processed frame).

### Example 1: one vehicle crossing
| call | track: bottom y | dist | zone | confirmed side after | pending | event |
|---|---|---|---|---|---|---|
| 1 | #1: 140 | +40 | + | + | - | - |
| 2 | #1: 125 | +25 | + | + | - | - |
| 3 | #1: 112 | +12 | + | + | - | - |
| 4 | #1: 104 | +4 | buffer | + | - | - |
| 5 | #1: 96 | -4 | buffer | + | - | - |
| 6 | #1: 88 | -12 | - | + | - x1 | - |
| 7 | #1: 80 | -20 | - | - | - | A->B (#1) |
| 8 | #1: 70 | -30 | - | - | - | - |

### Example 2: jitter near the line
| call | track: bottom y | dist | zone | confirmed side after | pending | event |
|---|---|---|---|---|---|---|
| 1 | #1: 140 | +40 | + | + | - | - |
| 2 | #1: 125 | +25 | + | + | - | - |
| 3 | #1: 104 | +4 | buffer | + | - | - |
| 4 | #1: 95 | -5 | buffer | + | - | - |
| 5 | #1: 88 | -12 | - | + | - x1 | - |
| 6 | #1: 103 | +3 | buffer | + | - | - |
| 7 | #1: 89 | -11 | - | + | - x1 | - |
| 8 | #1: 97 | -3 | buffer | + | - | - |
| 9 | #1: 112 | +12 | + | + | - | - |
| 10 | #1: 120 | +20 | + | + | - | - |

### Example 3a: ID switch inside the buffer (missed count)
| call | track: bottom y | dist | zone | confirmed side after | pending | event |
|---|---|---|---|---|---|---|
| 1 | #1: 140 | +40 | + | + | - | - |
| 2 | #1: 125 | +25 | + | + | - | - |
| 3 | #1: 105 | +5 | buffer | + | - | - |
| 4 | #2: 98 | -2 | buffer | None | - | - |
| 5 | #2: 85 | -15 | - | - | - | - |
| 6 | #2: 75 | -25 | - | - | - | - |
| 7 | #2: 65 | -35 | - | - | - | - |

### Example 3b: ID switch far from the line (counted)
| call | track: bottom y | dist | zone | confirmed side after | pending | event |
|---|---|---|---|---|---|---|
| 1 | #3: 170 | +70 | + | + | - | - |
| 2 | #4: 160 | +60 | + | + | - | - |
| 3 | #4: 130 | +30 | + | + | - | - |
| 4 | #4: 88 | -12 | - | + | - x1 | - |
| 5 | #4: 80 | -20 | - | - | - | A->B (#4) |

What each example shows:
- **Example 1 (one crossing):** calls 4-5 are in the buffer (|dist| < 10): nothing changes. Call 6 is the first on side -: pending x1, no event yet. Call 7 is the second in a row: confirmed, one `A->B` event. The event comes at call 7, two calls after the wheels passed y = 100 (that is the "event time = confirmation time" effect of ADR-0012).
- **Example 2 (jitter):** the anchor pokes out to side - twice (calls 5 and 7), but each time the next call is in the buffer, which resets pending. It never gets 2 calls in a row on side -, so **no event**. Correct: the car did not really cross.
- **Example 3a (ID switch inside the buffer):** track #1 stops being reported in the buffer. Track #2 starts in the buffer (side unknown, `None`), then its first side outside the buffer is `-`. That becomes its *initial* side, not a crossing. **The real crossing is missed** (a known limitation, §5 above, docs/07).
- **Example 3b (ID switch far from the line):** #4 replaces #3 at y = 160, far from the line. #4 gets its own initial side `+`, then crosses normally: **counted once**. ID switches only hurt near the line.

## 6. Tests M1 must include
1. Straight crossing `+` to `-` gives one `A->B` event.
2. Same in reverse gives one `B->A` event.
3. Cross then come back gives two events with opposite directions.
4. Jitter inside the buffer gives zero events.
5. A single frame outside the buffer then back gives zero events (debounce).
6. Diagonal line crossing works the same as horizontal.
7. Passing beside the segment gives zero events.
8. First appearance on either side gives zero events.
9. Two objects crossing in the same frame give two events.
10. State is forgotten after `forget_after_frames`.
11. Zero-length line raises `ValueError`.
12. Bottom-center anchor is computed correctly from a box.
13. Opposite side, then buffer, then opposite side (calls n, n+1, n+2) gives zero events with `confirm_frames=2`.
14. Opposite side in call n, ID absent in call n+1, opposite side in call n+2 gives zero events; a further opposite observation in call n+3 gives exactly one event.
15. Confirmed side survives a gap: car on `+`, absent for 10 calls, then 2 consecutive calls on `-` gives one event.
16. `LineCounter` counts an existing `TrackedObject` regardless of its confidence, including `confidence=0.05`. This tests the counter's responsibility only; it does not claim the detector/tracker will ever produce such an object (`model.track()` uses `conf=0.1` by default).
17. A track first seen inside the buffer keeps `confirmed_side = None` (never `buffer`) and gets its initial side, with no event, on its first observation outside the buffer.
18. Frame skipping: a crossing fed with `frame_index` 0, 2, 4, 6 (one call each) is counted exactly once, and the event carries the real `frame_index` and `time_s`.
19. The same `track_id` twice in one `update()` call raises `ValueError`.

## 7. Questions to be able to answer
1. Why do we divide the cross product by the line length?
2. Why does `CounterConfig` reject `buffer_px = 0` (what would go wrong)? What goes wrong if it is 100?
3. Why does a car that first appears inside the buffer not get counted?
4. If the video is 10 fps instead of 30, or we process only every 2nd frame, which parameters change their meaning in seconds?
5. Why does a missing observation reset the pending count but not the confirmed side?
6. Why does the debounce count `update()` calls and not `frame_index` values?
