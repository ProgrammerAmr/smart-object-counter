# Evaluation: hand-counted ground truth (M5)

We check the counter against a person's count (NFR-1: error <= 10 % on an easy clip). Method and limits: ADR-0012.

## Files
- `ground_truth/<clip>.json`: one per clip. Committed. **Numbers only**: no frames, no crops, no number plates.
- Videos stay in `data/` and are never committed (sources and licenses: docs/samples.md).

## Steps
1. Make the line-only video (line, A->B arrow and timestamp; no boxes, IDs or counts):
   ```bash
   ~/venvs/smart-counter/bin/python scripts/render_line_only.py eval/ground_truth/sample.json
   ```
   The same for clip 2: `eval/ground_truth/highway.json` (counts only the **near** carriageway, the road closest to the camera).
   The line and the seconds come from the JSON. To move the line, edit the JSON first, then render again.
2. Count by hand with the guide below. Fill in the JSON.
3. Compare:
   ```bash
   ~/venvs/smart-counter/bin/python scripts/evaluate.py eval/ground_truth/sample.json
   ```

## Counting guide
**Count blind.** Do not watch the counted videos (`counted_*`, `eval_*` in `data/outputs/`), and do not read the system's numbers, before you finish.

- Open `data/outputs/lineonly_<clip>.mp4` in VLC or mpv. Play at 0.5x. Near the line, step frame by frame (VLC: `e`; mpv: `.`).
- **When to count:** when the **bottom of the vehicle (the wheels, where it touches the road)** crosses the yellow line. Not the roof, not the shadow. (The counter uses the same point: the bottom-center of the box.)
- **Where:** only crossings between A and B. A vehicle that passes beside the segment does not count.
- **Directions:** count them **separately**. `A->B` = the direction of the arrow. `B->A` = the other way.
- **Windows:** keep a tally per 10 s, read from the timestamp at the bottom-left: 0-10 s, 10-20 s, 20-30 s. A vehicle belongs to the window where its wheels cross the line.
- **Unclear?** Still decide yes or no, and write the time in `unclear_s`. Examples: half hidden behind a truck; changes lane on the line; already on the line at 0 s; crosses in the last second.
- **Per class (optional):** car / truck / bus / motorcycle. Vans and pickups = car. If you use another rule, write it in the PR.
- Count each clip **twice** (or ask a teammate). If the two counts differ, watch the differences again.

## JSON fields
| Field | Required | Meaning |
|---|---|---|
| `clip`, `video_file`, `source_url` | yes | which video (`video_file` is relative to the repo root) |
| `seconds` | yes | how much of the clip, from 0 s |
| `nfr1_target` | no (default false) | `true` only for the easy clip NFR-1 is judged on |
| `line` | yes | `{"a": {"x", "y"}, "b": {"x", "y"}}` in original video pixels |
| `counts` | yes | `{"A->B": n, "B->A": n}`; `null` = not counted yet |
| `counts_by_class` | no | `{"car": {"A->B": n, "B->A": n}, ...}` |
| `window_s`, `windows` | no | window length (10) and `{"A->B": [n, n, n], "B->A": [n, n, n]}`, one number per window; each list must add up to `counts` |
| `unclear_s` | no | list of times in seconds to re-check |
| `counted_by`, `counted_on` | yes, when counted | who counted, and the date (YYYY-MM-DD) |
