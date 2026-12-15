"""Tests for src/counter/constants.py: the shared product rules (ADR-0016)."""

import pytest

from counter import detector
from counter.constants import (
    ALLOWED_VIDEO_SUFFIXES,
    VEHICLE_CLASS_NAMES,
    VEHICLE_CLASSES,
    check_video_name,
)


def test_vehicle_classes_are_the_ids_of_the_name_table() -> None:
    assert VEHICLE_CLASSES == (2, 3, 5, 7)
    assert VEHICLE_CLASS_NAMES == {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}


def test_detector_uses_the_same_class_ids() -> None:
    # detector.py imports the constant: one source, not a copy.
    assert detector.VEHICLE_CLASSES is VEHICLE_CLASSES


@pytest.mark.parametrize("name", ["clip.mp4", "CLIP.MP4", "a.b.mpeg4", "x.Mp4"])
def test_check_video_name_accepts_mp4_names(name: str) -> None:
    check_video_name(name)  # no error


@pytest.mark.parametrize("name", ["clip.avi", "clip.mp4.txt", "mp4", "", ".mp4"])
def test_check_video_name_rejects_other_names(name: str) -> None:
    # ".mp4" alone is a hidden file with NO suffix for pathlib (same as before M7).
    with pytest.raises(ValueError, match="not an MP4 file"):
        check_video_name(name)


def test_error_message_lists_the_allowed_suffixes() -> None:
    with pytest.raises(ValueError, match=r"allowed: \.mp4, \.mpeg4"):
        check_video_name("clip.avi")
    assert ALLOWED_VIDEO_SUFFIXES == (".mp4", ".mpeg4")
