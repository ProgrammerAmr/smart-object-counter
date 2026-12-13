# Milestones (target: first demo in ~4-5 focused hours)

Each milestone: own branch, tests, review by owner, explanation, 2-3 quiz questions.

| # | Goal | Acceptance criteria | ~Time |
|---|---|---|---|
| M0 | Scaffold | Folder layout, requirements.txt pinned, pytest runs, CLAUDE.md in place | 20 min |
| M1 | Counting logic, pure Python | `LineCounter` passes tests: crossing both directions, no double count, touching line without crossing, crossing outside the segment, two objects at once | 50 min |
| M2 | Detector on a clip | Script prints detections for 100 frames of a sample video; FPS measured and recorded | 40 min |
| M3 | Tracking | Track IDs drawn on frames; ID stability visually checked on a sample; ADR-0002 confirmed or changed | 40 min |
| M4 | Pipeline + annotated video | `pipeline.run()` returns events and an H.264 video that plays in a browser | 60 min |
| M5 | CSV + evaluation | CSV export; hand-counted ground truth compared against output, error % recorded | 30 min |
| M6 | Streamlit UI | Upload, draw line, choose classes, run, see video and counts, download CSV | 60 min |
| M7 | Wrap-up | README with run steps, limitations measured on real clips, short architecture walkthrough for the team | 30 min |

Out of scope until M7 is done: live camera, multiple lines, segmentation, Docker, deployment.
