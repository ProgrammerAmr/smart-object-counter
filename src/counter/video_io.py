"""Read video frames and write a browser-playable H.264 MP4.

Reading uses OpenCV (cv2.VideoCapture). Writing does NOT use cv2.VideoWriter:
the pip build of OpenCV cannot encode H.264 (no libx264), and its mp4v output
does not play in Chrome or Firefox. Instead we start the ffmpeg binary that
ships inside the imageio-ffmpeg package and pipe raw BGR frames into it
(ADR-0008). ffmpeg runs as a separate process, so encoding runs in parallel
with detection.

Browser rules the writer follows (all checked in ADR-0008):
- codec H.264 (libx264) with pixel format yuv420p: browsers do not play
  High 4:4:4, the profile you get from RGB input without -pix_fmt;
- width and height even (yuv420p needs that): odd sizes are padded by
  1 pixel, never resized;
- "+faststart": the index (moov atom) goes to the start of the file, so a
  browser can start playing before the whole file is downloaded.
"""

import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType

import cv2
import imageio_ffmpeg
import numpy as np


@dataclass(frozen=True)
class VideoInfo:
    """Basic facts about a video file.

    frame_count comes from the container header and can be slightly wrong for
    some files: use it for progress bars, not for logic.
    """

    fps: float
    width: int
    height: int
    frame_count: int


def _open(path: str | Path) -> cv2.VideoCapture:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError(f"cannot open video: {path}")
    return cap


def read_info(path: str | Path) -> VideoInfo:
    """fps, size and frame count of a video. Raises ValueError if unreadable."""
    cap = _open(path)
    try:
        info = VideoInfo(
            fps=float(cap.get(cv2.CAP_PROP_FPS)),
            width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            frame_count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
        )
    finally:
        cap.release()
    if info.fps <= 0:
        raise ValueError(f"video reports fps={info.fps}: cannot compute timestamps")
    return info


def iter_frames(
    path: str | Path, step: int = 1, max_frames: int | None = None
) -> Iterator[tuple[int, np.ndarray]]:
    """Yield (frame_index, BGR frame) for every `step`-th frame: 0, step, 2*step, ...

    - frame_index is the index in the ORIGINAL video, so time = frame_index / fps
      stays correct with frame skipping.
    - max_frames limits how many source frames are read (e.g. the first 20 s).
    - Skipped frames use cap.grab(): the frame is still decoded (H.264 needs
      the previous frames to decode the next one) but not converted to a BGR
      array, which saves a little time. Seeking with CAP_PROP_POS_FRAMES would
      be slower and is not frame-exact for every file.
    """
    if step < 1:
        raise ValueError(f"step must be >= 1, got {step}")
    cap = _open(path)
    try:
        index = 0
        while max_frames is None or index < max_frames:
            if index % step == 0:
                ok, frame = cap.read()
                if not ok:
                    break
                yield index, frame
            elif not cap.grab():
                break
            index += 1
    finally:
        cap.release()


def read_first_frame(path: str | Path) -> np.ndarray:
    """The first frame of a video as a BGR array (for the line preview in the UI).

    Raises ValueError if the file cannot be opened or has no readable frame
    (e.g. a renamed text file, or a header without any video data).
    Reuses iter_frames, so it opens the file the same way the pipeline does.
    """
    for _index, frame in iter_frames(path, step=1, max_frames=1):
        return frame
    raise ValueError(f"no frame could be read from {path}")


def encode_jpeg(frame: np.ndarray, quality: int = 90) -> bytes:
    """Encode a BGR uint8 frame as JPEG bytes (for the API's first-frame endpoint, M8).

    Lives in the core so the HTTP adapter (api/) never imports cv2 (ADR-0011).
    quality: 0-100, higher = better and bigger (OpenCV's default is 95; 90 is
    still sharp for drawing a line and about 30 % smaller).
    Raises ValueError for a bad quality or a frame OpenCV cannot encode.
    """
    if not 0 <= quality <= 100:
        raise ValueError(f"quality must be in 0..100, got {quality}")
    if frame.dtype != np.uint8 or frame.ndim != 3 or frame.shape[2] != 3:
        raise ValueError(
            f"frame must be a uint8 BGR image (H, W, 3), got {frame.dtype} {frame.shape}"
        )
    ok, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("OpenCV could not encode the frame as JPEG")
    return buffer.tobytes()


class H264Writer:
    """Write BGR frames to a browser-playable H.264 MP4 through ffmpeg.

    Usage:
        with H264Writer("out.mp4", fps=30, size=(1280, 720)) as writer:
            writer.write(frame)   # BGR uint8 array of shape (720, 1280, 3)

    The file is complete only after close() (or the end of the with-block).
    """

    def __init__(
        self,
        path: str | Path,
        fps: float,
        size: tuple[int, int],
        crf: int = 23,
        preset: str = "veryfast",
    ) -> None:
        """size is (width, height) of the frames you will write.

        crf: quality, lower = better and bigger (23 is libx264's default).
        preset: speed vs file size; "veryfast" keeps CPU free for detection.
        """
        if fps <= 0:
            raise ValueError(f"fps must be > 0, got {fps}")
        self._path = Path(path)
        self._width, self._height = size
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # ffmpeg's messages go to a temp file, not a pipe: a full stderr pipe
        # that nobody reads would block ffmpeg, and then our write() forever.
        self._stderr = tempfile.TemporaryFile()
        cmd = [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-y",  # overwrite the output file
            "-loglevel", "error",
            # input: raw BGR bytes on stdin, exactly what OpenCV frames are
            "-f", "rawvideo",
            "-pix_fmt", "bgr24",
            "-s", f"{self._width}x{self._height}",
            "-r", f"{fps}",
            "-i", "-",
            # pad odd sizes up to even ones (no-op for even sizes; never resizes)
            "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v", "libx264",
            "-preset", preset,
            "-crf", str(crf),
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(self._path),
        ]  # fmt: skip
        self._process = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stderr=self._stderr
        )
        self.frames_written = 0

    @property
    def path(self) -> Path:
        return self._path

    def write(self, frame: np.ndarray) -> None:
        """Append one BGR uint8 frame. Its size must match the size given at start."""
        expected = (self._height, self._width, 3)
        if frame.shape != expected or frame.dtype != np.uint8:
            raise ValueError(
                f"frame must be uint8 with shape {expected}, "
                f"got {frame.dtype} {frame.shape}"
            )
        assert self._process.stdin is not None
        try:
            self._process.stdin.write(np.ascontiguousarray(frame).tobytes())
        except BrokenPipeError:
            self._process.wait()
            raise RuntimeError(f"ffmpeg stopped early: {self._ffmpeg_errors()}")
        self.frames_written += 1

    def close(self) -> None:
        """Finish the file. Raises RuntimeError if ffmpeg reports a failure."""
        if self._process.stdin is not None and not self._process.stdin.closed:
            try:
                self._process.stdin.close()  # flushes; ffmpeg then finishes the file
            except BrokenPipeError:
                pass  # ffmpeg already died; its exit code and stderr say why
        code = self._process.wait()
        errors = self._ffmpeg_errors()
        self._stderr.close()
        if code != 0:
            raise RuntimeError(f"ffmpeg failed (exit code {code}): {errors}")

    def _ffmpeg_errors(self) -> str:
        if self._stderr.closed:
            return ""
        self._stderr.seek(0)
        return self._stderr.read().decode(errors="replace").strip()

    def __enter__(self) -> "H264Writer":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if exc_type is None:
            self.close()
            return
        # An error is already on its way out: still stop ffmpeg, but do not
        # hide the original error behind a second one from close().
        try:
            self.close()
        except RuntimeError:
            pass
