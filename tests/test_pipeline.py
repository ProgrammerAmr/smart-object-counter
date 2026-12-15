"""Wiring tests for counter.pipeline.run() with a FAKE detector and a tiny
synthetic video. No model is loaded; the fake returns scripted objects.

Scene: a 64x48 video, 10 frames at 10 fps. One car (track 1) moves straight
down across a horizontal line at y = 24. Its box bottom (the anchor) is at
y = 4 + 4*f in source frame f, so it is at 4, 8, ..., 40.

Line A=(0, 24) -> B=(64, 24). signed_distance > 0 below the line (y grows
downward), so the car goes from side "-" to side "+": that is "B->A" (docs/05).
"""

import warnings
from pathlib import Path

import numpy as np
import pytest

from counter.counting import CounterConfig
from counter.export import events_to_csv
from counter.pipeline import check_line, run
from counter.types import Line, Point, TrackedObject
from counter.video_io import H264Writer, read_info

FPS = 10.0
N_FRAMES = 10
LINE = Line(Point(0, 24), Point(64, 24))
# buffer 4 px: the anchor moves 4 px per source frame, 8 px per frame at step 2.
CONFIG = CounterConfig(buffer_px=4, confirm_frames=2, forget_after_frames=60)


@pytest.fixture(scope="module")
def video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Frame f is filled with brightness 20*f, so the fake can tell which
    source frame it got (it must not assume frames arrive one by one)."""
    path = tmp_path_factory.mktemp("video") / "synthetic.mp4"
    with H264Writer(path, fps=FPS, size=(64, 48)) as writer:
        for f in range(N_FRAMES):
            writer.write(np.full((48, 64, 3), 20 * f, dtype=np.uint8))
    return path


def car_box(f: int) -> tuple[float, float, float, float]:
    bottom = 4.0 + 4.0 * f
    return (20.0, bottom - 6.0, 40.0, bottom)


class FakeDetector:
    """Scripted detector: finds the source frame from the frame's brightness.

    class flicker: the car is called "truck" in frames 0, 1 and at the crossing
    frame 7 (where the event is emitted), and "car" in the other 7 frames, so its majority class is "car".
    with_duplicate: adds track 2, a second box on the same car (like the M3
    short "truck" tracks), to trigger the possible-duplicate clue.
    """

    track_buffer = 30

    def __init__(self, with_duplicate: bool = False) -> None:
        self.with_duplicate = with_duplicate
        self.frames_seen: list[int] = []

    def track(self, frame: np.ndarray) -> list[TrackedObject]:
        f = round(float(frame.mean()) / 20)
        self.frames_seen.append(f)
        cls = "truck" if f in (0, 1, 7) else "car"
        objects = [TrackedObject(1, 2, cls, car_box(f), 0.9)]
        if self.with_duplicate:
            x1, y1, x2, y2 = car_box(f)
            objects.append(TrackedObject(2, 7, "truck", (x1 + 1, y1, x2 + 1, y2), 0.4))
        return objects


def run_fake(
    video: Path, tmp_path: Path, detector: FakeDetector | None = None, **kwargs
):
    detector = detector or FakeDetector()
    # Step 1 unless a test says otherwise: tests must not depend on the
    # production default (ADR-0009), which can change after new measurements.
    kwargs.setdefault("frame_step", 1)
    return run(
        video,
        LINE,
        counter_config=CONFIG,
        output_path=tmp_path / "out.mp4",
        detector_factory=lambda: detector,
        **kwargs,
    )


def test_counts_one_crossing_with_majority_class(video: Path, tmp_path: Path) -> None:
    result = run_fake(video, tmp_path)
    # Anchor y: f=5 -> 24 (on line, buffer), f=6 -> 28 (+), f=7 -> 32 (+, confirmed).
    assert len(result.events) == 1
    event = result.events[0]
    assert (event.track_id, event.direction, event.frame_index) == (1, "B->A", 7)
    assert event.time_s == pytest.approx(0.7)
    assert event.class_name == "car"  # majority, not "truck" from the flicker
    assert result.counts.total == 1
    assert result.counts.by_direction == {"A->B": 0, "B->A": 1}
    assert result.counts.by_class == {"car": {"A->B": 0, "B->A": 1}}


def test_csv_of_a_run_has_the_majority_class(video: Path, tmp_path: Path) -> None:
    # The event is emitted at frame 7, where the detector says "truck";
    # the CSV must show the track's final class (ADR-0010).
    result = run_fake(video, tmp_path)
    lines = events_to_csv(result.events).splitlines()
    assert lines == [
        "frame_index,time_s,track_id,class_name,direction",
        "7,0.700,1,car,B->A",
    ]


def test_output_video_has_every_processed_frame(video: Path, tmp_path: Path) -> None:
    result = run_fake(video, tmp_path)
    info = read_info(result.output_video)
    assert result.output_video == tmp_path / "out.mp4"
    assert (info.width, info.height, info.frame_count) == (64, 48, N_FRAMES)
    assert info.fps == pytest.approx(FPS)
    assert result.stats.frames_processed == N_FRAMES
    assert result.stats.source_frames == N_FRAMES


def test_frame_step_keeps_original_index_and_time(video: Path, tmp_path: Path) -> None:
    detector = FakeDetector()
    result = run_fake(video, tmp_path, detector=detector, frame_step=2)
    assert detector.frames_seen == [0, 2, 4, 6, 8]
    # Processed anchors: 4, 12, 20 (-) | 28 (+) f=6, 36 (+) f=8 -> confirmed at f=8.
    assert [(e.frame_index, e.time_s) for e in result.events] == [
        (8, pytest.approx(0.8))
    ]
    # Output: only processed frames, at fps/step, so it still lasts 1 s.
    info = read_info(result.output_video)
    assert info.frame_count == 5
    assert info.fps == pytest.approx(FPS / 2)
    assert result.stats.output_fps == pytest.approx(FPS / 2)


def test_progress_is_increasing_and_ends_at_one(video: Path, tmp_path: Path) -> None:
    calls: list[float] = []
    run_fake(video, tmp_path, progress=calls.append)
    assert calls == sorted(calls)
    assert all(0 < c <= 1 for c in calls)
    assert calls[-1] == 1.0


def test_max_seconds_limits_the_run(video: Path, tmp_path: Path) -> None:
    detector = FakeDetector()
    result = run_fake(video, tmp_path, detector=detector, max_seconds=0.5)
    assert detector.frames_seen == [0, 1, 2, 3, 4]
    assert result.events == []  # the car only reaches the line at f=5


def test_new_detector_per_run(video: Path, tmp_path: Path) -> None:
    built: list[FakeDetector] = []

    def factory() -> FakeDetector:
        built.append(FakeDetector())
        return built[-1]

    results = [
        run(video, LINE, counter_config=CONFIG, output_path=tmp_path / f"{i}.mp4",
            detector_factory=factory)
        for i in range(2)
    ]  # fmt: skip
    assert len(built) == 2 and built[0] is not built[1]
    # A fresh LineCounter too: the second run counts the same crossing again.
    assert [len(r.events) for r in results] == [1, 1]


def test_duplicate_box_is_reported_as_clue(video: Path, tmp_path: Path) -> None:
    result = run_fake(video, tmp_path, detector=FakeDetector(with_duplicate=True))
    assert result.counts.total == 2  # counted twice: exactly what the clue is for
    [pair] = result.stats.possible_duplicates
    assert {pair.first.track_id, pair.second.track_id} == {1, 2}
    assert pair.iou > 0.5


def test_track_stats_use_processed_frames(video: Path, tmp_path: Path) -> None:
    result = run_fake(video, tmp_path, frame_step=2)
    summary = result.stats.tracks[1]
    assert summary.frames_seen == 5
    assert summary.gaps == 0  # skipped frames are not "gaps"
    assert summary.class_name == "car"


def test_warns_when_counter_forgets_before_tracker(video: Path, tmp_path: Path) -> None:
    config = CounterConfig(buffer_px=4, forget_after_frames=10)  # <= track_buffer 30
    with pytest.warns(UserWarning, match="forget_after_frames"):
        run(video, LINE, counter_config=config, output_path=tmp_path / "o.mp4",
            detector_factory=FakeDetector)  # fmt: skip


def test_no_warning_with_default_style_config(video: Path, tmp_path: Path) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        run_fake(video, tmp_path)


def test_bad_frame_step_raises(video: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        run_fake(video, tmp_path, frame_step=0)


# --- check_line (docs/02 API errors: zero-length line, line outside the frame) ---


def test_check_line_accepts_points_inside_and_on_the_edges() -> None:
    check_line(Line(Point(0, 0), Point(64, 48)), 64, 48)  # corners are allowed
    check_line(Line(Point(10.5, 3), Point(20, 40.25)), 64, 48)


def test_check_line_rejects_zero_length() -> None:
    with pytest.raises(ValueError, match="zero length"):
        check_line(Line(Point(5, 5), Point(5, 5)), 64, 48)


@pytest.mark.parametrize(
    "a, b, bad",
    [
        (Point(-1, 10), Point(20, 10), "A"),
        (Point(0, 10), Point(65, 10), "B"),
        (Point(0, 49), Point(20, 10), "A"),
        (Point(0, 10), Point(20, -0.5), "B"),
    ],
)
def test_check_line_rejects_points_outside_the_frame(a: Point, b: Point, bad: str) -> None:
    with pytest.raises(ValueError, match=f"point {bad}=.*outside the frame"):
        check_line(Line(a, b), 64, 48)


def test_run_checks_the_line_before_building_the_detector(
    video: Path, tmp_path: Path
) -> None:
    built = []

    def factory() -> FakeDetector:
        built.append(1)
        return FakeDetector()

    with pytest.raises(ValueError, match="outside the frame"):
        run(video, Line(Point(0, 24), Point(1280, 24)), output_path=tmp_path / "o.mp4",
            detector_factory=factory)  # fmt: skip
    assert built == []  # failed fast: no model would have been loaded
    assert not (tmp_path / "o.mp4").exists()


# Video sizes of the evaluation clips, from docs/samples.md (the videos are
# not in git). A new ground-truth file must add its size here.
CLIP_SIZES = {"sample": (1280, 720), "highway": (1920, 1080)}


@pytest.mark.parametrize(
    "gt_file", sorted((Path(__file__).parents[1] / "eval" / "ground_truth").glob("*.json"))
)
def test_ground_truth_lines_pass_check_line(gt_file: Path) -> None:
    """The M5 lines must keep working now that run() calls check_line()."""
    from counter.evaluation import load_ground_truth

    gt = load_ground_truth(gt_file)
    assert gt.clip in CLIP_SIZES, f"add the video size of {gt.clip!r} to CLIP_SIZES"
    check_line(gt.line, *CLIP_SIZES[gt.clip])
