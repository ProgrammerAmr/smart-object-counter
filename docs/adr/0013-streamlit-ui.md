# ADR-0013: Streamlit UI: line input by clicks, model loaded per run, files under data/

- Status: accepted
- Date: 2026-12-15

## Context
M6 adds the Streamlit UI (FR-1..3, FR-7..11) on top of `pipeline.run()`. Before M6, Streamlit was not installed or pinned. Four questions had to be decided:
1. How does the user place the counting line (docs/02 risk 2: "verify a click-on-image approach works, fallback is 4 number inputs")?
2. How is the YOLO model loaded, given that Streamlit reruns the whole script on every click?
3. Where do uploads and outputs go?
4. How can the app reproduce the M5 numbers when `sample.mp4` is 60 s but the hand count covers only 0-30 s?

## Decision
- **Pins:** `streamlit==1.68.0` (latest, 2026-12-01) and `streamlit-image-coordinates==0.4.1` (MIT). Only these direct dependencies are pinned; Streamlit's own dependencies come with it. The install changed no existing package (`pip freeze` diff) and `pip check` was clean.
- **Line input = clicks + 4 number inputs (Option A).** Two clicks on the first frame set A then B (a 3rd click starts again). The 4 number inputs (video pixels) always stay visible: they hold the line that Run uses, the clicks only fill them in. If the component ever breaks, typing still works (Option B is built in).
  - Spike (M6, Streamlit 1.68.0, headless Chrome): Streamlit has no native image click (`st.image` has no `on_select`). The component returns **display** pixels plus the shown `width`/`height` and a `unix_time`. Real clicks at display (100, 50) and (500, 300) on the 1280x720 frame shown at 640x360 mapped to video (200, 100) and (1000, 600). The image rendered in correct colors.
  - Mapping (`ui_helpers.display_to_video`): scale per axis with the RETURNED shown size, round, clamp to the frame. No letterbox: the image keeps its aspect ratio, and the component's CSS has no `max-width`, so a fixed width never gets squeezed (a narrow window scrolls).
  - The component returns its last click again on every rerun, so a click counts only if its `unix_time` is new (`is_new_click`). Without this, one click would become A and B.
  - The component stays outside the settings form: inside a form, its value would only arrive when the form is submitted.
- **Model loaded per run, NOT with `st.cache_resource`** (owner decision, a deviation from the M6 brief). `pipeline.run()` builds a new `Detector` only when Run is pressed (~1 s from the local file, M5). The results are kept in `st.session_state`, so reruns (widget changes, CSV download) never touch the model. Reasons: one Detector per video (docs/02: `track(persist=True)` keeps ByteTrack state inside the model), and `cache_resource` is shared by every browser tab, so two tabs would share one tracker.
- **Settings in an `st.form`** (classes, display confidence, frame step, seconds, Run). Changing a setting does not rerun the script, so it cannot interrupt a run. The download button uses `on_click="ignore"` (no rerun at all).
- **"Process only the first N seconds" input** (0 = whole video) maps to `pipeline.run(max_seconds=...)` (owner decision). It reproduces the M5 setup (sample, 30 s) and speeds up demos on CPU.
- **Files:** uploads go to `data/uploads/<sha256 prefix>.mp4` (named by content: a rerun does not write the same file again, and user file names never reach the disk). Outputs go to `data/outputs/ui/counted_<video>_<timestamp>.mp4|.csv`, never to `/tmp` (the pipeline's default). Both are gitignored (`data/*`). The env var `COUNTER_DATA_DIR` moves both, for tests.
- **Upload size:** Streamlit's default limit, 200 MB per file, is kept (`server.maxUploadSize`). The 60 s 720p sample is 22 MB, so a few minutes of 720p fit. Change it only if a real clip needs more.
- **Validation in the core:** `pipeline.check_line()` (zero length, point outside the frame) runs inside `run()` before the model loads, so the UI, the scripts and M8's API share one rule. `video_io.read_first_frame()` (uses cv2) is in the core too: `app/` imports no CV library (ADR-0011; AST test `tests/test_architecture.py`).

## Alternatives considered
- **Number inputs only (Option B):** always works, but slow and error-prone (the user has to guess pixel values). Kept as the always-visible fallback.
- **streamlit-drawable-canvas 0.13.0:** draws a line directly, but it is a larger component, and its returned geometry needs more conversion. Two clicks are enough for one line.
- **Plotly/Altair chart with `on_select` as an image:** no extra component, but an image inside a chart is a hack, and plotly is not installed.
- **`st.cache_resource` for the model:** saves ~1 s per run, but it shares tracker state across runs and tabs (see above). Only worth it if model loading became slow.

## Trade-offs and consequences
- One extra small dependency (MIT, 20 KB frontend folder) maintained by one person (a Streamlit employee): last release 2026-08, repo active in 2026-12, 4 open issues (none confirmed on current versions). If it breaks, remove it, and the number inputs still work.
- **M8 note:** Streamlit 1.68.0 installs `starlette==1.10.0` and `uvicorn==0.57.0` into the same venv. M8 (FastAPI) must pin versions that are compatible with these, or Streamlit and the API cannot share one venv. Check with `pip check` in M8.
- The preview (A, B, arrow) is drawn by `annotate.draw()` at sizes made for the full video. Shown at 700 px, the arrow and the "A->B" label are small, but readable.
- A run blocks the user's session until it ends (~75 s for 30 s of the sample at step 1). Clicking outside the form (e.g. on the frame) during a run would rerun the script and stop the run. Acceptable for a single-user demo.
- Old uploads and outputs are never deleted automatically: clean `data/uploads/` and `data/outputs/ui/` by hand.
