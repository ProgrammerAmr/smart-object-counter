"""Shared product rules: which classes we count and which files we accept.

One source of truth (ADR-0016). Before M7 these values were copied in
app/ui_helpers.py, api/jobs.py and scripts/run_pipeline.py.
Standard library only, so any module can import it.

The Flutter app keeps its own copy of the class table (flutter_app/lib/models.dart):
Dart cannot import Python, and the API has no "list classes" endpoint yet
(known gap, ADR-0015).
"""

from pathlib import PurePath

# COCO class ids -> names of the vehicle classes we count (docs/01, FR-3).
# The order is the order shown in the UIs.
VEHICLE_CLASS_NAMES: dict[int, str] = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}

# The default for detection and the only ids the API accepts: (2, 3, 5, 7).
VEHICLE_CLASSES: tuple[int, ...] = tuple(VEHICLE_CLASS_NAMES)

# FR-1: MP4 only. Streamlit's uploader with type=["mp4"] also lets ".mpeg4"
# through (same container), so both front ends accept it and save it as .mp4.
ALLOWED_VIDEO_SUFFIXES: tuple[str, ...] = (".mp4", ".mpeg4")


def check_video_name(name: str) -> None:
    """Raise ValueError if a file name does not end in an allowed suffix.

    Only the name is checked here; the content is checked later by really
    reading a frame (video_io.read_first_frame).
    """
    if PurePath(name).suffix.lower() not in ALLOWED_VIDEO_SUFFIXES:
        allowed = ", ".join(ALLOWED_VIDEO_SUFFIXES)
        raise ValueError(f"{name!r} is not an MP4 file (allowed: {allowed})")
