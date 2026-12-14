"""Tests for the adapter in counter.detector. No model, no video.

The fake result copies the real Ultralytics layout: xyxy, cls, conf and id are
float32 torch tensors. In real Boxes, id and cls come from one float tensor, so
an int fake would hide a bug where track_id ends up as 3.0 instead of 3.
"""

import ast
from pathlib import Path
from types import SimpleNamespace

import torch

from counter.detector import results_to_tracked_objects
from counter.types import TrackedObject

NAMES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}


def fake_result(rows: list[list[float]], with_ids: bool = True) -> SimpleNamespace:
    """rows: [x1, y1, x2, y2, track_id, conf, cls] per box, like Boxes.data."""
    data = torch.tensor(rows, dtype=torch.float32).reshape(-1, 7)
    boxes = SimpleNamespace(
        xyxy=data[:, :4],
        id=data[:, 4] if with_ids else None,
        conf=data[:, 5],
        cls=data[:, 6],
    )
    return SimpleNamespace(boxes=boxes, names=NAMES)


def test_converts_each_box_to_tracked_object() -> None:
    result = fake_result(
        [
            [10, 20, 110, 80, 3, 0.9, 2],
            [200, 50, 400, 300, 7, 0.5, 7],
        ]
    )
    objects = results_to_tracked_objects(result)

    assert len(objects) == 2
    assert objects[0] == TrackedObject(
        3, 2, "car", (10.0, 20.0, 110.0, 80.0), objects[0].confidence
    )
    assert abs(objects[0].confidence - 0.9) < 1e-6
    assert objects[1].track_id == 7
    assert objects[1].class_name == "truck"
    assert objects[1].box == (200.0, 50.0, 400.0, 300.0)


def test_no_ids_returns_empty_list() -> None:
    # boxes.id is None when the tracker has no confirmed track in this frame.
    result = fake_result([[10, 20, 110, 80, 0, 0.9, 2]], with_ids=False)
    assert results_to_tracked_objects(result) == []


def test_zero_boxes_returns_empty_list() -> None:
    assert results_to_tracked_objects(fake_result([])) == []


def test_boxes_none_returns_empty_list() -> None:
    assert results_to_tracked_objects(SimpleNamespace(boxes=None, names=NAMES)) == []


def test_low_confidence_box_is_kept() -> None:
    # No confidence filter here: counting must see every tracked object.
    objects = results_to_tracked_objects(fake_result([[0, 0, 10, 10, 1, 0.12, 3]]))
    assert len(objects) == 1
    assert objects[0].class_name == "motorcycle"


def test_values_are_plain_python_numbers() -> None:
    obj = results_to_tracked_objects(fake_result([[1.5, 2.5, 3.5, 4.5, 42, 0.7, 5]]))[0]
    assert type(obj.track_id) is int
    assert type(obj.class_id) is int
    assert type(obj.confidence) is float
    assert all(type(v) is float for v in obj.box)


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_only_detector_imports_ultralytics() -> None:
    # ADR-0004: detector.py is the only module allowed to import ultralytics.
    src = Path(__file__).resolve().parents[1] / "src" / "counter"
    importers = {
        p.name for p in src.glob("*.py") if "ultralytics" in _imported_modules(p)
    }
    assert importers == {"detector.py"}
