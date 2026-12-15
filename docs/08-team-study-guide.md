# Team study guide

For the oral exam. Every team member should be able to give the 5-minute explanation and answer any question below. If an answer is not clear, read the linked doc and the code it names.

## 1. The project in 5 minutes

1. **Problem (30 s).** Count vehicles that cross a line in a traffic video, per direction and per class, on a normal laptop without a GPU. Compare with a person's count.
2. **Pipeline (1 min).** For every frame: YOLO **detects** vehicles (boxes + class + confidence). ByteTrack **tracks** them (same ID for the same vehicle across frames). Our `LineCounter` **counts**: it takes the bottom-center of each box, checks which side of the line it is on, and emits an event when a vehicle moves to the other side steadily. Then we draw the overlay, write an H.264 video, and export a CSV.
3. **The counting rules (1 min).** Signed distance to the line (cross product / length) gives the side in pixels. A 10 px **buffer band** around the line = "side unknown" (stops jitter). **Debounce**: the new side must be seen in 2 consecutive processed frames. **Segment check**: the path must cross the drawn segment, not its extension. Every genuine crossing counts, both directions.
4. **Architecture (1 min).** One core package `src/counter/` with no UI code. Streamlit imports it directly. Flutter Web talks to a thin FastAPI adapter over HTTP, which calls the same `pipeline.run()`. Tests enforce the import rules.
5. **Results (1 min).** On the easy clip: 25 counted vs 25 by hand (0 % total), but per 10 s window there are errors that cancel out (one confirmed duplicate box). On a fast clip: 8/8 at step 1, 7/8 at step 3, so the default is step 1. 30 s of 720p in 77 s on CPU (on 2026-12-15).
6. **Honest limits (30 s).** No held-out test clip: `sample` was the NFR-1 clip, `highway` chose the frame step, so generalization to new videos is **not measured**. Duplicate boxes, ID switches near the line, speed that varied 4.5x for an unknown reason (docs/07).

## 2. Glossary

| Term | Plain meaning | Where in the project |
|---|---|---|
| Detection | Finding objects in ONE image: a box, a class and a confidence for each | `detector.py` (YOLO) |
| Tracking | Linking detections across frames so the same vehicle keeps the same ID | ByteTrack inside `model.track()` |
| ByteTrack | A tracker that predicts each track's next box (Kalman filter) and matches in two rounds: high-score boxes first, then low-score boxes, so a partly hidden car keeps its ID | docs/11, ADR-0002 |
| IoU | Intersection over Union: overlap area / combined area of two boxes, 0 to 1 | tracker matching; `events.iou` for duplicate clues |
| NMS | Non-Maximum Suppression: removes boxes that overlap a better box of the same object | classic YOLO post-processing |
| End-to-end model | A model that outputs final boxes directly, without a separate NMS step. YOLO26 is built this way (`end2end: True` in ultralytics 8.4.237 `cfg/models/26/yolo26.yaml`, checked in M7) | `yolo26n.pt`. Duplicate boxes still happen (docs/07 L2) |
| Confidence | The model's score (0-1) that a box really is that class | used by ByteTrack; `display_conf` only hides boxes |
| Anchor point | The point of the box we test against the line: bottom-center, where the wheels touch the road | `counting.bottom_center` |
| Hysteresis | A band around a threshold where the state does not change, so small noise can't flip it | the 10 px buffer band |
| Debounce | Accept a change only after it is seen several times in a row | `confirm_frames = 2` |
| frame_step | Process every Nth frame (1 = all). Faster, but vehicles move further between processed frames | `pipeline.run`, ADR-0009 |
| H.264 | The video codec browsers play (with yuv420p pixels) | `video_io.H264Writer`, ADR-0008 |
| CORS | Browser rule: a page from one origin (`localhost:8080`) may call another origin (`localhost:8000`) only if that server allows it | `api/main.py` |
| HTTP Range / 206 | The browser asks for part of a file (`Range: bytes=...`); the server answers 206 Partial Content. Needed to seek in a video | `FileResponse` in the API |
| REST status codes | 200 OK, 201 Created, 400 bad input, 404 not found, 409 conflict, 422 validation error (we map it to 400) | docs/02 API |
| setState | Flutter: tells the framework the widget's data changed, so it rebuilds the screen | `counter_screen.dart` |
| Future | Dart: a value that arrives later (e.g. an HTTP answer); `await` waits for it without freezing the UI | `api_client.dart` |

## 3. Likely examiner questions, with short answers

### Computer vision / ML
1. **Why YOLO nano?** It is small enough for a CPU: 30.6 ms per frame for `detector.track()` alone on our laptop, on AC (docs/06, M5 re-check; 136-141 ms in M2 under the slow condition). Bigger models are more accurate but slower (ADR-0002).
2. **Did you train a model?** No. COCO-pretrained weights, classes car, motorcycle, bus, truck (ids 2, 3, 5, 7).
3. **What is the difference between detection and tracking?** Detection works on one frame; tracking connects detections over time with stable IDs. Counting needs IDs.
4. **Why does ByteTrack keep low-confidence boxes?** A partly hidden car gets a low score; the second matching round uses those boxes to keep its ID alive.
5. **Why is the model's `conf` left at 0.1, while the UI has a confidence slider?** ByteTrack needs the low boxes. The slider (`display_conf`) only hides boxes in the video; it never changes counting.
6. **Where did tracking fail?** In M3: two ID switches, both in the far, dense top of the image. So the line goes in the lower third.

### Counting logic
7. **How do you know which side of the line a point is on?** The 2D cross product of (B - A) and (P - A), divided by |B - A|: the sign is the side, the value is the distance in pixels.
8. **Why divide by the line length?** So the distance is in pixels, and the 10 px buffer means the same for any line length or angle.
9. **What do the buffer and the debounce each stop?** The buffer stops tiny jitter on the line; the debounce stops one noisy frame outside the buffer.
10. **Why count `update()` calls and not frame numbers?** With frame skipping (0, 3, 6, ...) "frame + 1" never happens, so nothing would be confirmed (ADR-0003 amendment).
11. **What if a car crosses beside the drawn segment?** The segment check (`0 <= t <= 1`) fails: no event, but the side is updated.
12. **What if a car crosses, turns and crosses back?** Two events, opposite directions. We count every genuine crossing.
13. **Why is a car first seen inside the buffer not counted?** We don't know where it came from; its first side outside the buffer becomes its starting side.

### Software design
14. **Why separate the core from the UI?** So the counting is unit-testable without a UI, and we could add a second front end (Flutter) without touching CV code (ADR-0001, ADR-0011).
15. **How do you prove the separation holds?** `tests/test_architecture.py` reads every file's imports with `ast` and fails if the core imports Streamlit/FastAPI, or `app/`/`api/` import cv2/ultralytics.
16. **Why one new `Detector` per video?** `persist=True` keeps tracker state; reusing it would carry old IDs into the next video.
17. **Why is the class decided after the run?** Classes flicker (car/truck) per frame; the majority class over the whole track is more stable (ADR-0010).
18. **What is an ADR and give one example?** A short record of a decision with alternatives. ADR-0009: default `frame_step` 3 was changed to 1 after M5 measured a missed fast van.

### Testing and evaluation
19. **How do you test without a model?** A fake detector (`detector_factory`) and tiny generated videos. 278 fast tests run in ~5 s; 2 slow tests use the real model.
20. **How was accuracy measured?** A person counted blind on a video with only the line, per direction and per 10 s window; `evaluate.py` compares (ADR-0012).
21. **Your total error is 0 %. Is the system perfect?** No. Per window the errors are -2 / -1 / +3; misses and extras cancel. At least 4 of 25 events are wrong.
22. **Is your result valid for new videos?** Not proven. `sample` was our NFR-1 clip and was seen during development; `highway` was used to choose the frame step. There is **no held-out test clip**, so generalization is not measured.
23. **Is NFR-2 met?** Yes on 2026-12-15: 77 s for 30 s at step 1 in M5 (power state not recorded), and ~80 s again in M7 on AC. Earlier runs were 4.5x slower for an unknown reason; then step 1 would fail.

### Web / API
24. **Why FastAPI between Flutter and Python?** Dart cannot import Python. The API is a thin adapter over `pipeline.run()`, no CV logic.
25. **Why does the job run in a thread, and how do you avoid two jobs at once?** A run takes over a minute; the request must return at once. A lock covers "is one running?" + "add the job", so two requests can't both start one.
26. **Why does the page have to be opened at `localhost:8080`, not `127.0.0.1:8080`?** CORS allows exactly the origin `http://localhost:8080`; `127.0.0.1` is a different origin.

### Flutter
27. **How is a tap mapped to video pixels?** The frame is shown with `BoxFit.contain`: subtract the letterbox offset, divide by the scale, round, clamp; taps on the bars are ignored.
28. **How does polling work and when does it stop?** An `await` loop: GET the job, wait 1 s, repeat. It stops on `completed`, `failed`, any error, when the page is gone (`mounted`), or when a new job replaces it.
29. **Why `setState` and not Provider/Bloc?** One page, little state; `setState` is enough and easy to explain (ADR-0011).
