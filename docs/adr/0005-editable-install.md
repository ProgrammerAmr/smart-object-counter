# ADR-0005: Install the package in editable mode via `-e .` in requirements.txt

- Status: accepted (owner decision, 2026-12-15)
- Date: 2026-12-15

## Context
The code lives in a `src/` layout (`src/counter/`). Python does not look inside `src/` by itself, so `import counter` fails in tests, scripts and the Streamlit app unless the package is installed or the import path is changed by hand. Setup must stay one command for a new team member.

## Decision
- `requirements.txt` contains the line `-e .`, so `pip install -r requirements.txt` installs third-party dependencies **and** our own package in one step.
- Editable mode (`-e`): pip installs a link to `src/counter/`, not a copy. Edits to the code are visible at once, with no reinstall.
- Package metadata and build settings live in `pyproject.toml` (setuptools backend). Pinned dependencies stay in `requirements.txt` for now.

## Alternatives considered
- `PYTHONPATH=src` environment variable: must be set in every shell, IDE and CI job; easy to forget, so "works on my machine" bugs.
- `conftest.py` that edits `sys.path`: fixes pytest only, not scripts or the app; hides the problem.
- pytest's `pythonpath = ["src"]` option: same limit, pytest only.
- Normal install `pip install .`: works, but every code change needs a reinstall, otherwise tests run the old copy.
- Flat layout (`counter/` at the repo root): imports work from the root without installing, but tests can then pass by importing local files that the installed package would not contain. The `src/` layout catches that.

## Trade-offs and consequences
- One setup command; tests, scripts and the app all import `counter` the same way.
- `requirements.txt` is no longer a pure list of packages. `pip freeze` writes the editable package as an absolute path or git URL, not `-e .`; edit the file by hand, not with a blind `pip freeze >`.
- After changing `pyproject.toml` (metadata, build requirements, package discovery), run `pip install -e .` again.
- Since M2 the file also starts with an extra index for CPU-only PyTorch: see ADR-0007.
- The install needs the build backend (setuptools) at install time; pip fetches it in an isolated build environment, so the first install needs network access.
