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
