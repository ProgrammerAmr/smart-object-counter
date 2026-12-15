# Milestones (target: first demo in ~4-5 focused hours)

Each milestone: own branch, tests, review by owner, explanation, 2-3 quiz questions.

| # | Goal | Acceptance criteria | ~Time | Status |
|---|---|---|---|---|
| M0 | Scaffold | Folder layout, requirements.txt pinned, pytest runs, CLAUDE.md in place | 20 min | done |
| M1 | Counting logic, pure Python | `types.py` + `LineCounter` implement docs/05-counting-algorithm.md and pass all tests listed there (19 after the M1 spec amendment); no third-party imports in counting.py | 60 min | done |
| M2 | Detector + tracker on a clip (unblocked: AGPL-3.0 licensing decided in ADR-0006) | `detector.py` runs YOLO + ByteTrack (`model.track`) and returns `TrackedObject`s; script prints tracked detections for 100 frames of a sample video; FPS measured and recorded (docs/06) | 40 min | done |
| M3 | Visual tracking check | Track IDs drawn on frames; ID stability visually checked on the sample clip; ADR-0002 confirmed or changed | 40 min | done |
| M4 | Pipeline + annotated video | `pipeline.run()` returns events and an H.264 video that plays in a browser | 60 min | in progress (waiting for owner review) |
| M5 | CSV + evaluation | CSV export; hand-counted ground truth compared against output, error % recorded | 30 min | planned |
| M6 | Streamlit UI | Upload, draw line, choose classes, run, see video and counts, download CSV | 60 min | planned |
| M7 | Wrap-up | README with run steps, limitations measured on real clips, short architecture walkthrough for the team | 30 min | planned |

Out of scope until M7 is done: live camera, multiple lines, segmentation, Docker, deployment.
