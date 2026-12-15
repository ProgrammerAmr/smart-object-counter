"""Architecture rules, checked by reading the source code (AST), not by running it.

- The core (src/counter/) never imports UI or web code (CLAUDE.md rule 5, ADR-0001).
- The UI (app/) never imports CV libraries: no CV logic outside the core (ADR-0011).
- The HTTP adapter (api/, M8) imports ONLY the stdlib, FastAPI/Starlette/Pydantic
  and our core (counter.*). An allow-list, not a block-list: cv2, ultralytics,
  numpy or a new library would all fail, so CV code cannot creep in (ADR-0011).

Why AST and not grep: `ast` sees real import statements only, so a word in a
comment or docstring ("this module never imports streamlit") is not a false alarm,
and `import a.b as c` / `from a import b` are both caught.
"""

import ast
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CORE_FILES = sorted((ROOT / "src" / "counter").glob("*.py"))
APP_FILES = sorted((ROOT / "app").glob("*.py"))
API_FILES = sorted((ROOT / "api").glob("*.py"))

UI_WEB_MODULES = {
    "streamlit",
    "streamlit_image_coordinates",
    "fastapi",
    "starlette",
    "uvicorn",
}
CV_MODULES = {"cv2", "ultralytics", "torch", "torchvision"}
# api/ may import these, plus the standard library (sys.stdlib_module_names,
# Python >= 3.10). Relative imports (from .jobs import ...) are its own files.
API_ALLOWED = {"fastapi", "starlette", "pydantic", "counter"}


def disallowed_api_imports(path: Path) -> set[str]:
    return top_level_imports(path) - API_ALLOWED - set(sys.stdlib_module_names)


def top_level_imports(path: Path) -> set[str]:
    """First part of every imported module name: `from a.b import c` -> 'a'."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    return names


def test_files_are_found() -> None:
    # Guard: if a path is wrong, the parametrized tests below would run on nothing.
    assert any(p.name == "pipeline.py" for p in CORE_FILES)
    assert any(p.name == "streamlit_app.py" for p in APP_FILES)
    assert any(p.name == "main.py" for p in API_FILES)


@pytest.mark.parametrize("path", CORE_FILES, ids=lambda p: p.name)
def test_core_never_imports_ui_or_web_code(path: Path) -> None:
    assert top_level_imports(path) & UI_WEB_MODULES == set()


@pytest.mark.parametrize("path", APP_FILES, ids=lambda p: p.name)
def test_app_never_imports_cv_libraries(path: Path) -> None:
    assert top_level_imports(path) & CV_MODULES == set()


@pytest.mark.parametrize("path", API_FILES, ids=lambda p: p.name)
def test_api_imports_only_stdlib_fastapi_and_the_core(path: Path) -> None:
    assert disallowed_api_imports(path) == set()


def test_api_allow_list_rejects_cv_and_other_libraries(tmp_path: Path) -> None:
    sample = tmp_path / "m.py"
    sample.write_text(
        "import json\n"  # stdlib: allowed
        "from fastapi import FastAPI\n"  # allowed
        "from counter.pipeline import run\n"  # the core: allowed
        "from .jobs import JobManager\n"  # api's own module: allowed
        "import cv2\n"
        "from ultralytics import YOLO\n"
        "import numpy as np\n"
    )
    assert disallowed_api_imports(sample) == {"cv2", "ultralytics", "numpy"}


def test_the_checker_sees_all_import_forms(tmp_path: Path) -> None:
    sample = tmp_path / "m.py"
    sample.write_text(
        '"""I never import streamlit."""\n'
        "import os\n"
        "import streamlit.components.v1 as components\n"
        "from fastapi import FastAPI\n"
        "from . import sibling\n"  # relative import: our own package, ignored
    )
    assert top_level_imports(sample) == {"os", "streamlit", "fastapi"}
