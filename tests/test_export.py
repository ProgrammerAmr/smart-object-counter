"""Tests for counter.export: hand-made events, no video, no model."""

import csv
import io
from pathlib import Path

import pytest

from counter.export import CSV_COLUMNS, events_to_csv, format_time, write_csv
from counter.types import CrossingEvent

EVENTS = [
    CrossingEvent(frame_index=42, time_s=0.7, track_id=5, class_name="car", direction="B->A"),
    CrossingEvent(frame_index=300, time_s=5.0, track_id=9, class_name="truck", direction="A->B"),
]  # fmt: skip


def rows(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text)))


def test_header_is_exact() -> None:
    assert rows(events_to_csv(EVENTS))[0] == [
        "frame_index", "time_s", "track_id", "class_name", "direction"
    ]  # fmt: skip
    assert CSV_COLUMNS == tuple(rows(events_to_csv([]))[0])


def test_one_row_per_event_in_order() -> None:
    assert rows(events_to_csv(EVENTS))[1:] == [
        ["42", "0.700", "5", "car", "B->A"],
        ["300", "5.000", "9", "truck", "A->B"],
    ]


def test_empty_list_gives_header_only() -> None:
    assert rows(events_to_csv([])) == [list(CSV_COLUMNS)]


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(1 / 3, "0.333"), (2.0, "2.000"), (0.1 + 0.2, "0.300"), (0.0, "0.000")],
)
def test_time_always_has_three_decimals(seconds: float, text: str) -> None:
    assert format_time(seconds) == text


def test_class_name_with_comma_stays_one_field() -> None:
    event = CrossingEvent(1, 0.1, 1, "car, red", "A->B")
    assert rows(events_to_csv([event]))[1][3] == "car, red"


def test_write_csv_writes_the_same_text(tmp_path: Path) -> None:
    path = write_csv(EVENTS, tmp_path / "sub" / "events.csv")
    assert path == tmp_path / "sub" / "events.csv"
    # newline="" on read too, so '\r\n' is compared as written.
    with path.open(encoding="utf-8", newline="") as f:
        assert f.read() == events_to_csv(EVENTS)


def test_export_imports_only_stdlib_and_counter() -> None:
    """Pure Python (CLAUDE.md rule 4/5): no cv2, numpy, ultralytics or UI code."""
    import ast
    import sys

    path = Path(__file__).resolve().parents[1] / "src" / "counter" / "export.py"
    allowed = set(sys.stdlib_module_names) | {"counter"}
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            roots = [alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots = [node.module.split(".")[0]]
        else:
            continue
        for root in roots:
            assert root in allowed, f"export.py imports {root!r}"
