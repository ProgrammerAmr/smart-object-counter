# Troubleshooting

Common problems, what you see, why it happens, and the fix. Paths assume the repo at `~/Projects/smart-object-counter` and the venv at `~/venvs/smart-counter` (README).

## Python and setup

### `ModuleNotFoundError: No module named 'counter'` (or `ultralytics`, `streamlit`, ...)
- **Why:** you are using the system Python, not the venv; or the package was never installed.
- **Fix:** call the venv's programs by full path: `~/venvs/smart-counter/bin/python`, `.../bin/streamlit`, `.../bin/uvicorn`. Or activate it: `source ~/venvs/smart-counter/bin/activate` (`which python` must point into the venv). If it still fails: `~/venvs/smart-counter/bin/pip install -r requirements.txt` (this also installs our package with `-e .`, ADR-0005).

### `ModuleNotFoundError: No module named 'api'`
- **Why:** uvicorn was started outside the repo root; `api` is a package found from the current folder.
- **Fix:** `cd ~/Projects/smart-object-counter` first, then `~/venvs/smart-counter/bin/uvicorn api.main:app --port 8000`.

### torch is the CUDA build / install downloads several GB
- **Why:** `torch` came from PyPI instead of the CPU index.
- **Fix:** install only through `requirements.txt` (it has `--extra-index-url https://download.pytorch.org/whl/cpu` and `torch==2.15.0+cpu`, ADR-0007). Check: `python -c "import torch; print(torch.__version__)"` ends in `+cpu`.

## Model weights

### First run is slow or fails with a download error
- **Why:** `data/models/yolo26n.pt` does not exist yet; Ultralytics downloads it on the first run (needs internet once).
- **Fix:** run once with internet (e.g. `scripts/run_detector.py data/sample.mp4 --frames 5`). After that everything works offline (NFR-6; checked in M6 with a direct `run_counting` call and a dead proxy). The Streamlit page shows a note when the file is missing.

## Ports

### `address already in use` (8000, 8080 or 8501)
- **Why:** an old server is still running.
- **Find it:** `ss -ltnp | grep -E ':(8000|8080|8501)'` shows the program and its PID.
- **Fix:** stop that program (Ctrl+C in its terminal, or `kill <PID>`).
  - API: another port is fine. Start uvicorn with `--port 9000` and the Flutter app with `--dart-define=API_BASE_URL=http://localhost:9000`.
  - Flutter: must stay on **8080** (the only CORS origin). Free the port instead.
  - Streamlit: `streamlit run app/streamlit_app.py --server.port 8502` is fine.

## Flutter + API

### "Cannot reach the API ..." in the Flutter app
- **Why (one of these):**
  - (1) the API is not running;
  - (2) the page was opened at `http://127.0.0.1:8080` instead of `http://localhost:8080`, a different origin, so CORS blocks the call;
  - (3) Flutter was started on a port other than 8080;
  - (4) the API runs on another port and `API_BASE_URL` was not set.
  
  A browser shows a CORS block and a dead server the same way, so the message names both.
- **Fix:** start the API (README), run `flutter run -d chrome --web-port 8080`, open exactly `http://localhost:8080`. DevTools (F12) -> Console shows the CORS error if that is the cause.

### 404 "unknown video id" / "unknown job id" after restarting the API
- **Why:** job and video records live only in the API's memory (ADR-0011, ADR-0014). A restart forgets them; the files stay in `data/jobs/`, but the API no longer knows their ids.
- **Fix:** upload the video again in the app. The app stops polling on any error, including this 404.

### 409 "a job is already running"
- **Why:** one job at a time (CPU-only). There is no cancel.
- **Fix:** wait for it to finish, or stop and restart the API (this kills the running job and loses all records).

### Flutter version mismatch / analyzer errors about `material_ui` or the SDK
- **Why:** the app is pinned to **Flutter 3.50.1 (Dart 3.14.0)** (ADR-0015). Other versions may not resolve the exact package pins.
- **Fix:** `flutter --version` must show 3.50.1. Do not run `flutter upgrade`. Then `cd flutter_app && flutter pub get`.

### CSV download does nothing in Flutter
- **Why:** Chrome's popup blocker can block the new tab if it is not opened by a real click.
- **Fix:** click the button directly (this worked in the owner's test, 2026-12-15), or allow popups for `localhost:8080`. The CSV is also at `data/jobs/<job_id>/events.csv`.

## Video

### The output video does not play in the browser (black box, error, or only a download)
- **Why:** browsers play H.264 with yuv420p in MP4. Our pipeline writes exactly that (ADR-0008). The M3 tracking videos from `scripts/check_tracking.py` use OpenCV's `mp4v`, which browsers refuse.
- **Fix:** use the pipeline outputs (`run_pipeline.py`, the apps); open `check_tracking.py` videos in VLC or mpv. Check a file with `~/venvs/smart-counter/bin/python -c "import imageio_ffmpeg,subprocess; subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-i', 'FILE.mp4'])"`: it should say `h264` and `yuv420p`.

### Upload refused: "is not an MP4 file" or "Cannot read this video"
- **Why:** only `.mp4` / `.mpeg4` names are accepted (FR-1), and at least one frame must decode.
- **Fix:** convert with any tool to H.264 MP4. Streamlit's upload limit is 200 MB per file.

### Seeking in Flutter jumps back to the start
- **Why:** seeking needs HTTP Range (206). Our API supports it (`FileResponse`); a different server might not.
- **Fix:** play the video from the API URL, not from another file server.

## Speed

### Processing is much slower than in docs/06 (e.g. ~5 FPS instead of ~20)
- **Why:** unknown. M2-M4 ran ~4.5x slower than M5 with the same code (docs/06). Battery alone did not explain it. Candidates not recorded at the time: power profile, CPU temperature/throttling, other heavy programs.
- **Check:** `cat /sys/class/power_supply/AC*/online` (1 = on AC), `cat /sys/firmware/acpi/platform_profile`, `uptime` (load average), `top`.
- **Fix:** plug in, choose the performance profile, close heavy programs. For a quick demo use frame step 2 or 3 (risk: fast vehicles can be missed, ADR-0009), or "first N seconds".

## Tests

### `pytest` takes minutes
- **Why:** `pytest -q` also runs the 2 slow end-to-end tests with the real model (~2.5 min).
- **Fix:** `pytest -m "not slow"` (~5 s). The slow tests skip themselves when `data/sample.mp4` or the weights are missing.

## Disk space: clean generated files
Nothing is deleted automatically. All of this is gitignored and can be regenerated. **Stop the API first** (it may be writing into `data/jobs/`).

```bash
cd ~/Projects/smart-object-counter
du -sh data/*                      # see what takes space
rm -rf data/uploads/*              # Streamlit uploads
rm -rf data/outputs/ui/*           # Streamlit results (video + CSV)
rm -rf data/jobs/*                 # API uploads and job outputs
rm -f  data/outputs/*.mp4 data/outputs/*.csv   # script outputs (counted_*, eval_*, lineonly_*, tracking_*)
```
Keep `data/models/yolo26n.pt` (or the next run needs internet), `data/sample.mp4` and `data/clip2_download/` (or download them again, docs/samples.md).
