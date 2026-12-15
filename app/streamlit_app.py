"""Smart Object Counter: Streamlit UI (M6).

Run:  /home/amor/venvs/smart-counter/bin/streamlit run app/streamlit_app.py

UI only (CLAUDE.md rule 5, ADR-0011): every decision about frames, tracking
and counting is in the core (counter.*); testable helpers are in ui_helpers.py.

How Streamlit runs this file: top to bottom, again after EVERY user action
(a "rerun"). So anything that must survive a rerun (the video, the clicked
points, the results of a run) lives in st.session_state, and the slow work
(the model) runs only inside the "Run" branch, never on a plain rerun.
The model is NOT cached with st.cache_resource: each run needs a new
Detector (tracker state, docs/02), and loading it from disk takes ~1 s (ADR-0013).
"""

import os
from pathlib import Path

import numpy as np
import streamlit as st
from streamlit_image_coordinates import streamlit_image_coordinates
from ui_helpers import (
    ProgressMeter,
    add_click,
    class_rows,
    default_line,
    display_to_video,
    is_new_click,
    run_counting,
    save_upload,
)

from counter.annotate import draw
from counter.constants import VEHICLE_CLASS_NAMES as CLASS_NAMES
from counter.pipeline import DEFAULT_FRAME_STEP, DEFAULT_WEIGHTS, check_line
from counter.types import Line, Point
from counter.video_io import read_first_frame, read_info

REPO = Path(__file__).resolve().parents[1]
# data/ is gitignored. COUNTER_DATA_DIR lets tests use a temp folder instead.
DATA_DIR = Path(os.environ.get("COUNTER_DATA_DIR", REPO / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
OUTPUT_DIR = DATA_DIR / "outputs" / "ui"
PREVIEW_WIDTH = 700  # px the first frame is shown at (fits Streamlit's main column)
COORD_KEYS = ("ax", "ay", "bx", "by")  # session_state keys of the 4 number inputs

st.set_page_config(page_title="Smart Object Counter", layout="centered")
st.title("Smart Object Counter")
st.caption("Upload a traffic video, draw a line, count the vehicles that cross it.")
state = st.session_state

# ---------------------------------------------------------------- 1. Upload
uploaded = st.file_uploader("1. Upload a video (MP4)", type=["mp4"])
if uploaded is None:
    st.info("Upload an MP4 file to start (max 200 MB, Streamlit's default limit).")
    st.stop()

try:
    video_path = save_upload(uploaded.name, uploaded.getvalue(), UPLOAD_DIR)
except ValueError as exc:  # wrong type (the uploader filters too) or empty file
    st.error(f"Cannot use this file: {exc}")
    st.stop()

if state.get("video_path") != video_path:  # a new video: read it, reset the rest
    try:
        info = read_info(video_path)
        frame = read_first_frame(video_path)
    except ValueError as exc:
        video_path.unlink(missing_ok=True)  # our own copy; not a usable video
        st.error(f"Cannot read this video: {exc}")
        st.stop()
    state.video_path, state.info, state.frame = video_path, info, frame
    line0 = default_line(info.width, info.height)
    state.ax, state.ay, state.bx, state.by = (
        int(line0.a.x), int(line0.a.y), int(line0.b.x), int(line0.b.y)
    )  # fmt: skip
    state.click_points, state.last_click_time = (), None
    state.pop("results", None)  # results belong to the previous video

info, frame = state.info, state.frame
st.caption(
    f"{info.width} x {info.height} px, {info.fps:.2f} fps, "
    f"{info.frame_count} frames ({info.frame_count / info.fps:.1f} s)"
)

# ---------------------------------------------------------------- 2. Line
st.subheader("2. Counting line")
st.markdown(
    "Click **two points** on the frame: the 1st click is **A**, the 2nd is **B** "
    "(a 3rd click starts again at A). Or type the numbers below, in pixels of "
    "the original video. The arrow shows the **A->B** direction: a vehicle "
    "crossing the line in the arrow's direction counts as A->B, the other way as B->A."
)

line = Line(Point(state.ax, state.ay), Point(state.bx, state.by))
try:
    check_line(line, info.width, info.height)
    line_error = None
    preview = draw(frame, [], 0.0, line)  # core draws line, A, B and the arrow
except ValueError as exc:
    line_error = str(exc)
    preview = frame

click = streamlit_image_coordinates(
    np.ascontiguousarray(preview[:, :, ::-1]),  # BGR (OpenCV) -> RGB (browser)
    width=min(PREVIEW_WIDTH, info.width),
    # One key per video: a new video gets a fresh component, so the last
    # click on the PREVIOUS video can never come back and move A.
    key=f"line_click_{state.video_path.stem}",
    image_format="JPEG",
    jpeg_quality=85,
    cursor="crosshair",
)
if is_new_click(click, state.last_click_time):
    state.last_click_time = click["unix_time"]
    point = display_to_video(
        click["x"],
        click["y"],
        (click["width"], click["height"]),
        (info.width, info.height),
    )
    state.click_points = add_click(state.click_points, point)
    # Clicks only fill the number inputs; the inputs are the line Run uses.
    # (Allowed here: the inputs are created further down in this run.)
    keys = ("ax", "ay") if len(state.click_points) == 1 else ("bx", "by")
    state[keys[0]], state[keys[1]] = int(point.x), int(point.y)
    st.rerun()  # redraw the preview with the new point

next_point = "B" if len(state.click_points) == 1 else "A"
st.caption(f"Next click sets point **{next_point}**.")

cols = st.columns(4)
for col, key, label, limit in zip(
    cols, COORD_KEYS, ("A x", "A y", "B x", "B y"),
    (info.width, info.height, info.width, info.height),
):  # fmt: skip
    col.number_input(label, min_value=0, max_value=limit, step=1, key=key)
if line_error:
    st.error(f"Line not usable: {line_error}")

# ---------------------------------------------------------------- 3. Settings + Run
st.subheader("3. Settings")
duration = info.frame_count / info.fps
# A form: changing a setting does not rerun the script (and cannot stop a run).
with st.form("settings"):
    class_ids = st.multiselect(
        "Classes to count",
        options=list(CLASS_NAMES),
        default=list(CLASS_NAMES),
        format_func=CLASS_NAMES.get,
    )
    display_conf = st.slider(
        "Display confidence",
        0.0, 1.0, 0.0, 0.05,
        help="Only hides low-confidence boxes in the output video (FR-10). "
        "Tracking and counting always use every tracked object.",
    )  # fmt: skip
    frame_step = st.selectbox(
        "Frame step (process every Nth frame)",
        options=[1, 2, 3],
        index=[1, 2, 3].index(DEFAULT_FRAME_STEP),
        help="1 = every frame (default, ADR-0009). 2-3 is faster but can miss "
        "fast vehicles (step 3 missed one on a 30 fps highway clip in M5).",
    )
    max_seconds = st.number_input(
        "Process only the first N seconds (0 = whole video)",
        min_value=0.0, max_value=float(round(duration, 1)), value=0.0, step=1.0,
    )  # fmt: skip
    run_clicked = st.form_submit_button(
        "Run", type="primary", disabled=line_error is not None
    )

if not DEFAULT_WEIGHTS.exists():
    st.info(
        f"Model weights not found at {DEFAULT_WEIGHTS.relative_to(REPO)}: the first "
        "run downloads them (internet needed once, then it works offline)."
    )

if run_clicked:
    if not class_ids:
        st.error("Choose at least one class.")
    else:
        bar = st.progress(0.0, text="Loading the model...")
        status = st.empty()

        def on_update(fraction: float, frames: int, elapsed: float) -> None:
            fps = frames / elapsed if elapsed > 0 else 0.0
            bar.progress(fraction, text=f"Processing... {fraction:.0%}")
            status.caption(f"{frames} frames, {fps:.1f} FPS, {elapsed:.0f} s")

        params = {
            "line": line,
            "classes": [CLASS_NAMES[c] for c in class_ids],
            "frame_step": frame_step,
            "display_conf": display_conf,
            "max_seconds": max_seconds,
        }
        try:
            output = run_counting(
                state.video_path, line, class_ids, frame_step, display_conf,
                max_seconds, OUTPUT_DIR, progress=ProgressMeter(on_update),
            )  # fmt: skip
        except (ValueError, RuntimeError, OSError) as exc:
            bar.empty()
            st.error(f"The run failed: {exc}")
        else:
            bar.empty()
            status.empty()
            # Saved in session_state: download, widget changes etc. rerun the
            # script, but the results stay and the model is not run again.
            state.results = {"output": output, "params": params}

# ---------------------------------------------------------------- 4. Results
results = state.get("results")
if results is not None:
    output, params = results["output"], results["params"]
    result, stats = output.result, output.result.stats
    st.subheader("4. Results")
    p_line = params["line"]
    st.caption(
        f"Run with: line A=({p_line.a.x:g}, {p_line.a.y:g}) -> B=({p_line.b.x:g}, "
        f"{p_line.b.y:g}), classes {', '.join(params['classes'])}, "
        f"frame step {params['frame_step']}, display confidence "
        f"{params['display_conf']:.2f}, "
        + (
            f"first {params['max_seconds']:g} s"
            if params["max_seconds"] > 0
            else "whole video"
        )
    )

    st.video(str(result.output_video))

    c1, c2, c3 = st.columns(3)
    c1.metric("A->B", result.counts.by_direction["A->B"])
    c2.metric("B->A", result.counts.by_direction["B->A"])
    c3.metric("Total", result.counts.total)

    rows = class_rows(result.counts.by_class)
    if rows:
        st.markdown("**Per class** (class = the track's majority class, ADR-0010)")
        st.dataframe(rows, hide_index=True)
    else:
        st.info("No vehicle crossed the line.")

    st.caption(
        f"{stats.frames_processed} frames processed in {stats.elapsed_s:.1f} s "
        f"= **{stats.processing_fps:.1f} FPS** (includes model loading and "
        f"video writing). Output video: {result.output_video}"
    )
    if stats.possible_duplicates:
        times = ", ".join(
            f"{d.first.time_s:.2f}/{d.second.time_s:.2f} s"
            for d in stats.possible_duplicates
        )
        st.warning(
            f"{len(stats.possible_duplicates)} possible double count(s) at {times}: "
            "two track IDs crossed within 0.5 s with overlapping boxes. "
            "Check these moments in the video (a clue, not a certainty)."
        )

    st.download_button(
        "Download events CSV",
        data=output.csv_text,
        file_name=f"{Path(output.csv_path).name}",
        mime="text/csv",
        on_click="ignore",  # no rerun at all; results are kept either way
    )
