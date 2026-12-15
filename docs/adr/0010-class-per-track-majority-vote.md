# ADR-0010: A counted vehicle's class is its track's majority class

- Status: accepted (M4, 2026-12-15)
- Date: 2026-12-15

## Context
The detector gives a class name per box per frame. In M3, 36 of 131 tracks changed class during their life (car <-> truck, bus <-> truck; docs/06). `LineCounter` copies the class of the box at the crossing frame into the `CrossingEvent`. If that one frame says "truck" for a car, the per-class counts (FR-8) are wrong, even though the crossing itself is right.

## Decision
- While processing, the pipeline counts class names per track ID over every processed frame where the track appears (`Counter[str]` per track).
- After the video ends, `events.apply_majority_class()` replaces each event's `class_name` with its track's majority class: the whole life of the track, before AND after the crossing.
- Tie: the class seen first wins (`Counter.most_common` is stable). The same rule is used by `track_stats.summarize_tracks` through `events.majority_class`, so M3 stats and M4 counts agree.
- Live counts drawn in the video show only directions and total (`Counts.overlay()`). The final class is not known while the video runs, so a live per-class counter could disagree with the final result.
- `LineCounter` and `CrossingEvent` do not change (ADR-0004).

## Alternatives considered
- Class at the crossing frame: what we had. One flickering frame decides the class.
- Majority over a window around the crossing (e.g. +-0.5 s): less memory, but the crossing moment is often where boxes are biggest and most stable anyway; a whole-life vote uses more evidence for the same code.
- Confidence-weighted vote: maybe better, but harder to explain and to test; revisit only if M5 shows class errors.
- Majority vote inside `LineCounter`: it would need future frames, and it would mix class logic into the pure crossing logic.

## Trade-offs and consequences
- Per-class counts are only final at the end of the run; the UI must show them after processing (fine for an offline pipeline).
- Memory: one small Counter per track ID (a few hundred per minute of video). No per-frame history needed.
- An ID switch (M3: #9 -> #62) splits one vehicle's votes across two tracks; each track still gets the majority of its own frames.
