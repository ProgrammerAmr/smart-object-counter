"""Tests for app/ui_helpers.py: the pure parts of the Streamlit app.

No browser, no Streamlit, no model: run_counting gets a fake detector.
(pyproject sets pythonpath = ["app"], so `import ui_helpers` works.)
"""

from pathlib import Path

import numpy as np
import pytest
import ui_helpers
from ui_helpers import (
    CLASS_NAMES,
    ProgressMeter,
    add_click,
    class_rows,
    default_line,
    display_to_video,
    is_new_click,
    run_counting,
    save_upload,
)

from counter.detector import VEHICLE_CLASSES
from counter.pipeline import check_line
from counter.types import Line, Point, TrackedObject
from counter.video_io import H264Writer

# --- display -> video mapping ---


def test_display_to_video_scales_by_two() -> None:
    # Spike numbers: 1280x720 video shown at 640x360.
    assert display_to_video(100, 50, (640, 360), (1280, 720)) == Point(200, 100)
    assert display_to_video(500, 300, (640, 360), (1280, 720)) == Point(1000, 600)


def test_display_to_video_non_integer_scale_rounds_to_whole_pixels() -> None:
    # 1920x1080 shown at 700x393.75: scale 2.742857...
    p = display_to_video(333, 111, (700, 393.75), (1920, 1080))
    assert p == Point(round(333 * 1920 / 700), round(111 * 1080 / 393.75))
    assert p.x == int(p.x) and p.y == int(p.y)


def test_display_to_video_clamps_to_the_frame() -> None:
    assert display_to_video(-3, 400, (640, 360), (1280, 720)) == Point(0, 720)
    assert display_to_video(641, -1, (640, 360), (1280, 720)) == Point(1280, 0)


def test_display_to_video_rejects_zero_display_size() -> None:
    with pytest.raises(ValueError):
        display_to_video(1, 1, (0, 360), (1280, 720))


def test_mapped_corner_clicks_always_pass_check_line() -> None:
    a = display_to_video(0, 0, (640, 360), (1280, 720))
    b = display_to_video(640, 360, (640, 360), (1280, 720))
    check_line(Line(a, b), 1280, 720)


# --- clicks -> points ---


def test_same_click_returned_again_on_rerun_is_not_new() -> None:
    click = {"x": 10, "y": 20, "width": 640, "height": 360, "unix_time": 1000}
    assert is_new_click(click, None)
    assert not is_new_click(click, 1000)  # the rerun returns the old click
    assert is_new_click({**click, "unix_time": 2000}, 1000)
    assert not is_new_click(None, None)  # no click yet


def test_two_clicks_make_a_line_and_a_third_starts_over() -> None:
    a, b, c = Point(1, 1), Point(2, 2), Point(3, 3)
    points = add_click((), a)
    assert points == (a,)
    points = add_click(points, b)
    assert points == (a, b)
    assert add_click(points, c) == (c,)


def test_default_line_is_in_the_lower_third_and_valid() -> None:
    line = default_line(1280, 720)
    assert line.a.y == line.b.y == 600
    assert (line.a.x, line.b.x) == (192, 1088)
    check_line(line, 1280, 720)


# --- uploads ---


def test_save_upload_names_by_content_and_does_not_rewrite(tmp_path: Path) -> None:
    p1 = save_upload("My Clip (1).MP4", b"abc", tmp_path)
    assert p1.parent == tmp_path and p1.suffix == ".mp4"
    assert p1.read_bytes() == b"abc"
    mtime = p1.stat().st_mtime_ns
    p2 = save_upload("other-name.mp4", b"abc", tmp_path)  # same bytes
    assert p2 == p1 and p2.stat().st_mtime_ns == mtime
    assert save_upload("x.mp4", b"abd", tmp_path) != p1


def test_save_upload_accepts_mpeg4_and_saves_it_as_mp4(tmp_path: Path) -> None:
    assert save_upload("clip.MPEG4", b"abc", tmp_path).suffix == ".mp4"


@pytest.mark.parametrize("name", ["clip.avi", "clip.mp4.txt", "clip", "notes.csv"])
def test_save_upload_rejects_other_file_types(tmp_path: Path, name: str) -> None:
    with pytest.raises(ValueError, match="not an MP4"):
        save_upload(name, b"abc", tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_save_upload_rejects_empty_file(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="empty"):
        save_upload("clip.mp4", b"", tmp_path)


# --- classes and tables ---


def test_class_names_match_the_core_default_classes() -> None:
    assert tuple(CLASS_NAMES) == VEHICLE_CLASSES


def test_class_rows_add_a_total_per_class() -> None:
    rows = class_rows({"car": {"A->B": 2, "B->A": 3}, "bus": {"A->B": 0, "B->A": 1}})
    assert rows == [
        {"class": "car", "A->B": 2, "B->A": 3, "total": 5},
        {"class": "bus", "A->B": 0, "B->A": 1, "total": 1},
    ]


# --- progress meter ---


def test_progress_meter_updates_once_per_percent_and_at_the_end() -> None:
    now = [0.0]
    updates: list[tuple[float, int, float]] = []
    meter = ProgressMeter(lambda *u: updates.append(u), clock=lambda: now[0])
    for i in range(1, 201):  # 200 frames: 2 calls per whole percent
        now[0] = i * 0.1
        meter(min(i / 200, 1.0))
    meter(1.0)  # the pipeline's extra final call
    # percents 0..99 once each (100), then BOTH calls at 1.0 (last frame + final call)
    assert len(updates) == 102
    assert updates[-1] == (1.0, 199, 20.0)  # last frame reported 1.0: 1 short
    assert meter.fps == pytest.approx(199 / 20.0)


# --- run_counting (fake detector, tiny synthetic video) ---


class FakeDetector:
    """One car moving down across y = 24; frame f has brightness 20*f."""

    track_buffer = 30

    def track(self, frame: np.ndarray) -> list[TrackedObject]:
        f = round(float(frame.mean()) / 20)
        bottom = 4.0 + 4.0 * f
        return [TrackedObject(1, 2, "car", (20.0, bottom - 6, 40.0, bottom), 0.9)]


@pytest.fixture
def video(tmp_path: Path) -> Path:
    path = tmp_path / "synthetic.mp4"
    with H264Writer(path, fps=10.0, size=(64, 48)) as writer:
        for f in range(10):
            writer.write(np.full((48, 64, 3), 20 * f, dtype=np.uint8))
    return path


def test_run_counting_writes_video_and_csv_in_out_dir(
    video: Path, tmp_path: Path
) -> None:
    out_dir = tmp_path / "outputs" / "ui"
    seen: list[float] = []
    output = run_counting(
        video,
        Line(Point(0, 24), Point(64, 24)),
        class_ids=[2],
        frame_step=1,
        display_conf=0.0,
        max_seconds=0,  # whole video
        out_dir=out_dir,
        progress=seen.append,
        detector_factory=FakeDetector,
    )
    assert output.result.counts.by_direction == {"A->B": 0, "B->A": 1}
    assert output.result.output_video.parent == out_dir
    assert output.result.output_video.exists()
    assert output.csv_path.parent == out_dir
    assert output.csv_path.stem == output.result.output_video.stem
    assert (
        output.csv_text.splitlines()[0]
        == "frame_index,time_s,track_id,class_name,direction"
    )
    assert output.csv_text.splitlines()[1].endswith(",car,B->A")
    assert seen[-1] == 1.0
    assert output.result.stats.frames_processed == 10


def test_run_counting_max_seconds_limits_the_run(video: Path, tmp_path: Path) -> None:
    output = run_counting(
        video, Line(Point(0, 24), Point(64, 24)), [2], 1, 0.0,
        max_seconds=0.5, out_dir=tmp_path, detector_factory=FakeDetector,
    )  # fmt: skip
    assert output.result.stats.frames_processed == 5  # 0.5 s at 10 fps


def test_ui_helpers_does_not_import_streamlit() -> None:
    # Pure module: importable and testable without a running Streamlit app.
    assert "streamlit" not in ui_helpers.__dict__
