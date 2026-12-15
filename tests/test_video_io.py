"""Tests for counter.video_io with tiny synthetic videos (no sample clip, no model).

Each frame gets a different brightness (frame i is filled with value 20*i), so
after a round trip through H.264 we can tell WHICH frame we got back, even
though the codec is lossy.
"""

import re
import subprocess
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np
import pytest

from counter.video_io import (
    H264Writer,
    encode_jpeg,
    iter_frames,
    read_first_frame,
    read_info,
)


def make_video(
    path: Path, n: int = 10, size: tuple[int, int] = (64, 48), fps: float = 10.0
) -> Path:
    width, height = size
    with H264Writer(path, fps=fps, size=size) as writer:
        for i in range(n):
            writer.write(np.full((height, width, 3), 20 * i, dtype=np.uint8))
    return path


def probe(path: Path) -> str:
    """ffmpeg's own description of the video stream, e.g.
    'Video: h264 (High) (avc1 / ...), yuv420p(progressive), 64x48, ...'.
    (ffprobe is not bundled with imageio-ffmpeg; `ffmpeg -i` prints the same.)"""
    out = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", str(path)],
        capture_output=True,
        text=True,
    ).stderr
    match = re.search(r"Video: .*", out)
    assert match, out
    return match.group(0)


def test_writes_browser_compatible_h264(tmp_path: Path) -> None:
    path = make_video(tmp_path / "out.mp4")
    stream = probe(path)
    assert "h264" in stream
    assert "yuv420p" in stream  # not yuv444p: browsers refuse High 4:4:4
    assert "64x48" in stream


def test_faststart_puts_index_before_data(tmp_path: Path) -> None:
    data = (make_video(tmp_path / "out.mp4")).read_bytes()
    assert data.index(b"moov") < data.index(b"mdat")


def test_round_trip_keeps_frame_count_size_and_order(tmp_path: Path) -> None:
    path = make_video(tmp_path / "out.mp4", n=10)
    info = read_info(path)
    assert (info.width, info.height, info.frame_count) == (64, 48, 10)
    assert info.fps == pytest.approx(10.0)

    frames = list(iter_frames(path))
    assert [i for i, _ in frames] == list(range(10))
    for i, frame in frames:
        assert frame.shape == (48, 64, 3)
        assert (
            abs(float(frame.mean()) - 20 * i) < 8
        )  # lossy (YUV conversion), but frames are 20 apart


def test_odd_size_is_padded_not_resized(tmp_path: Path) -> None:
    path = make_video(tmp_path / "odd.mp4", n=3, size=(63, 47))
    info = read_info(path)
    assert (info.width, info.height) == (64, 48)


def test_step_keeps_original_indices(tmp_path: Path) -> None:
    path = make_video(tmp_path / "out.mp4", n=10)
    frames = list(iter_frames(path, step=3))
    assert [i for i, _ in frames] == [0, 3, 6, 9]
    for i, frame in frames:  # the frame really is frame i, not the next one read
        assert abs(float(frame.mean()) - 20 * i) < 8


def test_max_frames_limits_source_frames(tmp_path: Path) -> None:
    path = make_video(tmp_path / "out.mp4", n=10)
    assert [i for i, _ in iter_frames(path, step=2, max_frames=5)] == [0, 2, 4]
    assert [i for i, _ in iter_frames(path, max_frames=100)] == list(range(10))


def test_bad_step_raises(tmp_path: Path) -> None:
    path = make_video(tmp_path / "out.mp4", n=2)
    with pytest.raises(ValueError):
        list(iter_frames(path, step=0))


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        read_info(tmp_path / "nope.mp4")


def test_wrong_frame_size_raises(tmp_path: Path) -> None:
    with H264Writer(tmp_path / "out.mp4", fps=10, size=(64, 48)) as writer:
        writer.write(np.zeros((48, 64, 3), np.uint8))
        with pytest.raises(ValueError):
            writer.write(np.zeros((10, 10, 3), np.uint8))


def test_read_first_frame_returns_frame_zero(tmp_path: Path) -> None:
    path = make_video(tmp_path / "v.mp4", n=5, size=(64, 48))
    frame = read_first_frame(path)
    assert frame.shape == (48, 64, 3)
    # make_video fills frame i with brightness 20*i: frame 0 is (almost) black.
    assert float(frame.mean()) < 5


def test_read_first_frame_of_a_non_video_raises(tmp_path: Path) -> None:
    fake = tmp_path / "not_a_video.mp4"
    fake.write_text("hello, I am a text file")
    with pytest.raises(ValueError):
        read_first_frame(fake)


def test_read_first_frame_of_a_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        read_first_frame(tmp_path / "nope.mp4")


def test_encode_jpeg_round_trip_keeps_size_and_brightness() -> None:
    frame = np.full((48, 64, 3), 120, dtype=np.uint8)
    data = encode_jpeg(frame)
    assert data[:2] == b"\xff\xd8"  # JPEG files start with the SOI marker FF D8
    decoded = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    assert decoded.shape == (48, 64, 3)
    assert abs(float(decoded.mean()) - 120) < 3  # lossy, but a flat image stays flat


@pytest.mark.parametrize(
    "bad",
    [np.zeros((48, 64), np.uint8), np.zeros((48, 64, 3), np.float32)],
    ids=["grayscale", "float"],
)
def test_encode_jpeg_rejects_non_bgr_uint8(bad: np.ndarray) -> None:
    with pytest.raises(ValueError):
        encode_jpeg(bad)


def test_encode_jpeg_rejects_bad_quality() -> None:
    with pytest.raises(ValueError):
        encode_jpeg(np.zeros((8, 8, 3), np.uint8), quality=101)
