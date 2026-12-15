"""FastAPI app: the 6 endpoints of docs/02 "HTTP API for Flutter Web" (M8, ADR-0014).

Run from the repo root (so `api` is importable):
    /home/amor/venvs/smart-counter/bin/uvicorn api.main:app --port 8000

This module only translates HTTP <-> JobManager calls:
    ValueError -> 400, unknown id -> 404, JobBusyError / not completed -> 409.
Endpoints are plain `def` (not async, CLAUDE.md rule 6): FastAPI runs them in
its thread pool, so a slow upload does not block other requests.
"""

import dataclasses
import os
from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from counter.constants import VEHICLE_CLASSES
from counter.pipeline import DEFAULT_FRAME_STEP, DetectorLike
from counter.types import Line, Point
from counter.video_io import encode_jpeg, read_first_frame

from .jobs import Job, JobBusyError, JobManager, VideoRecord, check_job_input

# Flutter Web dev server: flutter run -d chrome --web-port 8080 (docs/02, CORS).
ALLOWED_ORIGINS = ["http://localhost:8080"]

# api/main.py -> repo root is parents[1]. Same data folder and env var as the
# Streamlit app (ADR-0013): COUNTER_DATA_DIR moves it (tests).
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "data"


# ---------------------------------------------------------------- request body


class PointIn(BaseModel):
    x: float
    y: float


class LineIn(BaseModel):
    a: PointIn
    b: PointIn

    def to_line(self) -> Line:
        return Line(Point(self.a.x, self.a.y), Point(self.b.x, self.b.y))


class JobIn(BaseModel):
    """Body of POST /videos/{id}/jobs. Pydantic checks the TYPES; the value
    rules (line in frame, known classes, frame_step >= 1, max_seconds >= 0)
    are in jobs.check_job_input, one plain function."""

    line: LineIn
    classes: list[int] = Field(default_factory=lambda: list(VEHICLE_CLASSES))
    frame_step: int = DEFAULT_FRAME_STEP
    max_seconds: float = 0.0  # 0 = whole video (same meaning as the Streamlit app)


# ------------------------------------------------------------------- the app


def create_app(
    data_dir: str | Path | None = None,
    detector_factory: Callable[[], DetectorLike] | None = None,
) -> FastAPI:
    """Build the app. Tests pass a temp data_dir and a fake detector_factory;
    production uses the defaults (real model, a new Detector per job)."""
    if data_dir is None:
        data_dir = os.environ.get("COUNTER_DATA_DIR", DEFAULT_DATA_DIR)
    manager = JobManager(data_dir, detector_factory)

    app = FastAPI(title="Smart Object Counter API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    @app.exception_handler(RequestValidationError)
    def bad_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        """FastAPI answers a body/form that does not match the schema with 422.
        docs/02 promises 400 for every invalid input, so one rule here maps it.
        Same body shape as FastAPI's: {"detail": [ ...errors... ]}."""
        return JSONResponse(
            status_code=400, content={"detail": jsonable_encoder(exc.errors())}
        )

    def video_or_404(video_id: str) -> VideoRecord:
        video = manager.get_video(video_id)
        if video is None:
            raise HTTPException(404, f"unknown video id {video_id!r}")
        return video

    def job_or_404(job_id: str) -> Job:
        job = manager.get_job(job_id)
        if job is None:
            raise HTTPException(404, f"unknown job id {job_id!r}")
        return job

    def completed_or_409(job_id: str) -> Job:
        job = job_or_404(job_id)
        if job.status != "completed":
            raise HTTPException(409, f"job is {job.status!r}, not 'completed'")
        return job

    @app.post("/videos", status_code=201)
    def upload_video(file: UploadFile = File(...)) -> dict:
        try:
            video = manager.add_video(file.filename or "", file.file)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        info = video.info
        return {
            "video_id": video.video_id,
            "width": info.width,
            "height": info.height,
            "fps": info.fps,
        }

    @app.get("/videos/{video_id}/first-frame")
    def first_frame(video_id: str) -> Response:
        video = video_or_404(video_id)
        jpeg = encode_jpeg(read_first_frame(video.path))
        return Response(content=jpeg, media_type="image/jpeg")

    @app.post("/videos/{video_id}/jobs", status_code=201)
    def start_job(video_id: str, body: JobIn) -> dict:
        # Order: 404 (unknown video) -> 400 (bad input) -> 409 (busy), ADR-0014.
        video = video_or_404(video_id)
        line = body.line.to_line()
        try:
            check_job_input(
                video.info, line, body.classes, body.frame_step, body.max_seconds
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        try:
            job = manager.start_job(
                video, line, body.classes, body.frame_step, body.max_seconds
            )
        except JobBusyError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"job_id": job.job_id}

    @app.get("/jobs/{job_id}")
    def job_status(job_id: str) -> dict:
        job = job_or_404(job_id)
        body: dict = {"status": job.status, "progress": job.progress}
        if job.status == "completed" and job.counts is not None:
            body["counts"] = dataclasses.asdict(job.counts)
        if job.status == "failed":
            body["error"] = job.error
        return body

    @app.get("/jobs/{job_id}/video")
    def job_video(job_id: str) -> FileResponse:
        # FileResponse handles HTTP Range itself (206), so the browser can seek.
        return FileResponse(completed_or_409(job_id).video_path, media_type="video/mp4")

    @app.get("/jobs/{job_id}/events.csv")
    def job_csv(job_id: str) -> FileResponse:
        return FileResponse(
            completed_or_409(job_id).csv_path,
            media_type="text/csv",
            filename="events.csv",  # Content-Disposition: attachment -> a download
        )

    return app


app = create_app()
