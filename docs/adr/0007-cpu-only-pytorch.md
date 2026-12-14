# ADR-0007: CPU-only PyTorch through an extra index in requirements.txt

- Status: accepted (M2, 2026-12-15)
- Date: 2026-12-15

## Context
M2 adds Ultralytics, which needs PyTorch. The target machine has no usable GPU. On Linux, `pip install torch` from PyPI installs the CUDA build: several GB of `nvidia-*-cu*` runtime packages we never use. Setup must stay one command (ADR-0005) and give the same versions on every machine.

## Decision
`requirements.txt` starts with:

```
--extra-index-url https://download.pytorch.org/whl/cpu
torch==2.15.0+cpu
torchvision==0.29.2+cpu
```

- `+cpu` is a *local version label*. Only the PyTorch CPU index has wheels with it, so pip must take the CPU build.
- `--extra-index-url` adds that index; PyPI stays the main one for every other package.
- Pinned in the same M2 change: `ultralytics==8.4.237` (the version ADR-0002 verified), `lap==0.5.14`, `opencv-python==5.1.0.95`.
- `lap` is pinned on purpose: ByteTrack's matching imports it, and if it is missing Ultralytics runs `pip install` by itself at the first `track()` call. Nothing should be installed while the program runs.

## Alternatives considered
- `--index-url https://download.pytorch.org/whl/cpu` for the whole file: that index does not host every package we need (e.g. ultralytics), so the install would fail or depend on mirrors.
- A separate manual step ("first install torch from the CPU index, then `pip install -r requirements.txt`"): works, but easy to forget, and a forgotten step silently gives the CUDA build.
- Unpinned `torch` with the extra index: pip may still choose a newer CUDA build from PyPI.

## Trade-offs and consequences
- One command installs the CPU build. Check: `python -c "import torch; print(torch.__version__)"` ends in `+cpu`, and `pip list` shows no `nvidia-*-cu*` package.
- `nvidia-ml-py` does get installed: it is a small pure-Python Ultralytics dependency for reading GPU stats, not the CUDA runtime.
- A GPU machine would need a different file (or index); out of scope for this project.
- `pip freeze` prints `torch==2.15.0+cpu` but not the index line; edit `requirements.txt` by hand (same rule as ADR-0005).
- Only top-level packages are pinned; their sub-dependencies (numpy, matplotlib, ...) are not. Fine for now; a lock file is the next step if builds start to differ.
