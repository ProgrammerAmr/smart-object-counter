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

## Measure accuracy against a hand count (M5)
1. `scripts/render_line_only.py eval/ground_truth/sample.json` writes a video with only the line, the arrow and a timestamp.
2. Count by hand with the guide in `eval/README.md` and fill in the JSON.
3. `scripts/evaluate.py eval/ground_truth/sample.json` runs the counter with the same line and prints system vs hand count per direction (and per class / 10 s window, if counted), the error, and the NFR-1 verdict.

Method and limits: ADR-0012. Results: `docs/06-benchmarks.md` (M5).
