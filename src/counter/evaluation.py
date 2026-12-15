"""Compare the system's crossing events with a hand-counted ground truth (M5).

Standard library + counter.types only: everything here is tested with
hand-made events and dicts, no video and no model (ADR-0012).

Ground truth = one small JSON file per clip (eval/ground_truth/<clip>.json),
counted by a person on a video that shows only the line (no boxes, no counts),
so the count is not biased by the system. Format: eval/README.md.

What we measure is COUNT error (how many per direction), not a per-vehicle
match. Per-window counts (e.g. every 10 s) are optional: they show WHERE the
errors are, and catch errors that cancel out in the total (1 missed + 1 extra).
"""

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from counter.types import CrossingEvent, Line, Point

DIRECTIONS = ("A->B", "B->A")
NFR1_MAX_ERROR = 0.10  # docs/01: error <= 10 % on the easy clip

DirCounts = dict[str, int]  # {"A->B": n, "B->A": n}


# --------------------------------------------------------------------------
# Ground truth file
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class GroundTruth:
    """One hand-counted clip. counts is None while nobody has counted yet."""

    clip: str
    video_file: str
    source_url: str
    seconds: float
    line: Line
    nfr1_target: bool  # True only for the "easy" clip NFR-1 is judged on
    counts: DirCounts | None
    counts_by_class: dict[str, DirCounts] | None
    window_s: float
    windows: dict[str, list[int]] | None  # direction -> one count per window
    unclear_s: list[float]
    counted_by: str | None
    counted_on: str | None

    @property
    def n_windows(self) -> int:
        return math.ceil(self.seconds / self.window_s)


def _count(value: Any, where: str) -> int:
    # bool is a subclass of int in Python: reject it explicitly.
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{where}: expected a whole number >= 0, got {value!r}")
    return value


def _dir_counts(value: Any, where: str) -> DirCounts | None:
    """{"A->B": n, "B->A": n}; None (or all values null) = not counted yet."""
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != set(DIRECTIONS):
        raise ValueError(f"{where}: needs exactly the keys {list(DIRECTIONS)}")
    if all(v is None for v in value.values()):
        return None
    return {d: _count(value[d], f"{where}[{d!r}]") for d in DIRECTIONS}


def _point(value: Any, where: str) -> Point:
    try:
        return Point(float(value["x"]), float(value["y"]))
    except (TypeError, KeyError, ValueError):
        raise ValueError(f"{where}: expected {{'x': number, 'y': number}}")


def parse_ground_truth(data: dict[str, Any]) -> GroundTruth:
    """Check a decoded JSON object and turn it into a GroundTruth.

    Raises ValueError with a message that names the bad field.
    """
    required = ("clip", "video_file", "source_url", "seconds", "line", "counts")
    missing = [k for k in required if k not in data]
    if missing:
        raise ValueError(f"ground truth is missing: {missing}")

    seconds = float(data["seconds"])
    window_s = float(data.get("window_s", 10))
    if seconds <= 0 or window_s <= 0:
        raise ValueError("seconds and window_s must be > 0")

    if not isinstance(data["line"], dict):
        raise ValueError("line: expected {'a': {...}, 'b': {...}}")
    line = Line(
        _point(data["line"].get("a"), "line.a"), _point(data["line"].get("b"), "line.b")
    )
    if line.a == line.b:
        raise ValueError("line: A and B must be different points")

    by_class = None
    if data.get("counts_by_class") is not None:
        by_class = {}
        for name, value in data["counts_by_class"].items():
            parsed = _dir_counts(value, f"counts_by_class[{name!r}]")
            if parsed is not None:
                by_class[name] = parsed
        by_class = by_class or None

    gt = GroundTruth(
        clip=str(data["clip"]),
        video_file=str(data["video_file"]),
        source_url=str(data["source_url"]),
        seconds=seconds,
        line=line,
        nfr1_target=bool(data.get("nfr1_target", False)),
        counts=_dir_counts(data["counts"], "counts"),
        counts_by_class=by_class,
        window_s=window_s,
        windows=None,
        unclear_s=[float(t) for t in data.get("unclear_s") or []],
        counted_by=data.get("counted_by"),
        counted_on=data.get("counted_on"),
    )

    windows = data.get("windows")
    if windows is not None:
        if not isinstance(windows, dict) or set(windows) != set(DIRECTIONS):
            raise ValueError(f"windows: needs exactly the keys {list(DIRECTIONS)}")
        parsed_w = {}
        for d in DIRECTIONS:
            values = windows[d]
            if not isinstance(values, list) or len(values) != gt.n_windows:
                raise ValueError(
                    f"windows[{d!r}]: expected a list of {gt.n_windows} numbers "
                    f"({gt.seconds:g} s in windows of {gt.window_s:g} s)"
                )
            parsed_w[d] = [
                _count(v, f"windows[{d!r}][{i}]") for i, v in enumerate(values)
            ]
        if gt.counts is not None:
            for d in DIRECTIONS:
                if sum(parsed_w[d]) != gt.counts[d]:
                    raise ValueError(
                        f"windows[{d!r}] add up to {sum(parsed_w[d])}, "
                        f"but counts[{d!r}] is {gt.counts[d]}"
                    )
        gt = replace(gt, windows=parsed_w)
    return gt


def load_ground_truth(path: str | Path) -> GroundTruth:
    with Path(path).open(encoding="utf-8") as f:
        return parse_ground_truth(json.load(f))


# --------------------------------------------------------------------------
# Comparison
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Row:
    """One line of the result table.

    error = system - truth: + means extra counts, - means missed vehicles.
    pct = |error| / truth, or None when truth is 0 (a % of 0 is undefined).
    """

    label: str
    system: int
    truth: int

    @property
    def error(self) -> int:
        return self.system - self.truth

    @property
    def pct(self) -> float | None:
        return abs(self.error) / self.truth if self.truth else None


@dataclass(frozen=True)
class Report:
    directions: list[Row]  # A->B, B->A
    total: Row
    by_class: list[Row]  # "car A->B", ... (only when the truth has classes)
    windows: list[Row]  # "A->B 0-10 s", ... (only when the truth has windows)


def system_counts(events: Sequence[CrossingEvent]) -> DirCounts:
    counts = {d: 0 for d in DIRECTIONS}
    for e in events:
        counts[e.direction] += 1
    return counts


def window_index(time_s: float, window_s: float) -> int:
    """Window an event falls in: 0 for [0, w), 1 for [w, 2w), ..."""
    return int(time_s // window_s)


def system_windows(
    events: Sequence[CrossingEvent], window_s: float, n_windows: int
) -> dict[str, list[int]]:
    """Events per direction and window. An event after the last window
    (should not happen: the run stops at gt.seconds) goes into the last one."""
    out = {d: [0] * n_windows for d in DIRECTIONS}
    for e in events:
        out[e.direction][min(window_index(e.time_s, window_s), n_windows - 1)] += 1
    return out


def compare(events: Sequence[CrossingEvent], gt: GroundTruth) -> Report:
    """System events vs ground truth. Raises ValueError if gt is not counted yet."""
    if gt.counts is None:
        raise ValueError(f"ground truth for {gt.clip!r} is not filled in yet")
    sys_counts = system_counts(events)
    directions = [Row(d, sys_counts[d], gt.counts[d]) for d in DIRECTIONS]
    total = Row("total", len(events), sum(gt.counts.values()))

    by_class = []
    if gt.counts_by_class is not None:
        names = sorted(set(gt.counts_by_class) | {e.class_name for e in events})
        for name in names:
            truth = gt.counts_by_class.get(name, {d: 0 for d in DIRECTIONS})
            for d in DIRECTIONS:
                system = sum(
                    1 for e in events if e.class_name == name and e.direction == d
                )
                by_class.append(Row(f"{name} {d}", system, truth[d]))

    windows = []
    if gt.windows is not None:
        sys_w = system_windows(events, gt.window_s, gt.n_windows)
        for d in DIRECTIONS:
            for i in range(gt.n_windows):
                start = i * gt.window_s
                end = min(start + gt.window_s, gt.seconds)
                windows.append(
                    Row(f"{d} {start:g}-{end:g} s", sys_w[d][i], gt.windows[d][i])
                )
    return Report(directions, total, by_class, windows)


def near_window_edge(
    events: Sequence[CrossingEvent], window_s: float, margin_s: float = 0.5
) -> list[CrossingEvent]:
    """Events less than margin_s from a window edge (not counting t = 0).

    The system's event time is when the crossing is CONFIRMED, a little after
    the wheels cross the line. So a vehicle crossing at 9.9 s can be counted
    by the person in window 0-10 and by the system at 10.05 s in window 10-20.
    A +1 / -1 pair in neighbouring windows near such an event is probably this
    timing effect, not a real error.
    """
    out = []
    for e in events:
        offset = e.time_s % window_s
        distance = min(offset, window_s - offset)
        if distance < margin_s and e.time_s >= margin_s:
            out.append(e)
    return out


def nfr1_passes(report: Report) -> bool:
    """NFR-1: total count error <= 10 %. False if the truth total is 0
    (no % can be computed, so it cannot pass on such a clip).

    No float tolerance needed: a/b is correctly rounded, so e.g. 3/30 gives
    exactly the same float as the literal 0.1."""
    pct = report.total.pct
    return pct is not None and pct <= NFR1_MAX_ERROR
