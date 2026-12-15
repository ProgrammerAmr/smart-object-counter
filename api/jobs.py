"""Uploaded videos and counting jobs, kept in memory (M8, ADR-0011, ADR-0014).

Plain Python, no FastAPI here: main.py turns HTTP requests into calls to
JobManager and its errors into status codes. That keeps the job logic
readable on its own and the HTTP layer thin.

Job model (ADR-0011):
- one job at a time (CPU-only laptop): start_job raises JobBusyError while a
  job is running (-> HTTP 409);
- each job runs pipeline.run() in its own background threading.Thread;
- all job/video records live in dicts protected by ONE threading.Lock, because
  the worker thread writes progress while request threads read it;
- files: uploads in <data>/jobs/uploads/<video_id>.mp4,
  outputs in <data>/jobs/<job_id>/output.mp4 and events.csv.
"""

import logging
import math
import shutil
import threading
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import BinaryIO

from counter.detector import VEHICLE_CLASSES
from counter.events import Counts
from counter.export import write_csv
from counter.pipeline import DetectorLike, check_line, run
from counter.types import Line
from counter.video_io import VideoInfo, read_first_frame, read_info

logger = logging.getLogger(__name__)

# FR-1: MP4 only. ".mpeg4" is the same container (same rule as the Streamlit app).
ALLOWED_SUFFIXES = (".mp4", ".mpeg4")


class JobBusyError(Exception):
    """A job is already running (one job at a time)."""


@dataclass(frozen=True)
class VideoRecord:
    video_id: str
    path: Path
    info: VideoInfo


@dataclass(frozen=True)
class Job:
    """One counting run. Frozen: the manager replaces the record on every change,
    so a copy handed to a request thread can never change under its feet."""

    job_id: str
    video_id: str
    out_dir: Path
    status: str = "running"  # running | completed | failed
    progress: float = 0.0  # fraction 0.0-1.0 from pipeline.run's callback
    counts: Counts | None = None  # only when completed (ADR-0010)
    error: str | None = None  # only when failed

    @property
    def video_path(self) -> Path:
        return self.out_dir / "output.mp4"

    @property
    def csv_path(self) -> Path:
        return self.out_dir / "events.csv"


def check_job_input(
    info: VideoInfo,
    line: Line,
    classes: Sequence[int],
    frame_step: int,
    max_seconds: float,
) -> None:
    """Raise ValueError if a job with these settings cannot run (-> HTTP 400).

    Checked BEFORE the job starts, so the client gets the error at once,
    not as a failed job after the model has loaded (docs/02, Errors).
    The line rule is the core's own check_line, shared with the Streamlit app.
    """
    check_line(line, info.width, info.height)
    if not classes:
        raise ValueError("classes must not be empty")
    unknown = sorted(set(classes) - set(VEHICLE_CLASSES))
    if unknown:
        raise ValueError(
            f"unknown class ids {unknown}: allowed are {list(VEHICLE_CLASSES)} "
            "(car, motorcycle, bus, truck)"
        )
    if frame_step < 1:
        raise ValueError(f"frame_step must be >= 1, got {frame_step}")
    # isfinite: JSON parsers accept "Infinity"/"NaN"; inf would only crash later
    # inside run() (round(inf * fps)), as a failed job instead of a clear 400.
    if not math.isfinite(max_seconds) or max_seconds < 0:
        raise ValueError(
            f"max_seconds must be >= 0 (0 = whole video), got {max_seconds}"
        )


class JobManager:
    def __init__(
        self,
        data_dir: str | Path,
        detector_factory: Callable[[], DetectorLike] | None = None,
    ) -> None:
        """detector_factory: None in production, so pipeline.run() builds a NEW
        Detector for every job (no shared tracker state, ADR-0013). Tests pass
        a fake. Folders are created on first use, not here."""
        self.jobs_dir = Path(data_dir) / "jobs"
        self.uploads_dir = self.jobs_dir / "uploads"
        self._detector_factory = detector_factory
        self._lock = threading.Lock()
        self._videos: dict[str, VideoRecord] = {}
        self._jobs: dict[str, Job] = {}

    # ---------------------------------------------------------------- videos

    def add_video(self, filename: str, data: BinaryIO) -> VideoRecord:
        """Save an upload as uploads/<video_id>.mp4 and check that it is a video.

        The bytes are streamed to disk (copyfileobj), never held in memory.
        The user's file name only decides the suffix check; it never reaches
        the file system. A file that is empty or that OpenCV cannot read is
        deleted again and ValueError is raised (-> HTTP 400).
        """
        if Path(filename).suffix.lower() not in ALLOWED_SUFFIXES:
            raise ValueError(f"{filename!r} is not an MP4 file (allowed: .mp4, .mpeg4)")
        video_id = uuid.uuid4().hex
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        path = self.uploads_dir / f"{video_id}.mp4"
        with path.open("wb") as out:
            shutil.copyfileobj(data, out)
        try:
            if path.stat().st_size == 0:
                raise ValueError(f"{filename!r} is empty")
            info = read_info(path)
            read_first_frame(path)  # header alone is not enough: one frame must decode
        except ValueError:
            path.unlink(missing_ok=True)
            raise
        record = VideoRecord(video_id, path, info)
        with self._lock:
            self._videos[video_id] = record
        return record

    def get_video(self, video_id: str) -> VideoRecord | None:
        with self._lock:
            return self._videos.get(video_id)

    # ------------------------------------------------------------------ jobs

    def get_job(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def start_job(
        self,
        video: VideoRecord,
        line: Line,
        classes: Sequence[int],
        frame_step: int,
        max_seconds: float,
    ) -> Job:
        """Create the job record and start its thread. Raises JobBusyError.

        "Is a job running?" and "add the new job" happen inside the SAME lock:
        otherwise two requests at the same moment could both see "no job
        running" and both start a run.
        """
        with self._lock:
            if any(job.status == "running" for job in self._jobs.values()):
                raise JobBusyError("a job is already running: wait until it ends")
            job_id = uuid.uuid4().hex
            job = Job(job_id, video.video_id, self.jobs_dir / job_id)
            self._jobs[job_id] = job
        thread = threading.Thread(
            target=self._work,
            args=(job, video.path, line, list(classes), frame_step, max_seconds),
            name=f"job-{job_id[:8]}",
            daemon=True,  # Ctrl+C on uvicorn does not wait for a long run
        )
        thread.start()
        return job

    def _update(self, job_id: str, **changes: object) -> None:
        with self._lock:
            self._jobs[job_id] = replace(self._jobs[job_id], **changes)

    def _work(
        self,
        job: Job,
        video_path: Path,
        line: Line,
        classes: list[int],
        frame_step: int,
        max_seconds: float,
    ) -> None:
        """Runs in the background thread. Every exception ends as status
        "failed" with an error message: a job is never stuck in "running"."""
        try:
            job.out_dir.mkdir(parents=True, exist_ok=True)
            result = run(
                video_path,
                line,
                classes=classes,
                frame_step=frame_step,
                progress=lambda fraction: self._update(job.job_id, progress=fraction),
                output_path=job.video_path,
                max_seconds=max_seconds if max_seconds > 0 else None,
                detector_factory=self._detector_factory,
            )
            write_csv(result.events, job.csv_path)
        except Exception as exc:  # noqa: BLE001 (any error must end the job)
            logger.exception("job %s failed", job.job_id)
            self._update(
                job.job_id, status="failed", error=f"{type(exc).__name__}: {exc}"
            )
            return
        # "completed" only now, after the CSV is written: a client that sees
        # "completed" can always download both files.
        self._update(job.job_id, status="completed", progress=1.0, counts=result.counts)
