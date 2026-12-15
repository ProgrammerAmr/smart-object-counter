"""HTTP tests for api/ (M8) with FastAPI's TestClient. No model is loaded:
the app gets a FAKE detector factory, like tests/test_pipeline.py.

Scene: a 160x120 video, 20 frames at 10 fps. One car (track 1) moves straight
down across the horizontal line A=(0, 60) -> B=(160, 60). Its box bottom is at
y = 20 + 5*f in frame f. With the default CounterConfig (buffer 10 px, confirm
2) it is counted once, as "B->A" (moving down = from side "-" to "+", docs/05),
around frame 12, with spare frames after it.

Jobs run in a real background thread, so tests poll GET /jobs/{id} like a
client would. Every poll loop has a timeout: a bug fails the test, it never
hangs the suite. The blocking fake waits on an Event that the fixture always
releases at teardown.

The `slow` test runs the real model on data/sample.mp4 (~1.5 min).
Skip it with: pytest -m "not slow".
"""

import threading
import time
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from counter.pipeline import DEFAULT_WEIGHTS
from counter.types import TrackedObject
from counter.video_io import H264Writer

FPS = 10.0
N_FRAMES = 20
SIZE = (160, 120)  # width, height
LINE = {"a": {"x": 0, "y": 60}, "b": {"x": 160, "y": 60}}
ORIGIN = "http://localhost:8080"

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample.mp4"


@pytest.fixture(scope="module")
def video_bytes(tmp_path_factory: pytest.TempPathFactory) -> bytes:
    path = tmp_path_factory.mktemp("video") / "synthetic.mp4"
    width, height = SIZE
    with H264Writer(path, fps=FPS, size=SIZE) as writer:
        for f in range(N_FRAMES):
            writer.write(np.full((height, width, 3), 10 * f, dtype=np.uint8))
    return path.read_bytes()


class FakeDetector:
    """Scripted car. The frame number is the call count (tests use step 1)."""

    track_buffer = 30

    def __init__(self, mode: str, gate: threading.Event) -> None:
        self.mode = mode
        self.gate = gate
        self.calls = 0

    def track(self, frame: np.ndarray) -> list[TrackedObject]:
        f = self.calls
        self.calls += 1
        if self.mode == "fail":
            raise RuntimeError("boom from the fake detector")
        if self.mode == "block":
            # Wait until the test releases the gate (timeout: never forever).
            self.gate.wait(timeout=10)
        bottom = 20.0 + 5.0 * f
        return [TrackedObject(1, 2, "car", (70.0, bottom - 10.0, 90.0, bottom), 0.9)]


class FakeFactory:
    """The app's detector_factory. Tests set .mode before starting a job and
    read .detectors to see how many detectors were built."""

    def __init__(self) -> None:
        self.mode = "ok"
        self.gate = threading.Event()
        self.detectors: list[FakeDetector] = []

    def __call__(self) -> FakeDetector:
        detector = FakeDetector(self.mode, self.gate)
        self.detectors.append(detector)
        return detector


@pytest.fixture
def factory() -> Iterator[FakeFactory]:
    fake = FakeFactory()
    yield fake
    fake.gate.set()  # always release a blocked job thread


@pytest.fixture
def client(tmp_path: Path, factory: FakeFactory) -> TestClient:
    return TestClient(create_app(tmp_path / "data", detector_factory=factory))


def upload(client: TestClient, data: bytes, name: str = "clip.mp4") -> dict:
    response = client.post("/videos", files={"file": (name, data, "video/mp4")})
    assert response.status_code == 201, response.text
    return response.json()


def start(client: TestClient, video_id: str, **body: object) -> str:
    body.setdefault("line", LINE)
    body.setdefault("frame_step", 1)
    response = client.post(f"/videos/{video_id}/jobs", json=body)
    assert response.status_code == 201, response.text
    return response.json()["job_id"]


def wait_done(client: TestClient, job_id: str, timeout: float = 30.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = client.get(f"/jobs/{job_id}").json()
        if body["status"] != "running":
            return body
        time.sleep(0.05)
    pytest.fail(f"job {job_id} still running after {timeout} s")


def wait_calls(factory: FakeFactory, timeout: float = 10.0) -> None:
    """Wait until the blocked fake is inside track() (the job really runs)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if factory.detectors and factory.detectors[-1].calls > 0:
            return
        time.sleep(0.01)
    pytest.fail("the job thread never called the detector")


# --------------------------------------------------------------------- upload


def test_upload_returns_id_size_and_fps(client: TestClient, video_bytes: bytes) -> None:
    body = upload(client, video_bytes)
    assert len(body["video_id"]) == 32
    assert (body["width"], body["height"]) == SIZE
    assert body["fps"] == pytest.approx(FPS)


def test_upload_is_saved_under_data_jobs_uploads(
    client: TestClient, video_bytes: bytes, tmp_path: Path
) -> None:
    video_id = upload(client, video_bytes)["video_id"]
    saved = tmp_path / "data" / "jobs" / "uploads" / f"{video_id}.mp4"
    assert saved.read_bytes() == video_bytes


@pytest.mark.parametrize(
    ("name", "data"),
    [("clip.avi", b"x"), ("clip.mp4", b""), ("clip.mp4", b"hello, I am text")],
    ids=["wrong-suffix", "empty", "not-a-video"],
)
def test_bad_upload_is_400_and_not_kept(
    client: TestClient, tmp_path: Path, name: str, data: bytes
) -> None:
    response = client.post("/videos", files={"file": (name, data, "video/mp4")})
    assert response.status_code == 400
    uploads = tmp_path / "data" / "jobs" / "uploads"
    assert not uploads.exists() or list(uploads.iterdir()) == []


def test_upload_without_file_field_is_400(client: TestClient) -> None:
    assert client.post("/videos").status_code == 400  # 422 mapped to 400


# ---------------------------------------------------------------- first frame


def test_first_frame_is_a_jpeg(client: TestClient, video_bytes: bytes) -> None:
    video_id = upload(client, video_bytes)["video_id"]
    response = client.get(f"/videos/{video_id}/first-frame")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content[:2] == b"\xff\xd8"


@pytest.mark.parametrize(
    "path",
    [
        "/videos/nope/first-frame",
        "/jobs/nope",
        "/jobs/nope/video",
        "/jobs/nope/events.csv",
    ],
)
def test_unknown_ids_are_404(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 404


def test_job_for_unknown_video_is_404(client: TestClient) -> None:
    response = client.post("/videos/nope/jobs", json={"line": LINE})
    assert response.status_code == 404


# ------------------------------------------------------------ the happy path


def test_job_runs_to_completed_with_counts_video_and_csv(
    client: TestClient, factory: FakeFactory, video_bytes: bytes, tmp_path: Path
) -> None:
    video_id = upload(client, video_bytes)["video_id"]
    job_id = start(client, video_id)
    body = wait_done(client, job_id)

    assert body == {
        "status": "completed",
        "progress": 1.0,
        "counts": {
            "by_direction": {"A->B": 0, "B->A": 1},
            "by_class": {"car": {"A->B": 0, "B->A": 1}},
            "total": 1,
        },
    }
    assert len(factory.detectors) == 1  # a new detector per job, built once
    assert factory.detectors[0].calls == N_FRAMES

    job_dir = tmp_path / "data" / "jobs" / job_id
    assert (job_dir / "output.mp4").exists() and (job_dir / "events.csv").exists()

    video = client.get(f"/jobs/{job_id}/video")
    assert video.status_code == 200
    assert video.headers["content-type"] == "video/mp4"
    assert video.headers["accept-ranges"] == "bytes"
    assert video.content == (job_dir / "output.mp4").read_bytes()

    csv = client.get(f"/jobs/{job_id}/events.csv")
    assert csv.status_code == 200
    assert csv.headers["content-type"].startswith("text/csv")
    assert "attachment" in csv.headers["content-disposition"]
    lines = csv.text.splitlines()
    assert lines[0] == "frame_index,time_s,track_id,class_name,direction"
    assert len(lines) == 2 and lines[1].endswith(",1,car,B->A")


def test_video_supports_range_requests_for_seeking(
    client: TestClient, video_bytes: bytes
) -> None:
    """docs/02: seeking in the browser needs 206 Partial Content. Starlette's
    FileResponse (1.10.0) does it without custom code."""
    job_id = start(client, upload(client, video_bytes)["video_id"])
    wait_done(client, job_id)
    full = client.get(f"/jobs/{job_id}/video").content

    part = client.get(f"/jobs/{job_id}/video", headers={"Range": "bytes=0-99"})
    assert part.status_code == 206
    assert part.headers["content-range"] == f"bytes 0-99/{len(full)}"
    assert part.content == full[:100]

    tail = client.get(f"/jobs/{job_id}/video", headers={"Range": "bytes=100-"})
    assert tail.status_code == 206
    assert tail.content == full[100:]


def test_two_jobs_build_two_detectors(
    client: TestClient, factory: FakeFactory, video_bytes: bytes
) -> None:
    video_id = upload(client, video_bytes)["video_id"]
    wait_done(client, start(client, video_id))
    wait_done(client, start(client, video_id))
    assert len(factory.detectors) == 2
    assert factory.detectors[0] is not factory.detectors[1]


def test_max_seconds_limits_the_run(
    client: TestClient, factory: FakeFactory, video_bytes: bytes
) -> None:
    job_id = start(client, upload(client, video_bytes)["video_id"], max_seconds=1.0)
    assert wait_done(client, job_id)["status"] == "completed"
    assert factory.detectors[0].calls == 10  # 1 s at 10 fps, not all 20 frames


def test_defaults_classes_and_frame_step(
    client: TestClient, factory: FakeFactory, video_bytes: bytes
) -> None:
    video_id = upload(client, video_bytes)["video_id"]
    response = client.post(f"/videos/{video_id}/jobs", json={"line": LINE})
    assert response.status_code == 201
    assert wait_done(client, response.json()["job_id"])["status"] == "completed"
    assert factory.detectors[0].calls == N_FRAMES  # default frame_step 1 (ADR-0009)


# ----------------------------------------------------------------------- 400


def test_infinite_max_seconds_is_400(client: TestClient, video_bytes: bytes) -> None:
    """Python's json (and so FastAPI) accepts the non-standard `Infinity`.
    Sent as raw text: a JSON encoder would refuse to write it."""
    video_id = upload(client, video_bytes)["video_id"]
    raw = '{"line": {"a": {"x": 0, "y": 60}, "b": {"x": 160, "y": 60}}, "max_seconds": Infinity}'
    response = client.post(
        f"/videos/{video_id}/jobs",
        content=raw,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 400
    assert "max_seconds must be >= 0" in response.json()["detail"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"line": {"a": {"x": 10, "y": 60}, "b": {"x": 10, "y": 60}}}, "zero length"),
        (
            {"line": {"a": {"x": 0, "y": 60}, "b": {"x": 161, "y": 60}}},
            "outside the frame",
        ),
        ({"classes": []}, "must not be empty"),
        ({"classes": [2, 0]}, "unknown class ids [0]"),
        ({"frame_step": 0}, "frame_step must be >= 1"),
        ({"max_seconds": -1}, "max_seconds must be >= 0"),
    ],
    ids=[
        "zero-length",
        "outside",
        "no-classes",
        "unknown-class",
        "step-0",
        "neg-seconds",
    ],
)
def test_invalid_job_input_is_400_and_starts_nothing(
    client: TestClient,
    factory: FakeFactory,
    video_bytes: bytes,
    change: dict,
    message: str,
) -> None:
    video_id = upload(client, video_bytes)["video_id"]
    body = {"line": LINE, "frame_step": 1, **change}
    response = client.post(f"/videos/{video_id}/jobs", json=body)
    assert response.status_code == 400
    assert message in response.json()["detail"]
    assert factory.detectors == []  # no job, no detector


@pytest.mark.parametrize(
    "body",
    [{}, {"line": {"a": {"x": 0}}}, {"line": LINE, "frame_step": "fast"}],
    ids=["no-line", "half-line", "step-not-int"],
)
def test_malformed_body_is_400_not_422(
    client: TestClient, video_bytes: bytes, body: dict
) -> None:
    video_id = upload(client, video_bytes)["video_id"]
    response = client.post(f"/videos/{video_id}/jobs", json=body)
    assert response.status_code == 400
    assert isinstance(response.json()["detail"], list)  # FastAPI's error list


# ----------------------------------------------------------------------- 409


def test_busy_and_not_completed_are_409(
    client: TestClient, factory: FakeFactory, video_bytes: bytes
) -> None:
    video_id = upload(client, video_bytes)["video_id"]
    factory.mode = "block"
    job_id = start(client, video_id)
    wait_calls(factory)

    status = client.get(f"/jobs/{job_id}").json()
    assert status["status"] == "running" and "counts" not in status
    assert 0.0 <= status["progress"] < 1.0
    # second job while one runs
    assert (
        client.post(f"/videos/{video_id}/jobs", json={"line": LINE}).status_code == 409
    )
    # results before completed
    assert client.get(f"/jobs/{job_id}/video").status_code == 409
    assert client.get(f"/jobs/{job_id}/events.csv").status_code == 409
    # order 404 -> 400 -> 409: bad input while busy is still 400
    bad = {"line": LINE, "classes": []}
    assert client.post(f"/videos/{video_id}/jobs", json=bad).status_code == 400
    assert client.post("/videos/nope/jobs", json=bad).status_code == 404

    factory.gate.set()
    assert wait_done(client, job_id)["status"] == "completed"
    factory.mode = "ok"
    assert (
        client.post(f"/videos/{video_id}/jobs", json={"line": LINE}).status_code == 201
    )


# -------------------------------------------------------------------- failed


def test_error_inside_the_run_is_a_failed_job_with_error(
    client: TestClient, factory: FakeFactory, video_bytes: bytes
) -> None:
    video_id = upload(client, video_bytes)["video_id"]
    factory.mode = "fail"
    job_id = start(client, video_id)

    body = wait_done(client, job_id)
    assert body["status"] == "failed"
    assert body["error"] == "RuntimeError: boom from the fake detector"
    assert "counts" not in body
    assert client.get(f"/jobs/{job_id}/video").status_code == 409
    assert client.get(f"/jobs/{job_id}/events.csv").status_code == 409

    factory.mode = "ok"  # a failed job does not block the next one
    assert wait_done(client, start(client, video_id))["status"] == "completed"


# ---------------------------------------------------------------------- CORS


def test_cors_allows_only_the_flutter_dev_origin(client: TestClient) -> None:
    allowed = client.get("/jobs/nope", headers={"Origin": ORIGIN})
    assert allowed.headers["access-control-allow-origin"] == ORIGIN

    other = client.get("/jobs/nope", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_cors_preflight_for_upload(client: TestClient) -> None:
    response = client.options(
        "/videos",
        headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ORIGIN


# ---------------------------------------------------------- real model (slow)


@pytest.mark.slow
@pytest.mark.skipif(
    not (SAMPLE.exists() and DEFAULT_WEIGHTS.exists()),
    reason="needs data/sample.mp4 and data/models/yolo26n.pt (not in git)",
)
def test_end_to_end_sample_matches_m5_counts(tmp_path: Path) -> None:
    """Real model through HTTP: M5 line, 30 s, step 1 -> A->B 0, B->A 25 (M5, M6)."""
    client = TestClient(create_app(tmp_path / "data"))  # no fake: real Detector
    video_id = upload(client, SAMPLE.read_bytes(), "sample.mp4")["video_id"]
    line = {"a": {"x": 200, "y": 560}, "b": {"x": 1080, "y": 560}}
    job_id = start(client, video_id, line=line, frame_step=1, max_seconds=30)

    body = wait_done(client, job_id, timeout=600)
    assert body["status"] == "completed", body
    assert body["counts"]["by_direction"] == {"A->B": 0, "B->A": 25}
    csv = client.get(f"/jobs/{job_id}/events.csv").text
    assert len(csv.splitlines()) == 1 + 25
