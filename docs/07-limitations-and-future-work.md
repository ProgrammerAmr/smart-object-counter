# Limitations and future work

Part 1 lists what does not work well, **with the evidence**. Part 2 ranks what could be done next. Measurements: docs/06 (one laptop, 2026-12-15).

## Part 1: Limitations

### Measured
| # | Limitation | Evidence | Effect |
|---|---|---|---|
| L1 | **No held-out test clip.** `sample` is the NFR-1 clip and was used during development; `highway` was used to choose `frame_step`. | docs/06 summary; M6.5 (which planned a held-out clip) was cancelled | How well the counter works on **new** videos is not measured. |
| L2 | **Duplicate boxes on one vehicle.** The detector sometimes outputs two overlapping boxes (e.g. `car` + `truck`); both get IDs and both can cross. | docs/06 M5: van counted twice at 29.05 / 29.20 s (IoU 0.90); M3: 27 of 35 short tracks were truck/bus boxes | Extra counts. On `sample` the 10 s windows are -2 / -1 / +3; the 0 % total hides it. |
| L3 | **Missed vehicles** in `sample` 0-10 s (2 missed), cause not located. | docs/06 M5 windows | Under-count; needs a frame-by-frame check. |
| L4 | **Fast vehicles at `frame_step` > 1.** At step 3 on 30 fps traffic a vehicle moves ~0.5 box heights between processed frames; the tracker loses it. | docs/06 M5: `highway` step 3 = 7/8, van at 24.46 s missed | Default is step 1; steps 2-3 are faster but risky on fast traffic. |
| L5 | **Speed varies ~4.5x, cause unknown.** | docs/06: M4 5.35 FPS vs M5 22.3 FPS, same command and code | If the slow condition returns, step 1 fails NFR-2 (~336 s for 30 s). |
| L6 | **ID switches near the line** can lose a crossing. | docs/05 §5a example 3a (logic); docs/06 M3: 2 switches seen, both in the far top region | Put the line in the lower third, where vehicles are big and separated. |
| L7 | **Small evaluation.** 25 vehicles (`sample`), 8 (`highway`); one person counted. | docs/06 M5 | One vehicle = 4 % or 12.5 %. Numbers move a lot. |

### Known by design (not measured as errors)
- **One straight line, one direction pair.** No zones, no several lines.
- **Vehicle first seen inside the buffer** gets its side only after leaving it; a vehicle that appears on the line can be missed (docs/05 §5).
- **Parameters in pixels and processed frames** (`buffer_px` 10, `confirm_frames` 2, `forget_after_frames` 60): their meaning changes with resolution, fps and step. Not scaled automatically.
- **Camera must be fixed.** A moving camera moves the line relative to the road (`highway` drifts ~2 px/s; harmless there, docs/samples.md).
- **CPU only, offline.** Not real time (about 20 processed FPS at best on this laptop, docs/06).
- **API:** one job at a time; no cancel; records lost on restart; files never deleted; no upload size limit (localhost only).
- **Flutter:** the whole video is read into browser memory before upload; must be opened at `http://localhost:8080` (CORS).
- **Portability:** run only on Ubuntu. Windows not verified (NFR-3). A fresh install from `requirements.txt` was not re-tested in M7.

## Part 2: Future work, ranked by value / effort

Value: how much it improves correctness or usability. Effort: S (hours), M (a day), L (days). "Won't do" = out of scope for this course.

| Rank | Item | Value | Effort | Course status | Notes |
|---|---|---|---|---|---|
| 1 | **Held-out test clip** (from M6.5): a new clip, hand-counted blind, never used for tuning | High (fixes L1) | S-M | recommended next | Same tools: `render_line_only.py`, `evaluate.py` |
| 2 | **Class-agnostic duplicate removal** in `detector.py`: drop the lower-confidence box when two boxes of any class overlap with IoU > ~0.7 | High (L2) | S | could do | Re-measure with the 10 s windows; does not explain the 2 misses (L3) |
| 3 | **Locate the `sample` errors** (L3): frame-by-frame check of the 0-10 s window and the close event pairs | Medium | S | could do | Needs per-vehicle timestamps in the hand count |
| 4 | **API v2.1 gaps** (ADR-0015): video duration / frame count in `POST /videos`; FPS and frames processed in `GET /jobs/{id}`; possible-duplicate warning; `GET /classes`; `display_conf` | Medium (Flutter = Streamlit) | S-M | could do | `GET /classes` also removes the Dart copy of the class table (ADR-0016) |
| 5 | **Re-count on line change without inference** (from M6.5): keep the tracked objects of a run, re-run only `LineCounter` for a new line | Medium (fast "what if") | M | could do | Memory: one list of objects per frame |
| 6 | **Bigger A/B labels** on the preview (from M6.5) | Low | S | could do | Cosmetic |
| 7 | **Cancel job** endpoint + button | Medium | M | could do | Needs a stop flag checked in the progress callback |
| 8 | **Cleanup of old files** (`data/uploads`, `data/outputs/ui`, `data/jobs`) by age | Low-Medium | S | could do | Today: by hand (README, docs/09) |
| 9 | **Record power state with every speed number**, find the cause of L5 | Medium | S | could do | `platform_profile`, AC/battery, load, temperature |
| 10 | Parameters in seconds instead of frames (scale by fps and step) | Medium | M | could do | ADR-0003 consequence |
| 11 | Multiple lines / polygon zones | Medium | M-L | won't do | Different feature (ADR-0003 alternatives) |
| 12 | Live camera / RTSP stream | Medium | L | won't do | Real-time on CPU unrealistic |
| 13 | GPU support | High speed gain | M | won't do | Target machines have no usable GPU (ADR-0007) |
| 14 | Docker image | Medium (reproducibility) | M | won't do | CLAUDE.md: no Docker unless a milestone asks |
| 15 | Hosting a demo | Medium (portfolio) | M | won't do | Needs an AGPL review and a "Source code" link (ADR-0006) |
