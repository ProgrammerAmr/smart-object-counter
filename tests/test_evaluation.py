"""Tests for counter.evaluation: hand-made events and ground-truth dicts.
No video, no model."""

import json
from pathlib import Path
from typing import Any

import pytest

from counter.evaluation import (
    compare,
    load_ground_truth,
    near_window_edge,
    nfr1_passes,
    parse_ground_truth,
    window_index,
)
from counter.types import CrossingEvent, Line, Point


def truth(**changes: Any) -> dict[str, Any]:
    """A valid, filled-in ground truth: 30 s, 3 windows of 10 s."""
    data: dict[str, Any] = {
        "clip": "test",
        "video_file": "data/test.mp4",
        "source_url": "https://example.org/video",
        "seconds": 30,
        "nfr1_target": True,
        "line": {"a": {"x": 0, "y": 100}, "b": {"x": 200, "y": 100}},
        "counts": {"A->B": 2, "B->A": 10},
        "counts_by_class": None,
        "window_s": 10,
        "windows": None,
        "unclear_s": [4.5],
        "counted_by": "tester",
        "counted_on": "2026-12-15",
    }
    data.update(changes)
    return data


def ev(
    t: float, direction: str = "B->A", cls: str = "car", tid: int = 1
) -> CrossingEvent:
    return CrossingEvent(round(t * 30), t, tid, cls, direction)  # type: ignore[arg-type]


def events(n_ab: int, n_ba: int) -> list[CrossingEvent]:
    return [ev(1.0 + i, "A->B") for i in range(n_ab)] + [
        ev(1.5 + i, "B->A") for i in range(n_ba)
    ]


# ---------------------------------------------------------------- loading


def test_load_valid_file(tmp_path: Path) -> None:
    path = tmp_path / "gt.json"
    path.write_text(json.dumps(truth()), encoding="utf-8")
    gt = load_ground_truth(path)
    assert gt.line == Line(Point(0, 100), Point(200, 100))
    assert gt.counts == {"A->B": 2, "B->A": 10}
    assert gt.seconds == 30 and gt.n_windows == 3 and gt.nfr1_target
    assert gt.unclear_s == [4.5]


def test_null_counts_mean_not_counted_yet() -> None:
    gt = parse_ground_truth(truth(counts={"A->B": None, "B->A": None}))
    assert gt.counts is None
    with pytest.raises(ValueError, match="not filled in"):
        compare([], gt)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"counts": {"A->B": -1, "B->A": 3}}, "counts"),
        ({"counts": {"A->B": 1.5, "B->A": 3}}, "counts"),
        ({"counts": {"A->B": True, "B->A": 3}}, "counts"),
        ({"counts": {"in": 1, "out": 3}}, "keys"),
        ({"line": {"a": {"x": 1, "y": 1}, "b": {"x": 1, "y": 1}}}, "different"),
        ({"line": {"a": {"x": 1}, "b": {"x": 2, "y": 1}}}, "line.a"),
        ({"windows": {"A->B": [1, 1], "B->A": [5, 5]}}, "3 numbers"),
        ({"windows": {"A->B": [1, 1, 1], "B->A": [5, 5, 0]}}, "add up"),
        ({"seconds": 0}, "> 0"),
        ({"line": [0, 100, 200, 100]}, "line"),
    ],
)
def test_bad_fields_raise(changes: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_ground_truth(truth(**changes))


def test_missing_required_field_raises() -> None:
    data = truth()
    del data["counts"]
    with pytest.raises(ValueError, match="missing"):
        parse_ground_truth(data)


def test_window_count_rounds_up_for_a_short_last_window() -> None:
    gt = parse_ground_truth(
        truth(seconds=28, windows={"A->B": [1, 1, 0], "B->A": [4, 4, 2]})
    )
    assert gt.n_windows == 3
    labels = [row.label for row in compare(events(2, 10), gt).windows]
    assert labels[2] == "A->B 20-28 s"


# ---------------------------------------------------------------- comparing


def test_perfect_match_is_zero_error() -> None:
    report = compare(events(2, 10), parse_ground_truth(truth()))
    assert [(r.label, r.system, r.truth, r.error) for r in report.directions] == [
        ("A->B", 2, 2, 0),
        ("B->A", 10, 10, 0),
    ]
    assert report.total.pct == 0.0
    assert report.by_class == [] and report.windows == []


def test_missed_and_extra_have_signs() -> None:
    report = compare(events(3, 8), parse_ground_truth(truth()))
    ab, ba = report.directions
    assert (ab.error, ab.pct) == (1, 0.5)  # one extra
    assert (ba.error, ba.pct) == (-2, 0.2)  # two missed
    assert (report.total.error, report.total.pct) == (-1, 1 / 12)


def test_truth_zero_has_no_percentage() -> None:
    report = compare(
        events(1, 10), parse_ground_truth(truth(counts={"A->B": 0, "B->A": 10}))
    )
    assert report.directions[0].error == 1
    assert report.directions[0].pct is None


def test_per_class_rows_include_classes_only_the_system_saw() -> None:
    gt = parse_ground_truth(truth(counts_by_class={"car": {"A->B": 2, "B->A": 10}}))
    evs = events(2, 9) + [ev(20.0, "B->A", cls="truck")]
    rows = {r.label: (r.system, r.truth) for r in compare(evs, gt).by_class}
    assert rows["car B->A"] == (9, 10)
    assert rows["truck B->A"] == (1, 0)


def test_windows_show_errors_that_cancel_in_the_total() -> None:
    # Truth: B->A 5 + 5 + 0. System: 4 in window 0, 6 in window 1.
    gt = parse_ground_truth(
        truth(
            counts={"A->B": 0, "B->A": 10},
            windows={"A->B": [0, 0, 0], "B->A": [5, 5, 0]},
        )
    )
    evs = [ev(1.0 + i) for i in range(4)] + [ev(11.0 + i) for i in range(6)]
    report = compare(evs, gt)
    assert report.total.error == 0  # looks perfect...
    ba = [r for r in report.windows if r.label.startswith("B->A")]
    assert [r.error for r in ba] == [-1, 1, 0]  # ...but one missed, one extra


def test_window_index() -> None:
    assert [window_index(t, 10) for t in (0.0, 9.99, 10.0, 29.9)] == [0, 0, 1, 2]


def test_near_window_edge() -> None:
    evs = [ev(0.2), ev(9.7), ev(10.3), ev(15.0), ev(19.6)]
    assert [e.time_s for e in near_window_edge(evs, 10)] == [9.7, 10.3, 19.6]


# ---------------------------------------------------------------- NFR-1


@pytest.mark.parametrize(
    ("n_system", "passes"),
    [(30, True), (27, True), (33, True), (26, False), (34, False)],
)
def test_nfr1_limit_is_ten_percent(n_system: int, passes: bool) -> None:
    # Truth 30: 27 and 33 are exactly 10 % off (pass), 26 and 34 are 13.3 % (fail).
    gt = parse_ground_truth(truth(counts={"A->B": 0, "B->A": 30}))
    assert nfr1_passes(compare(events(0, n_system), gt)) is passes


def test_nfr1_just_over_ten_percent_fails() -> None:
    # Truth 1000: 899 is 10.1 % off.
    gt = parse_ground_truth(truth(counts={"A->B": 0, "B->A": 1000}))
    assert not nfr1_passes(compare(events(0, 899), gt))
    assert nfr1_passes(compare(events(0, 900), gt))


def test_nfr1_cannot_pass_with_zero_truth() -> None:
    gt = parse_ground_truth(truth(counts={"A->B": 0, "B->A": 0}))
    assert not nfr1_passes(compare([], gt))


def test_evaluation_imports_only_stdlib_and_counter() -> None:
    """Pure Python (CLAUDE.md rule 4/5): no cv2, numpy, ultralytics or UI code."""
    import ast
    import sys

    path = Path(__file__).resolve().parents[1] / "src" / "counter" / "evaluation.py"
    allowed = set(sys.stdlib_module_names) | {"counter"}
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            roots = [alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots = [node.module.split(".")[0]]
        else:
            continue
        for root in roots:
            assert root in allowed, f"evaluation.py imports {root!r}"
