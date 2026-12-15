"""Crossing events -> CSV (FR-9). Standard library only.

One row per event, in the order given, with the columns in CSV_COLUMNS.
This module does not decide anything about the events: class_name is
written as it comes. pipeline.run() already returns events whose class is
the track's majority class (ADR-0010), so that is what ends up in the CSV.
"""

import csv
import io
from collections.abc import Iterable
from pathlib import Path

from counter.types import CrossingEvent

CSV_COLUMNS = ("frame_index", "time_s", "track_id", "class_name", "direction")


def format_time(time_s: float) -> str:
    """Seconds with exactly 3 decimals (milliseconds), e.g. 2.0 -> '2.000'.

    A fixed format keeps every row the same width and avoids float noise
    like 0.30000000000000004 in the file.
    """
    return f"{time_s:.3f}"


def events_to_csv(events: Iterable[CrossingEvent]) -> str:
    """CSV text: a header row, then one row per event.

    csv.writer handles quoting (a class name with a comma would still be one
    field). Rows end with '\\r\\n', the CSV standard (RFC 4180); Excel,
    pandas and csv.reader all read it.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_COLUMNS)
    for e in events:
        writer.writerow(
            [
                e.frame_index,
                format_time(e.time_s),
                e.track_id,
                e.class_name,
                e.direction,
            ]
        )
    return buffer.getvalue()


def write_csv(events: Iterable[CrossingEvent], path: str | Path) -> Path:
    """Write events_to_csv(events) to a file and return its path.

    newline="" stops Python from turning '\\r\\n' into '\\r\\r\\n' on Windows.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        f.write(events_to_csv(events))
    return path
