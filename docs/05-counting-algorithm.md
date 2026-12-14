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
- otherwise -> zone `buffer` (ignored: neither confirms nor resets anything)

**Segment check.** The infinite line extends past A and B; a car passing beside the drawn line must not count. When a side change is confirmed, take the path from the last confirmed position `p0` to the current `p1`, find where it meets the infinite line, and compute its position along A-B as `t` (0 at A, 1 at B). Count only if `0 <= t <= 1`.

## 3. State per track ID
| Field | Meaning |
|---|---|
| `confirmed_side` | `+`, `-` or `None` (not known yet) |
| `confirmed_point` | anchor where the side was last confirmed |
| `pending_side`, `pending_count` | candidate new side and how many consecutive frames we saw it |
| `pending_last_frame` | frame index of the last pending observation, to detect gaps |
| `last_seen_frame` | for cleanup |

## 4. Per-frame update
For each object (always update `last_seen_frame` first):
1. Compute anchor and zone.
2. If zone is `buffer`: **reset pending** (`pending_side = None`, `pending_count = 0`). Confirmed side unchanged.
3. If `confirmed_side` is `None`: set it to this zone and remember the point. **No event** (we do not know where it came from).
4. If zone equals `confirmed_side`: reset pending, update `confirmed_point`.
5. Otherwise (opposite side): if `pending_side` is this zone **and** `frame_index == pending_last_frame + 1`, then `pending_count += 1`; else start pending with count 1. Set `pending_last_frame = frame_index`. When `pending_count >= confirm_frames`:
   - run the segment check from `confirmed_point` to the current anchor,
   - if it passes, emit `CrossingEvent` with direction `A->B` if going `+` to `-`, else `B->A`,
   - set `confirmed_side` to the new side and `confirmed_point` to the current anchor, reset pending.
After the loop: delete states whose `last_seen_frame` is older than `forget_after_frames`.

**Debounce rule in one sentence:** the new side must be observed in `confirm_frames` *consecutive frame indices*, with no buffer observation, no return to the old side, and no missing frame in between. Any of those three restarts the confirmation.

Missing observations (the tracker does not report the ID in a frame, e.g. occlusion or a missed detection): they reset only the *pending* confirmation. The *confirmed side* and `confirmed_point` survive, so when the car reappears on the far side it starts a fresh pending run and is counted after `confirm_frames` frames there. Why not let a gap keep the count going? Because then two isolated noisy frames far apart could confirm a crossing, which is exactly what debounce is meant to stop.

Reverse crossing: after a confirmed `+` -> `-`, the next confirmed `-` -> `+` is a new event with the opposite direction. That is the "count every genuine crossing" decision.

## 5. Edge cases and what happens
| Case | Behaviour | Correct? |
|---|---|---|
| Jitter of a few px around the line | Stays in buffer, no event | Yes |
| Jitter that pokes out of the buffer for 1 frame | Debounce needs 2 frames, no event | Yes |
| Opposite side, buffer, opposite side (jitter around the buffer edge) | Buffer resets pending, no event | Yes |
| Opposite side, missing frame, opposite side | Gap resets pending; event only after 2 consecutive frames on the new side | Yes (slight delay) |
| Detector drops the car every other frame for the whole crossing | Never 2 consecutive frames on new side, missed count | Limitation |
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

Limitations are measured in M5 on real clips (error %, notes) and written into the README.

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
13. Opposite side, then buffer, then opposite side (frames f, f+1, f+2) gives zero events with `confirm_frames=2`.
14. Opposite side at frame f, ID missing at f+1, opposite side at f+2 gives zero events; a further opposite observation at f+3 gives exactly one event.
15. Confirmed side survives a gap: car on `+`, missing for 10 frames, then 2 consecutive frames on `-` gives one event.
16. `LineCounter` counts objects of any confidence (a 0.05-score object crossing still produces an event); confidence filtering is not its job.

## 7. Questions to be able to answer
1. Why do we divide the cross product by the line length?
2. What exactly goes wrong if `buffer_px = 0`? If it is 100?
3. Why does a car that first appears inside the buffer not get counted?
4. If the video is 10 fps instead of 30, which parameters change their meaning?
5. Why does a missing frame reset the pending count but not the confirmed side?
