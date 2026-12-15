# Smart Object Counter

Upload a traffic video, draw a line, and get how many vehicles crossed it, in each direction and per class (car, motorcycle, bus, truck). It runs on a normal laptop without a GPU: YOLO finds the vehicles, ByteTrack follows them, and our own tested logic decides when one really crossed the line.

University computer-vision project (team of 5), built step by step with requirements, architecture decisions, tests and measured results. Start with [docs/00-overview.md](docs/00-overview.md).

## Screenshots

<!-- Images to be recorded by the owner. Use the highway clip, or blur/crop number plates. Never publish readable plates from data/sample.mp4 (docs/samples.md). -->
| File (to add) | What it should show |
|---|---|
| `docs/images/streamlit-results.png` | Streamlit after a run: annotated video frame with boxes, IDs, the yellow line and arrow, and the A->B / B->A / total metrics |
| `docs/images/streamlit-line.png` | Streamlit step 2: first frame with A, B, the arrow, and the 4 number inputs |
| `docs/images/flutter-results.png` | Flutter Web after a job: counts table, video player with seek bar, "Download events CSV" |
| `docs/images/demo.gif` | Short GIF (10-20 s): upload -> draw line -> run -> result, in either UI |

## Features
- Upload an MP4, draw the counting line by clicking two points (or typing pixel numbers).
- Choose classes, frame step (1-3), and "process only the first N seconds".
- Annotated output video that plays (and seeks) in the browser: boxes, track IDs, the line, live counts.
- Counts per direction (A->B, B->A), per class and total; CSV export with one row per crossing.
- Two front ends on one core: **Streamlit** (v1) and **Flutter Web + FastAPI** (v2). Plus a command line.
- Accuracy tools: blind hand count on a line-only video, comparison per direction and per 10 s window.

## Quick start (Ubuntu, CPU only)
Needs Python 3.10+ (tested with 3.12.3). The venv lives outside the repo.

**1. Setup**
```bash
git clone https://github.com/ProgrammerAmr/smart-object-counter.git ~/Projects/smart-object-counter
cd ~/Projects/smart-object-counter
python3 -m venv ~/venvs/smart-counter
~/venvs/smart-counter/bin/pip install -r requirements.txt
~/venvs/smart-counter/bin/python -c "import torch; print(torch.__version__)"   # must end in +cpu
```
`requirements.txt` takes PyTorch from the CPU-only index (ADR-0007) and installs our package in editable mode (ADR-0005).

**2. Sample video and model weights**
```bash
curl -L -o data/sample.mp4 https://videos.pexels.com/video-files/2103099/2103099-hd_1280_720_60fps.mp4
~/venvs/smart-counter/bin/python scripts/run_detector.py data/sample.mp4 --frames 5
```
The second command downloads `yolo26n.pt` to `data/models/` (needs internet once). After that everything works offline. Video source and license: [docs/samples.md](docs/samples.md).

**3a. Run the Streamlit app (v1)**
```bash
~/venvs/smart-counter/bin/streamlit run app/streamlit_app.py
```
Open http://localhost:8501. Upload `data/sample.mp4`, set A = (200, 560), B = (1080, 560), frame step 1, first 30 s, then Run. Expected: A->B 0, B->A 25.

**3b. Run the API + Flutter Web app (v2)**
Needs Flutter **3.50.1** (stable, Dart 3.14.0) with Chrome (`flutter doctor`).
```bash
# terminal 1, from the repo root
~/venvs/smart-counter/bin/uvicorn api.main:app --port 8000
# terminal 2
cd flutter_app && flutter pub get && flutter run -d chrome --web-port 8080
```
Open the app at exactly **http://localhost:8080** (not `127.0.0.1`: the API's CORS rule allows only this origin). API docs in the browser: http://localhost:8000/docs.

**3c. Run from the command line**
```bash
~/venvs/smart-counter/bin/python scripts/run_pipeline.py data/sample.mp4 --line 200,560,1080,560 --seconds 20
```
Prints counts, events and track stats; writes an H.264 video to `data/outputs/`. Options: `--step N`, `--classes car,truck`, `--csv PATH`.

**4. Tests**
```bash
~/venvs/smart-counter/bin/python -m pytest -m "not slow"   # 278 tests, ~5 s, no model
~/venvs/smart-counter/bin/python -m pytest -m slow         # 2 end-to-end tests with the real model, ~2.5 min
cd flutter_app && flutter analyze && flutter test          # 55 Dart tests
```

Problems? See [docs/09-troubleshooting.md](docs/09-troubleshooting.md).

## Usage tips
- **Where to draw the line:** in the lower third of the frame, across the lanes you want, where vehicles are big and separated. ID switches happened only in the far, dense top region (docs/06, M3). Avoid places where vehicles queue on the line.
- **Direction:** the arrow on the line shows A->B. A vehicle crossing in the arrow's direction counts as A->B, the other way as B->A.
- **Frame step:** 1 (default) processes every frame. 2-3 is faster but missed a fast vehicle on a 30 fps clip (ADR-0009).
- **"Possible duplicates"** in the results are clues (two IDs crossing within 0.5 s with overlapping boxes), not proof. Check those moments in the video.
- **API, more detail:** endpoints, status codes and a curl example are in [docs/02-architecture.md](docs/02-architecture.md#http-api-for-flutter-web-v2-adr-0011-adr-0014). One job at a time; records are lost when the API stops.

## Measured results
One laptop (Intel Xeon E-2176M, 6 cores, no GPU), 2026-12-15. Full tables and conditions: [docs/06-benchmarks.md](docs/06-benchmarks.md).

| What | Clip | Result | Where / when |
|---|---|---|---|
| NFR-1 accuracy (total error <= 10 %) | `sample`, 30 s, step 1 | 25 counted vs 25 by hand: 0 % (**pass**). Per 10 s window: -2 / -1 / +3 | docs/06 M5, hand count by the owner |
| Accuracy, fast traffic | `highway`, 28 s | step 1: 8 / 8; step 3: 7 / 8 (one fast van missed) | docs/06 M5 |
| NFR-2 speed (30 s of 720p in <= 180 s) | `sample`, 30 s, step 1 | 77 s, 23.2 processed FPS (**pass**); power state not recorded. Re-checked in M7 on AC: ~80 s | docs/06 M5, M7 |
| Same command, earlier | `sample`, 20 s, step 1 | 224 s, 5.35 FPS (would fail for 30 s); cause of the 4.5x gap unknown | docs/06 M4 |
| Tests | - | 278 fast + 2 slow pytest, 55 Flutter tests, all green | M7 (this PR) |

**Not measured:** a held-out test clip. `sample` was used during development and `highway` to choose the frame step, so how well it works on new videos is unknown.

## Limitations
Details and evidence: [docs/07-limitations-and-future-work.md](docs/07-limitations-and-future-work.md).
- No held-out test clip: generalization to new videos is not measured.
- Duplicate boxes on one vehicle can count it twice (confirmed once on `sample`).
- Frame step 2-3 can miss fast vehicles.
- Processing speed varied 4.5x between days; cause unknown.
- An ID switch right at the line can lose a count.
- One straight line only; fixed camera; recorded video only (not live); CPU only.
- API: one job at a time, no cancel, records lost on restart, files never deleted automatically.
- Tested only on Ubuntu; Windows not verified. A fresh install was not re-tested in M7 (the existing venv was used).

## Project structure
```
smart-object-counter/
├── src/counter/          core package: no UI code (ADR-0001)
│   ├── types.py          shared dataclasses (Point, Line, TrackedObject, CrossingEvent)
│   ├── constants.py      vehicle classes, allowed video suffixes (ADR-0016)
│   ├── counting.py       LineCounter: our crossing logic, pure Python
│   ├── detector.py       YOLO + ByteTrack -> TrackedObject (only ultralytics import)
│   ├── video_io.py       read frames, H.264 writer, first frame, JPEG
│   ├── annotate.py       draw boxes, IDs, line, arrow, counts
│   ├── events.py         majority class, counts, duplicate clues
│   ├── export.py         CSV
│   ├── evaluation.py     compare with a hand count (NFR-1)
│   ├── track_stats.py    tracker health statistics
│   └── pipeline.py       run(): wires everything
├── app/                  Streamlit UI (v1)
├── api/                  FastAPI adapter (v2)
├── flutter_app/          Flutter Web UI (v2): lib/, test/, web/
├── scripts/              CLI: run_pipeline, run_detector, check_tracking, measure_motion, render_line_only, evaluate
├── tests/                pytest (fast tests need no model; -m slow uses the real one)
├── eval/                 hand-counted ground truth (numbers only) + counting guide
├── configs/              ByteTrack variant used only for the M3 comparison
├── docs/                 documentation (below)
└── data/                 gitignored: models, clips, uploads, outputs, jobs
```

### What lives in `data/` and how to clean it
Only `data/.gitkeep` is tracked. `models/` (weights), `sample.mp4` and `clip2_download/` (test clips), `uploads/` and `outputs/ui/` (Streamlit), `outputs/` (scripts), `jobs/` (API). Nothing is deleted automatically. To free space (stop the API first):
```bash
rm -rf data/uploads/* data/outputs/ui/* data/jobs/*
rm -f data/outputs/*.mp4 data/outputs/*.csv
```
Table with every folder: [docs/02-architecture.md](docs/02-architecture.md#what-lives-in-data-gitignored-only-datagitkeep-is-tracked).

## Documentation
| Doc | For |
|---|---|
| [00 Overview](docs/00-overview.md) | The story: problem, scope, how we built it, milestones |
| [01 Requirements](docs/01-requirements.md) | FR/NFR, use cases, traceability matrix |
| [02 Architecture](docs/02-architecture.md) | Diagrams, modules, API contract, dependency rules |
| [03 Milestones](docs/03-milestones.md) | M0-M9 and their status |
| [04 Module guide](docs/04-module-guide.md) | Every file explained, with exam questions |
| [05 Counting algorithm](docs/05-counting-algorithm.md) | The counting spec and a worked example |
| [06 Benchmarks](docs/06-benchmarks.md) | Speed and accuracy measurements |
| [07 Limitations and future work](docs/07-limitations-and-future-work.md) | What doesn't work, what's next |
| [08 Team study guide](docs/08-team-study-guide.md) | 5-minute pitch, glossary, Q&A |
| [09 Troubleshooting](docs/09-troubleshooting.md) | Common errors and fixes |
| [10 Development workflow](docs/10-development-workflow.md) | How we worked, AI agents, owner decisions |
| [11 Tracking concepts](docs/11-tracking-concepts.md) | How ByteTrack works |
| [ADR index](docs/adr/README.md) | All 16 design decisions |
| [Sample videos](docs/samples.md), [eval/README.md](eval/README.md), [CHANGELOG](CHANGELOG.md) | Data sources, hand-count guide, history |

## License
**AGPL-3.0-only** (see `LICENSE`). Why: Ultralytics YOLO (code and pretrained weights) is licensed under AGPL-3.0, and using it requires the whole project to be AGPL-3.0 or an Ultralytics Enterprise License. We chose AGPL-3.0 (ADR-0006). This means anyone may use, change and share this code under the same license, and anyone who offers a changed version over a network must offer its source code too. This is a summary, not legal advice.
