"""The Streamlit app driven by Streamlit's own test runner (AppTest).

AppTest runs app/streamlit_app.py in-process, without a browser: we upload
bytes, set widgets, press buttons and read what the page shows. The click
component cannot be clicked here (AppTest shows it as an unknown element);
the 4 number inputs, which hold the line Run uses, can be set.

- Fast tests: upload and line errors; no model is loaded.
- The `slow` test runs the real model on data/sample.mp4 (about 1.5 min on
  the owner's laptop). Skip it with: pytest -m "not slow".

COUNTER_DATA_DIR points the app at tmp_path, so tests never write to data/.
"""

from pathlib import Path

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

from counter.pipeline import DEFAULT_WEIGHTS
from counter.video_io import H264Writer

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app" / "streamlit_app.py")
SAMPLE = ROOT / "data" / "sample.mp4"


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.setenv("COUNTER_DATA_DIR", str(tmp_path / "data"))
    return AppTest.from_file(APP, default_timeout=30).run()


def small_video(path: Path) -> bytes:
    with H264Writer(path, fps=10.0, size=(64, 48)) as writer:
        for f in range(10):
            writer.write(np.full((48, 64, 3), 20 * f, dtype=np.uint8))
    return path.read_bytes()


def errors(at: AppTest) -> list[str]:
    return [e.value for e in at.error]


def test_start_page_asks_for_an_upload(app: AppTest) -> None:
    assert not app.exception
    assert "Upload an MP4" in app.info[0].value


def test_wrong_file_type_is_refused(app: AppTest, tmp_path: Path) -> None:
    # Streamlit itself refuses it on the server (the browser's file picker
    # already hides such files); our save_upload is a second line of defence.
    app.file_uploader[0].upload("clip.avi", b"not mp4", "video/x-msvideo").run()
    assert any("Invalid file extension" in e.value for e in app.exception)
    assert not (tmp_path / "data" / "uploads").exists()


def test_unreadable_video_shows_an_error_and_is_not_kept(
    app: AppTest, tmp_path: Path
) -> None:
    app.file_uploader[0].upload("broken.mp4", b"just some text", "video/mp4").run()
    assert any("Cannot read this video" in e for e in errors(app))
    assert list((tmp_path / "data" / "uploads").glob("*.mp4")) == []


def test_valid_video_gets_a_default_line_and_run_is_enabled(
    app: AppTest, tmp_path: Path
) -> None:
    app.file_uploader[0].upload(
        "small.mp4", small_video(tmp_path / "s.mp4"), "video/mp4"
    ).run()
    assert not app.exception and not errors(app)
    coords = [app.number_input(key=k).value for k in ("ax", "ay", "bx", "by")]
    assert coords == [10, 40, 54, 40]  # default_line(64, 48): lower third
    assert not app.button[0].disabled  # the form's Run button


def test_zero_length_line_shows_an_error_and_disables_run(
    app: AppTest, tmp_path: Path
) -> None:
    app.file_uploader[0].upload(
        "small.mp4", small_video(tmp_path / "s.mp4"), "video/mp4"
    ).run()
    app.number_input(key="bx").set_value(10)
    app.number_input(key="by").set_value(40).run()  # B == A
    assert any("zero length" in e for e in errors(app))
    assert app.button[0].disabled


@pytest.mark.slow
@pytest.mark.skipif(
    not (SAMPLE.exists() and DEFAULT_WEIGHTS.exists()),
    reason="needs data/sample.mp4 and data/models/yolo26n.pt (not in git)",
)
def test_end_to_end_sample_matches_m5_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Upload -> M5 line -> 30 s, step 1 -> Run: M5 found A->B 0, B->A 25."""
    monkeypatch.setenv("COUNTER_DATA_DIR", str(tmp_path / "data"))
    at = AppTest.from_file(APP, default_timeout=600).run()
    at.file_uploader[0].upload("sample.mp4", SAMPLE.read_bytes(), "video/mp4").run()
    for key, value in {"ax": 200, "ay": 560, "bx": 1080, "by": 560}.items():
        at.number_input(key=key).set_value(value)
    at.selectbox[0].set_value(1)  # frame step
    at.number_input[4].set_value(30.0)  # first 30 s (the 5th number input)
    at.button[0].click().run()  # Run

    assert not at.exception and not errors(at)
    metrics = {m.label: m.value for m in at.metric}
    assert metrics == {"A->B": "0", "B->A": "25", "Total": "25"}
    outputs = tmp_path / "data" / "outputs" / "ui"
    assert len(list(outputs.glob("*.mp4"))) == 1
    csv_files = list(outputs.glob("*.csv"))
    assert len(csv_files) == 1
    assert len(csv_files[0].read_text().splitlines()) == 1 + 25  # header + events

    # Requirement 5: a later rerun (any widget, the download) shows the same
    # results and does NOT run the model again (that would add a 2nd video).
    at.run()
    assert {m.label: m.value for m in at.metric} == metrics
    assert len(list(outputs.glob("*.mp4"))) == 1
