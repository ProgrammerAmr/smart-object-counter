# ADR-0003: Event-based line crossing with hysteresis and debounce

- Status: accepted (owner decision, 2026-12-14). Default numbers to be tuned on real clips in M5.
- Date: 2026-12-14

## Context
We count vehicles crossing a user-drawn line segment. Two naive rules fail:
- "Count each track ID once": misses genuine repeat crossings, and the owner wants every real crossing as an event.
- "Count every sign change": a box that jitters on the line by 1-2 px produces many fake events.

## Decision
1. Count **every genuine crossing event**, both directions, reported separately (A->B, B->A) and as a total. A one-direction filter is a display option later, not a counting change.
2. **Anchor point** = bottom-center of the box `((x1+x2)/2, y2)`, roughly where the vehicle touches the road. Fixed in the MVP (no configuration).
3. **Signed distance** of the anchor to the infinite line through A and B, in pixels.
4. **Hysteresis**: a buffer band of half-width `buffer_px` around the line. Inside it the side is "unknown": the confirmed side and confirmed point do not change, but any pending confirmation is cancelled (see item 5).
5. **Debounce**: a new side becomes the confirmed side only after `confirm_frames` observations on it in consecutive `update()` calls (processed frames, not raw frame indices; see the amendment below). The pending count resets when the anchor is seen in the buffer, seen back on the confirmed side, or not reported at all in a call (a gap).
6. **Segment check**: a confirmed side change is an event only if the anchor's path from its last confirmed position to the current one crosses the drawn segment, not its infinite extension.
7. Per-track state is forgotten after `forget_after_frames` processed frames (`update()` calls) without seeing the track.
8. No re-identification across ID switches in the MVP. Measured and documented as a limitation.

Defaults: `buffer_px = 10`, `confirm_frames = 2`, `forget_after_frames = 60` (above ByteTrack's `track_buffer` of 30).

`forget_after_frames` must be greater than the tracker's `track_buffer`; otherwise a track that comes back after an occlusion with its old ID has lost its side history. `counting.check_forget_after(config, track_buffer)` warns (does not raise) when this is broken; the pipeline calls it once per run (M4).

Full algorithm, edge cases and test list: `docs/05-counting-algorithm.md`.

**Amended 2026-12-14 (owner decision, M1):** "consecutive" means consecutive `update()` calls, tracked by an internal step counter, not `frame_index + 1`. Reason: with frame skipping (indices 0, 2, 4, ...) the old rule would never confirm a crossing. `frame_index` and `time_s` are kept only for reporting in `CrossingEvent`.

## Alternatives considered
- Count each ID once: simplest, but undercounts real repeats and cannot express direction changes.
- Zone (polygon) counting: more robust to jitter, but a different feature; later.
- supervision `LineZone`: works, but hides the logic the team must defend.

## Trade-offs and consequences
- Strict "consecutive" debounce can delay or, with a detector that drops a vehicle every other frame, miss a crossing. We accept this; M5 measures it.
- More state per track (confirmed side, pending side, counter, last pending step) and three parameters to explain and tune.
- Buffer too wide: a vehicle that stops inside it or an ID switch inside it can be missed. Too narrow: jitter leaks through. Debounce adds `confirm_frames` of delay, harmless for offline counting.
- Parameters are in pixels and processed frames, so they depend on resolution, fps and frame skipping (seconds = frames * frame_step / fps). Documented; scaling them is future work.
