# Overview: Smart Object Counter

Start here. This page tells the story of the project in one read. Details are in the numbered docs.

## The problem
Traffic counts (how many vehicles pass a point, in which direction) are needed for planning and studies. They are usually done by a person with a clicker, or by hardware in the road. A person is slow and gets tired; hardware is expensive and fixed to one place. A recorded video is cheap. The question: can a computer count from the video, on a normal laptop without a GPU, and how close does it get to a person's count?

## Who it is for
- **Analyst:** uploads a traffic video, draws one line, gets counts per direction and per vehicle class, and a CSV.
- **Our team of 5 students:** must understand and explain every part (docs/04, docs/08).
- **Examiner / reviewer:** wants to see the method, the evidence and the limits (docs/01 §9, docs/06, docs/07).

## What it does
1. Read the video frame by frame.
2. **Detect** vehicles in each frame (YOLO, a pretrained neural network).
3. **Track** them: give each vehicle an ID that stays the same across frames (ByteTrack).
4. **Count** with our own logic: when a vehicle's bottom-center point moves from one side of the line to the other, steadily, it is one crossing (A->B or B->A).
5. Write an annotated video (boxes, IDs, line, live counts) that plays in a browser, and a CSV with one row per crossing.

Two user interfaces share one core: **Streamlit** (v1, the main demo) and **Flutter Web + a FastAPI HTTP API** (v2, optional portfolio extension). A command line exists too.

## Scope
| In scope | Out of scope (and why) |
|---|---|
| Recorded video files (MP4), offline processing | Live camera: real-time on CPU is not realistic (docs/07) |
| One straight counting line | Several lines, polygon zones: later (docs/07) |
| Car, motorcycle, bus, truck (COCO pretrained) | Custom-trained models, people, other classes |
| CPU-only laptop, localhost | GPU code paths, cloud, Docker, accounts, databases |
| Accuracy measured against a hand count | Speed estimation, number plates |

## How we built it (the SDLC story)

```mermaid
flowchart LR
    R["Requirements<br/>docs/01"] --> A["Architecture<br/>docs/02"]
    A --> D["Decisions<br/>docs/adr (16 ADRs)"]
    D --> M["Milestones M0-M9<br/>docs/03, one branch + PR each"]
    M --> E["Evaluation<br/>docs/06, eval/"]
    E -->|results change decisions, e.g. frame_step 3 to 1| D
```

1. **Requirements** (docs/01): problem, users, functional (FR-1..11) and non-functional requirements (NFR-1 accuracy <= 10 % error on an easy clip, NFR-2 30 s of video in <= 3 min on CPU, ...).
2. **Architecture** (docs/02): a core package with no UI code, front ends on top. The counting logic is pure Python so it can be unit-tested without a video.
3. **ADRs** (docs/adr/README.md): every important choice written down with its alternatives (library, tracker, counting rules, license, video codec, frame step, ...).
4. **Milestones** (docs/03): small steps, each on its own branch `mN-name`, with tests, merged by the owner through a pull request.
5. **Evaluation** (docs/06): speed and accuracy measured on real clips, with a blind hand count. Results fed back into decisions: M5 measured that skipping frames misses fast vehicles, so the default changed from 3 to 1 (ADR-0009).

## What each milestone delivered
Dates are Cairo time (UTC+2). Full list: [CHANGELOG.md](../CHANGELOG.md).

| Milestone | PR | Delivered |
|---|---|---|
| Docs | #1 | Requirements, architecture, milestones, first ADRs |
| Design | #2 | Tracking concepts, counting algorithm spec (docs/05), ADR-0002..0004 |
| M0 Scaffold | #3 | `src/` layout, editable install, pytest |
| M1 Counting logic | #4 | `types.py`, `LineCounter` (pure Python), 19+ tests from the spec |
| Docs | #5 | ADR-0005 (editable install), ADR-0006 (AGPL-3.0), LICENSE |
| M2 Detector | #6 | YOLO + ByteTrack adapter, CPU speed benchmark |
| M3 Tracking check | #7 | Annotated tracking video, track statistics, owner's visual check; ByteTrack defaults kept |
| M4 Pipeline | #8 | `pipeline.run()`, browser-playable H.264 video, frame step, majority class |
| Docs | #9 | v2 plan: Flutter Web + thin FastAPI (ADR-0011) |
| M5 CSV + evaluation | #10 | CSV export, blind hand count tools, NFR-1 pass on `sample`, default step changed to 1 |
| M6 Streamlit UI | #11 | Upload, click line, settings, run, video, counts, CSV |
| M8 FastAPI (v2) | #12 | 6 endpoints, one job thread, 400/404/409, CORS, Range |
| M9 Flutter Web (v2) | #13 | Flutter app with the same steps as Streamlit, 55 Dart tests |
| M6.5 Polish | - | Cancelled (no time); items moved to docs/07 |
| M7 Wrap-up | #14 | This documentation set, shared constants cleanup (ADR-0016) |

## Results in three lines
- **Accuracy (NFR-1):** 25 of 25 on the easy clip's total (0 % error), but per 10 s window there are errors that cancel out. 8 of 8 on a faster clip at the default step. No held-out test clip, so performance on new videos is **not measured** (docs/06).
- **Speed (NFR-2):** 30 s of 720p in 77 s on this laptop (M5, 2026-12-15; ~80 s again in M7 on AC). Earlier runs were ~4.5x slower for an unknown reason (docs/06).
- **Tests:** 278 fast pytest tests + 2 slow end-to-end tests with the real model + 55 Flutter tests, all green at M7.

## Reading order
- New team member: this page -> README -> docs/02 -> docs/05 -> docs/04 -> docs/08.
- Examiner: this page -> docs/01 §9 (traceability) -> docs/06 summary -> docs/07.
- Recruiter: README -> this page -> docs/10.

All docs: [01 requirements](01-requirements.md) · [02 architecture](02-architecture.md) · [03 milestones](03-milestones.md) · [04 module guide](04-module-guide.md) · [05 counting algorithm](05-counting-algorithm.md) · [06 benchmarks](06-benchmarks.md) · [07 limitations and future work](07-limitations-and-future-work.md) · [08 team study guide](08-team-study-guide.md) · [09 troubleshooting](09-troubleshooting.md) · [10 development workflow](10-development-workflow.md) · [11 tracking concepts](11-tracking-concepts.md) · [ADR index](adr/README.md) · [sample videos](samples.md)
