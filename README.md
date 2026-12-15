# smart-object-counter
Smart vehicle counter: YOLO detection + tracking + line-crossing counts (university CV project)

License: AGPL-3.0-only (see `LICENSE` and `docs/adr/0006-agpl-licensing.md`).

## Setup (CPU-only)
Needs Python 3.10+. The venv lives outside the repo.

```bash
python3 -m venv ~/venvs/smart-counter
~/venvs/smart-counter/bin/pip install -r requirements.txt
```

`requirements.txt` pulls the **CPU-only** PyTorch build from `https://download.pytorch.org/whl/cpu` (see the comment at its top and ADR-0007). Check:

```bash
~/venvs/smart-counter/bin/python -c "import torch; print(torch.__version__)"   # ends in +cpu
```

## Run the tests
```bash
~/venvs/smart-counter/bin/python -m pytest -q
```

## Try the detector (M2)
Download the sample clip as described in `docs/samples.md` to `data/sample.mp4`, then:

```bash
~/venvs/smart-counter/bin/python scripts/run_detector.py data/sample.mp4 --frames 100
```

The first run downloads `yolo26n.pt` to `data/models/` (gitignored). Measured speed: `docs/06-benchmarks.md`.

## Count vehicles crossing a line (M4)
```bash
~/venvs/smart-counter/bin/python scripts/run_pipeline.py data/sample.mp4 \
    --line 200,560,1080,560 --seconds 20
```
- `--line x1,y1,x2,y2`: the counting segment from A to B, in pixels of the original video. The video shows an arrow: a crossing in the arrow's direction is `A->B`, the other way is `B->A`.
- `--step N`: process every Nth frame (default 1 = every frame, ADR-0009; 2 or 3 is faster but can miss fast vehicles). `--classes car,truck` limits the classes. `--seconds` processes only the start.
- `--csv PATH`: also write the crossing events as CSV (`frame_index,time_s,track_id,class_name,direction`; class = the track's majority class).
- Output: an H.264 MP4 in `data/outputs/` that plays in Chrome and Firefox (ADR-0008), plus a printed report (counts per direction and class, events, track stats, possible duplicates).

**Where to draw the line:** in the **lower third** of the frame, across the lanes you want to count, where vehicles are big and separated. In M3, all ID switches happened in the far, dense top of the image (docs/06), and an ID switch right at the line can count one vehicle twice. Avoid places where vehicles stop on the line (queues) or where they are hidden behind others.

"Possible duplicates" in the report are clues only (two different track IDs crossing within 0.5 s with overlapping boxes); check them in the video.

## Run the app (M6)
```bash
/home/amor/venvs/smart-counter/bin/streamlit run app/streamlit_app.py
```
Then open http://localhost:8501 in the browser.

1. **Upload** an MP4 (max 200 MB, Streamlit's default limit). Files are saved in `data/uploads/`.
2. **Line:** click two points on the first frame (1st = A, 2nd = B), or type the 4 numbers (pixels of the original video). The arrow on the preview shows the **A->B** direction: a vehicle crossing in the arrow's direction counts as A->B, the other way as B->A. See "Where to draw the line" above.
3. **Settings:** classes; display confidence (hides boxes in the video only, never changes counting); frame step (1 = every frame; 2-3 is faster but can miss fast vehicles, ADR-0009); "first N seconds" (0 = whole video).
4. **Run:** progress and live FPS, then the annotated video, the counts per direction and class, and a CSV download. Outputs are saved in `data/outputs/ui/`.

Works offline once `data/models/yolo26n.pt` exists. To reproduce M5 in the app: `data/sample.mp4`, line A=(200, 560), B=(1080, 560), step 1, first 30 s gives A->B 0, B->A 25.

Tests: `pytest -m "not slow"` skips the end-to-end app test, which runs the real model (~75 s).

## Run the API (M8, v2)
An HTTP API for the Flutter Web app (M9). Contract: `docs/02-architecture.md` ("HTTP API for Flutter Web"); design: ADR-0011, ADR-0014. Start it **from the repo root** (so the `api` package can be imported):

```bash
cd ~/Projects/smart-object-counter
/home/amor/venvs/smart-counter/bin/uvicorn api.main:app --port 8000
```
Interactive docs (try every endpoint in the browser): http://localhost:8000/docs

Example with curl (the sample clip, the M5 line, first 30 s):
```bash
curl -F "file=@data/sample.mp4" http://localhost:8000/videos                   # -> {"video_id": "...", "width": 1280, ...}
curl -o first.jpg http://localhost:8000/videos/<video_id>/first-frame
curl -H "Content-Type: application/json" \
     -d '{"line": {"a": {"x": 200, "y": 560}, "b": {"x": 1080, "y": 560}}, "frame_step": 1, "max_seconds": 30}' \
     http://localhost:8000/videos/<video_id>/jobs                               # -> {"job_id": "..."}
curl http://localhost:8000/jobs/<job_id>                                       # poll until "status": "completed"
curl -o counted.mp4 http://localhost:8000/jobs/<job_id>/video
curl -o events.csv  http://localhost:8000/jobs/<job_id>/events.csv
```
- One job at a time (a second one gets 409 until the first ends). Files go to `data/jobs/` (never deleted automatically); job records live in memory and are lost when the server stops.
- CORS allows only `http://localhost:8080` (Flutter's dev server). `curl` and `/docs` are not affected.
- Tests: `pytest tests/test_api.py -m "not slow"` (fake detector, seconds); `-m slow` runs the real model through HTTP (~1.5 min).

## Run the Flutter app (M9, v2)
A Flutter Web front end with the same steps as the Streamlit app, talking to the API above over HTTP only. Design: ADR-0011, ADR-0015.

Needs **Flutter 3.50.1** (stable, Dart 3.14.0), installed outside the repo; `flutter --version` must show it, and `flutter doctor` must list Chrome. Do not `flutter upgrade` during v2.

```bash
# terminal 1: the API (repo root)
cd ~/Projects/smart-object-counter
/home/amor/venvs/smart-counter/bin/uvicorn api.main:app --port 8000

# terminal 2: the app
cd ~/Projects/smart-object-counter/flutter_app
flutter pub get
flutter run -d chrome --web-port 8080
```
- The port must be **8080** and the page must be opened as **http://localhost:8080** (not `127.0.0.1`): the API's CORS rule allows only that origin. Otherwise the app says "Cannot reach the API".
- Another API address: `flutter run -d chrome --web-port 8080 --dart-define=API_BASE_URL=http://localhost:9000`.
- Tests (Dart VM, no browser or server): `cd flutter_app && flutter analyze && flutter test`.
- Manual browser check:
  1. Upload `data/sample.mp4`. Tap A and B, also with the window made narrow and wide: taps on the dark bars do nothing.
  2. Type the M5 line (200, 560) -> (1080, 560), frame step 1, first 30 s, then Start. Expected: A->B 0, B->A 25, as in M5/M6/M8.
  3. Play the video and drag the seek bar: the DevTools Network tab shows `206`.
  4. "Download events CSV" saves `events.csv`.
  5. Stop the API: you get a clear message. A second Start from another tab while a job runs gives the 409 message.

## Measure accuracy against a hand count (M5)
1. `scripts/render_line_only.py eval/ground_truth/sample.json` writes a video with only the line, the arrow and a timestamp.
2. Count by hand with the guide in `eval/README.md` and fill in the JSON.
3. `scripts/evaluate.py eval/ground_truth/sample.json` runs the counter with the same line and prints system vs hand count per direction (and per class / 10 s window, if counted), the error, and the NFR-1 verdict.

Method and limits: ADR-0012. Results: `docs/06-benchmarks.md` (M5).
