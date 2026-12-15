# Smart Object Counter: Requirements (v0.2)

Status: AGREED for MVP on 2026-12-13, pending review. Nothing here is implemented yet.

## 0. Decisions taken in discovery

- Use case for MVP: **vehicle counting** (car, truck, bus, motorcycle) from a fixed camera.
- Test videos: public traffic videos from the internet (license-checked, short clips).
- Hardware: team laptops have weak/old GPUs -> **MVP must run on CPU**; Colab/Kaggle only for experiments, not for the app.
- Time budget: first demo in ~4-5 focused hours; team extends it within a day.
- Processing mode: **offline** (process the uploaded file, then show results), not real-time.

## 1. Problem statement

Counting how many vehicles or people pass a point (a road lane, a shop door) is
usually done by hand or with dedicated hardware (induction loops, IR beam
counters). Manual counting is slow and error-prone; hardware is expensive and
fixed to one spot. A camera plus a pretrained detector can do the same from
ordinary video, if it can (a) find the objects, (b) know that the object in
frame 120 is the same one as in frame 119, and (c) decide exactly once when it
crossed a line.

## 2. Users and use cases

| Actor | Goal |
|---|---|
| Analyst (main user) | Upload a recorded video, mark a counting line, get counts per class and a CSV. |
| Instructor / evaluator | See a live demo and inspect how the counting decision is made. |

Primary use case UC-1: "Count objects crossing a line in a recorded video."
1. User uploads a video file.
2. App shows the first frame.
3. User draws one line on it and picks object classes (e.g. car, person).
4. User starts processing; a progress indicator is shown.
5. App shows the annotated video (boxes, track IDs, line, live counters).
6. App shows final counts (in / out per class) and offers a CSV download.

## 3. Functional requirements (MVP)

| ID | Requirement | Priority |
|---|---|---|
| FR-1 | Accept an uploaded video (MP4; others later). | Must |
| FR-2 | Let the user define one counting line on a frame of the video. | Must |
| FR-3 | Let the user select which classes to count from a fixed list (COCO subset). | Must |
| FR-4 | Detect objects of the selected classes in every processed frame using a pretrained model. | Must |
| FR-5 | Assign a persistent ID to each object across frames (tracking). | Must |
| FR-6 | Record every genuine crossing as an event with direction (A->B or B->A); jitter near the line must not create events (ADR-0003). Report counts per direction and total. | Must |
| FR-7 | Produce an annotated output video viewable in the browser. | Must |
| FR-8 | Show total counts per class and direction. | Must |
| FR-9 | Export a CSV of crossing events (timestamp, frame, track_id, class, direction). | Must |
| FR-10 | Let the user adjust a display confidence threshold. In the MVP it hides low-confidence boxes in the annotated video only; it never changes tracking or counting. | Should |
| FR-11 | Show processing progress and FPS. | Should |

## 4. Non-functional requirements

| ID | Requirement | Target |
|---|---|---|
| NFR-1 Correctness | Counts on a hand-counted test clip close to ground truth. | error <= 10% on an easy clip (clear view, light traffic); harder clips measured and documented, not required to pass |
| NFR-2 Performance | Process a short clip on a CPU-only laptop in acceptable time. | 30 s of 720p video in <= 3 min (i.e. >= ~5 FPS processed) |
| NFR-3 Portability | Runs on Ubuntu and Windows, no GPU required. | |
| NFR-4 Understandability | CV core usable without the UI; every module documented (purpose, I/O, tests). | |
| NFR-5 Reproducibility | One-command setup; pinned dependency versions. | |
| NFR-6 Offline | Works without internet once model weights are downloaded (for the demo). | |

## 5. Out of scope for MVP (planned later)

Live camera, multiple lines or polygon zones, segmentation, speed estimation,
custom-trained models, user accounts, databases, cloud deployment.

## 5a. v2 (optional): Flutter Web front end

Optional portfolio extension (ADR-0011, milestones M8-M9). **Not required for the university submission.**
Streamlit (M6) stays the MVP and the primary demo, and the Streamlit path must keep working unchanged.

| ID | Requirement | Priority |
|---|---|---|
| V2-1 | A Flutter Web app offers the Streamlit features through the HTTP API (docs/02): upload a video, show the first frame, draw the line, pick classes, set `frame_step`, start, show progress, play the annotated video, show counts, download the CSV. | Could |
| V2-2 | Flutter talks to Python only through the API. No CV or counting logic in Flutter or in the API. | Must (if v2 is built) |
| V2-3 | Runs locally: Flutter Web in Chrome on Ubuntu, API on the same laptop. No hosting. | Must (if v2 is built) |

## 6. Constraints

- Team of ~5 students with other commitments; every member must be able to explain the system.
- Pretrained models only for the MVP.
- The terms under which the application uses and distributes third-party code and model weights must be decided before they are integrated. Decided for Ultralytics in ADR-0006: the project complies with AGPL-3.0 (repo licensed AGPL-3.0-only). Publishing the repository is only one part of this; deployment is reviewed separately.

## 7. Key risks (to be resolved in Design)

| Risk | Why it matters | Mitigation idea |
|---|---|---|
| CPU-only laptops are slow | YOLO on CPU may run at only a few FPS. | Offline processing (not real-time), small model (nano), frame skipping, resize. Check hardware first. |
| ID switches and occlusion | Tracker gives a new ID to the same car -> double count. | Count on crossing of track's position history, test on hard clips, document limits. |
| Drawing a line in Streamlit | Streamlit has no native "draw on image" widget. | Click two points on first frame (component) or numeric sliders as fallback. Spike early. |
| Browser video playback | OpenCV's default codec (mp4v) often won't play in browsers. | Encode H.264 (e.g. via ffmpeg/imageio). Spike early. |
| License (Ultralytics = AGPL-3.0) | A public repo alone does not settle AGPL obligations (distribution, network use, weights). | Decided in ADR-0006: comply with AGPL-3.0 (LICENSE at repo root), so M2 can integrate Ultralytics. Review again before any deployment; Apache-2.0 detectors (RF-DETR N/S/M/L) remain the fallback. See ADR-0002, ADR-0006. |
| Hidden logic in libraries | If a library does the counting, the team can't explain it. | Write the line-crossing logic ourselves and test it. |
| Scope creep | Five people, limited time. | Strict MVP list above; everything else goes to backlog. |

## 8. Acceptance test (draft)

Given a ~30 s traffic video with a manually counted ground truth, when the user
draws a line across the lanes and selects "car", the app outputs counts within
NFR-1 tolerance, the annotated video plays in the browser, and the CSV has one
row per counted crossing.
