# Architecture Decision Records (ADRs)

An ADR records one important decision: the problem, what we chose, the options we rejected, and the price we pay. Rule (CLAUDE.md): every important decision about a library, an algorithm or the structure gets one, written from [0000-template.md](0000-template.md). We do not delete or rewrite old decisions. We add an **amendment** with a date, or a new ADR that **supersedes** the old one.

| # | Title | Status | Decision in one line |
|---|---|---|---|
| [0001](0001-core-separated-from-ui.md) | Core separated from the UI | accepted | All CV and counting code lives in `src/counter/` with no UI imports; front ends call it. |
| [0002](0002-detector-and-tracker.md) | Ultralytics YOLO with its built-in ByteTrack | accepted, confirmed after M3 | `yolo26n.pt` + ByteTrack through `model.track(persist=True)`; defaults kept (`track_buffer` 30). |
| [0003](0003-event-based-line-crossing.md) | Event-based line crossing with hysteresis and debounce | accepted, **amended** (M1) | Count every genuine crossing; bottom-center anchor, buffer band 10 px, 2 consecutive `update()` calls, segment check. Amendment: "consecutive" = `update()` calls, not frame indices. |
| [0004](0004-tracker-agnostic-counting.md) | Counting consumes plain tracked objects | accepted | `types.py` dataclasses are the contract; only `detector.py` imports ultralytics. |
| [0005](0005-editable-install.md) | Editable install via `-e .` | accepted | `pip install -r requirements.txt` also installs our package in editable mode (src layout). |
| [0006](0006-agpl-licensing.md) | AGPL-3.0 licensing | accepted (re-review before any deployment) | The repo is AGPL-3.0-only, because Ultralytics code and weights are AGPL-3.0. |
| [0007](0007-cpu-only-pytorch.md) | CPU-only PyTorch | accepted | `requirements.txt` uses the PyTorch CPU index and pins `torch==2.15.0+cpu`. |
| [0008](0008-h264-writer-imageio-ffmpeg.md) | H.264 writer through imageio-ffmpeg | accepted | Pipe raw frames to imageio-ffmpeg's bundled ffmpeg (libx264, yuv420p, faststart) so browsers play the video. |
| [0009](0009-default-frame-step.md) | Default frame step | accepted, **amended** (M5) | Was 3 in M4 (speed); changed to **1** in M5 because step 3 missed a fast vehicle. |
| [0010](0010-class-per-track-majority-vote.md) | Class = the track's majority class | accepted | After the run, each event gets the most frequent class of its track (tie: first seen). |
| [0011](0011-two-front-ends.md) | Two front ends: Streamlit + Flutter Web via FastAPI | accepted | Streamlit imports the core; Flutter calls a thin FastAPI adapter over HTTP. One job at a time, in-memory records. |
| [0012](0012-accuracy-evaluation.md) | Accuracy evaluation | accepted | Blind hand count on a line-only video; count error per direction and per 10 s window; NFR-1 on the total. |
| [0013](0013-streamlit-ui.md) | Streamlit UI details | accepted | Line by clicks + number inputs; model loaded per run (no `cache_resource`); files under `data/`. |
| [0014](0014-fastapi-adapter.md) | FastAPI adapter details | accepted | `jobs.py` (lock + thread) and `main.py` (HTTP); 422 mapped to 400; order 404 -> 400 -> 409; Range from Starlette. |
| [0015](0015-flutter-web-app.md) | Flutter Web app | accepted (manual check passed 2026-12-15) | Flutter 3.50.1, 5 exact package pins, flat `lib/`, `setState`, injected fakes for tests; API gaps listed for later. |
| [0016](0016-shared-constants.md) | Shared constants module | accepted (M7) | Class table and video suffixes in one core module, `counter/constants.py`. |

## Superseded or amended
- **No ADR is fully superseded.**
- **ADR-0003** was amended in M1: debounce counts `update()` calls.
- **ADR-0009** was amended in M5: default step 3 -> 1. Its M4 text is kept as history.
- **ADR-0002** decisions on licensing were left open, then settled by **ADR-0006**.
- **ADR-0011** names the order change (v2 before M7) and, since M7, the cancelled M6.5.
