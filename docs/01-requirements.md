# Smart Object Counter: Requirements (v1.0, final)

Status: agreed for the MVP on 2026-12-13. **Final state after M7 (2026-12-15):** the MVP (Streamlit, v1) and the optional v2 (FastAPI + Flutter Web) are built. Section 9 says, for each requirement, which code and which test cover it, and whether it is done.

## 0. Decisions taken in discovery

- Use case for MVP: **vehicle counting** (car, truck, bus, motorcycle) from a fixed camera.
- Test videos: public traffic videos from the internet (license-checked, short clips; docs/samples.md).
- Hardware: team laptops have weak/old GPUs -> **MVP must run on CPU**; Colab/Kaggle only for experiments, not for the app.
- Time budget: first demo in ~4-5 focused hours; team extends it within a day.
- Processing mode: **offline** (process the uploaded file, then show results), not real-time.

## 1. Problem statement

Counting how many vehicles pass a point on a road is usually done by hand or with dedicated hardware (induction loops, IR beam counters). Manual counting is slow and error-prone; hardware is expensive and fixed to one spot. A camera plus a pretrained detector can do the same from ordinary video, if it can (a) find the objects, (b) know that the object in frame 120 is the same one as in frame 119, and (c) decide exactly once when it crossed a line.

## 2. Users and use cases

| Actor | Goal |
|---|---|
| Analyst (main user) | Upload a recorded video, mark a counting line, get counts per class and direction and a CSV. |
| Evaluator (team member, instructor) | Check the counts against a hand count; inspect how the counting decision is made. |
| Developer | Run the pipeline from the command line, without a UI. |

### UC-1: Count vehicles in an uploaded video (Streamlit, v1)
- **Actor:** analyst. **Goal:** counts per direction and class for one line.
- **Preconditions:** venv installed (README); weights in `data/models/yolo26n.pt` or internet for the first run; `streamlit run app/streamlit_app.py` is running; an MP4 file.
- **Main flow:**
  1. The user uploads an MP4 (max 200 MB). The app saves it in `data/uploads/` and shows the first frame with a default line.
  2. The user clicks two points (A, then B) on the frame, or types the 4 numbers. The preview shows the line, A, B and the A->B arrow.
  3. The user picks classes (car, motorcycle, bus, truck), display confidence, frame step (1-3) and "first N seconds".
  4. The user presses Run. A progress bar shows percent, frames and FPS.
  5. The app shows the annotated video, A->B / B->A / total, a per-class table and a "Download events CSV" button.
- **Alternative / error flows:**
  - 1a. Not an MP4, an empty or unreadable file: an error message; the file is not kept.
  - 2a. A == B, or a point outside the frame: "Line not usable: ..." and Run is disabled.
  - 3a. No class chosen: "Choose at least one class." No run.
  - 4a. The run fails (e.g. ffmpeg error): "The run failed: ..."; earlier results stay.
  - 4b. Weights missing and no internet: the first run fails with a download error (docs/09).
- **Postconditions:** video and CSV in `data/outputs/ui/counted_<video>_<timestamp>.mp4|.csv`; results stay on the page until a new video is uploaded.

### UC-2: Count vehicles through Flutter Web + the API (v2)
- **Actor:** analyst. **Goal:** same as UC-1, in the Flutter app.
- **Preconditions:** API running on `http://localhost:8000` (`uvicorn api.main:app --port 8000`, from the repo root); Flutter app served on `http://localhost:8080` and opened at that exact address (CORS).
- **Main flow:**
  1. The user picks a file. The app sends `POST /videos` (201) and loads `GET /videos/{id}/first-frame`.
  2. The user taps A and B (the app maps taps to video pixels, letterbox included) or types the 4 numbers.
  3. The user picks classes, frame step and "first N seconds", then presses Start: `POST /videos/{id}/jobs` (201).
  4. The app polls `GET /jobs/{id}` every second and shows progress and elapsed time.
  5. On `completed`: counts table, the video from `GET /jobs/{id}/video` (play + seek, HTTP 206), and "Download events CSV".
- **Alternative / error flows:**
  - 1a. Bad file: 400 with a message.
  - 2a. Bad line: Start is disabled with a reason (client check); the API's 400 is the final word.
  - 3a. Another job is running: 409, "a job is already running".
  - 4a. The run fails: status `failed` with `error`, shown to the user.
  - 4b. The API is down or CORS blocks the page (e.g. opened at `127.0.0.1`): "Cannot reach the API" (both cases look the same in a browser).
  - 4c. The API was restarted: 404 for old ids; the user uploads again.
- **Postconditions:** files in `data/jobs/uploads/<video_id>.mp4` and `data/jobs/<job_id>/output.mp4|events.csv`; job records only in the API's memory.

### UC-3: Export the crossing events as CSV
- **Actor:** analyst. **Goal:** a file with one row per crossing, for Excel or pandas.
- **Preconditions:** a finished run (UC-1, UC-2 or UC-5 with `--csv`).
- **Main flow:** Streamlit: "Download events CSV". Flutter: "Download events CSV" opens `/jobs/{id}/events.csv` and the browser saves `events.csv`. CLI: `--csv PATH`.
- **Alternative flows:** API job not `completed` -> 409. Flutter: Chrome's popup blocker can stop the new tab; a real click was allowed in the owner's test (ADR-0015).
- **Postconditions:** CSV with header `frame_index,time_s,track_id,class_name,direction`, `time_s` with 3 decimals, `class_name` = the track's majority class (ADR-0010).

### UC-4: Evaluate the counter against a hand count
- **Actor:** evaluator. **Goal:** the count error per direction (and per 10 s window), and the NFR-1 verdict.
- **Preconditions:** the clip in `data/` (docs/samples.md); a ground-truth JSON in `eval/ground_truth/` with the line and the seconds.
- **Main flow:**
  1. `scripts/render_line_only.py <json>` writes a video with only the line, the arrow and a timestamp.
  2. The person counts blind (guide in `eval/README.md`) and fills in the JSON.
  3. `scripts/evaluate.py <json> [--step N]` runs the counter on the same line and prints system vs truth, error, % and NFR-1.
- **Alternative flows:** counts still `null` -> only the system side is printed. Invalid JSON -> a clear `ValueError` with the field name.
- **Postconditions:** numbers recorded by hand in docs/06; video and CSV in `data/outputs/eval_<clip>_step<N>.*`.

### UC-5: Run the counter from the command line
- **Actor:** developer. **Goal:** counts and an annotated video without a UI.
- **Preconditions:** venv, a video, a line in video pixels.
- **Main flow:** `python scripts/run_pipeline.py data/sample.mp4 --line 200,560,1080,560 --seconds 20 [--step N] [--classes car,truck] [--csv PATH]`. The script prints counts per direction and class, the events, track stats and possible duplicates.
- **Alternative flows:** a bad `--line` or unknown class -> argparse error; a line outside the frame -> `point B=(...) is outside the frame` before the model loads.
- **Postconditions:** H.264 video in `data/outputs/`, optional CSV.

## 3. Functional requirements (MVP)

| ID | Requirement | Priority |
|---|---|---|
| FR-1 | Accept an uploaded video (MP4; others later). | Must |
| FR-2 | Let the user define one counting line on a frame of the video. | Must |
| FR-3 | Let the user select which classes to count from a fixed list (COCO subset). | Must |
| FR-4 | Detect objects of the selected classes in every processed frame using a pretrained model. | Must |
| FR-5 | Assign a persistent ID to each object across frames (tracking). | Must |
| FR-6 | Record every genuine crossing as an event with direction (A->B or B->A); jitter near the line must not create events (ADR-0003). Report counts per direction and total. | Must |
| FR-7 | Produce an annotated output video viewable in the browser. | Must |
| FR-8 | Show total counts per class and direction. | Must |
| FR-9 | Export a CSV of crossing events (timestamp, frame, track_id, class, direction). | Must |
| FR-10 | Let the user adjust a display confidence threshold. In the MVP it hides low-confidence boxes in the annotated video only; it never changes tracking or counting. | Should |
| FR-11 | Show processing progress and FPS. | Should |

## 4. Non-functional requirements

| ID | Requirement | Target |
|---|---|---|
| NFR-1 Correctness | Counts on a hand-counted test clip close to ground truth. | error <= 10% on an easy clip (clear view, light traffic); harder clips measured and documented, not required to pass |
| NFR-2 Performance | Process a short clip on a CPU-only laptop in acceptable time. | 30 s of 720p video in <= 3 min (i.e. >= ~5 FPS processed) |
| NFR-3 Portability | Runs on Ubuntu and Windows, no GPU required. | |
| NFR-4 Understandability | CV core usable without the UI; every module documented (purpose, I/O, tests). | |
| NFR-5 Reproducibility | One-command setup; pinned dependency versions. | |
| NFR-6 Offline | Works without internet once model weights are downloaded (for the demo). | |

## 5. Out of scope for MVP

Live camera, multiple lines or polygon zones, segmentation, speed estimation, custom-trained models, user accounts, databases, cloud deployment. Ranked future work: docs/07.

## 5a. v2 (optional): Flutter Web front end

Optional portfolio extension (ADR-0011, milestones M8-M9). **Not required for the university submission.** Streamlit (M6) stays the MVP and the primary demo, and the Streamlit path must keep working unchanged.

| ID | Requirement | Priority |
|---|---|---|
| V2-1 | A Flutter Web app offers the Streamlit features through the HTTP API (docs/02): upload a video, show the first frame, draw the line, pick classes, set `frame_step`, start, show progress, play the annotated video, show counts, download the CSV. | Could |
| V2-2 | Flutter talks to Python only through the API. No CV or counting logic in Flutter or in the API. | Must (if v2 is built) |
| V2-3 | Runs locally: Flutter Web in Chrome on Ubuntu, API on the same laptop. No hosting. | Must (if v2 is built) |

## 6. Constraints

- Team of ~5 students with other commitments; every member must be able to explain the system (docs/04 module guide, docs/08 study guide).
- Pretrained models only.
- Licensing of third-party code and weights decided before integration: ADR-0006 (the repo is AGPL-3.0-only because of Ultralytics). Any deployment must be reviewed again.

## 7. Key risks and what happened

| Risk | Mitigation planned | Outcome |
|---|---|---|
| CPU-only laptops are slow | Offline processing, nano model, frame skipping | NFR-2 met on 2026-12-15 at step 1 (77 s for 30 s in M5, power state not recorded; ~80 s in M7 on AC). Under the M2-M4 conditions (~5 FPS, cause unknown) only steps 2-3 would pass (docs/06). |
| ID switches and occlusion | Count on track history, test on real clips | Seen only in the far, dense top region (M3); the line goes in the lower third. Duplicate boxes on one vehicle remain a known issue (docs/07). |
| Drawing a line in Streamlit | Click component, number inputs as fallback | Clicks + always-visible number inputs (ADR-0013). |
| Browser video playback | H.264 via ffmpeg | imageio-ffmpeg's ffmpeg, checked in Chrome and Firefox (ADR-0008). |
| License (Ultralytics = AGPL-3.0) | Decide before M2 | AGPL-3.0-only (ADR-0006). |
| Hidden logic in libraries | Write the counting ourselves | `counting.py`, pure Python, 35 test functions (49 cases with parameters). |
| Scope creep | Strict MVP list | v2 was added as optional; M6.5 was cancelled to finish on time. |

## 8. Acceptance test

Given a ~30 s traffic video with a hand-counted ground truth, when the user draws a line across the lanes, the app outputs counts within NFR-1 tolerance, the annotated video plays in the browser, and the CSV has one row per counted crossing.

**Result (2026-12-15):** `sample`, first 30 s, line (200, 560) -> (1080, 560), step 1: A->B 0, B->A 25 vs hand count 0 / 25 (0 % total error). Same numbers through Streamlit (owner browser test, AppTest), the API (slow test) and Flutter (owner manual test). The CSV had 25 rows. Caveat: per 10 s window the errors are -2 / -1 / +3, so the 0 % total hides errors that cancel out (docs/06, M5).

## 9. Requirements traceability matrix

Status: **done** = built and tested; **partial** = built with a gap that is named; **not verified** = no evidence either way. Test names are pytest functions (`tests/`) or Dart test files (`flutter_app/test/`).

| Req | Module(s) | Test(s) | Status | Evidence |
|---|---|---|---|---|
| FR-1 Upload MP4 | `constants.check_video_name`, `app/ui_helpers.save_upload`, `api/jobs.JobManager.add_video` | `test_check_video_name_*`, `test_save_upload_*`, `test_upload_*`, `test_bad_upload_is_400_and_not_kept`, `test_wrong_file_type_is_refused` | done | MP4/.mpeg4 only, by design |
| FR-2 Counting line | `pipeline.check_line`, `ui_helpers.display_to_video` / `add_click`, `flutter_app/lib/line_geometry.dart` | `test_check_line_*`, `test_display_to_video_*`, `test_two_clicks_make_a_line_and_a_third_starts_over`, `line_geometry_test.dart` | done | Owner browser tests M6, M9 (several window sizes) |
| FR-3 Class choice | `constants.VEHICLE_CLASS_NAMES`, `api/jobs.check_job_input` | `test_vehicle_classes_are_the_ids_of_the_name_table`, `test_invalid_job_input_is_400_and_starts_nothing` | done | 4 COCO classes, ADR-0016 |
| FR-4 Detection | `detector.Detector`, `results_to_tracked_objects` | `test_converts_each_box_to_tracked_object`, `test_no_ids_returns_empty_list`, slow end-to-end tests | done | docs/06 M2 |
| FR-5 Tracking | `detector.Detector.track` (ByteTrack, `persist=True`) | `test_new_detector_per_run`, `test_two_jobs_build_two_detectors`, `test_track_stats_use_processed_frames` | done | docs/06 M3 (2 ID switches seen, far region) |
| FR-6 Crossing events | `counting.LineCounter` | `test_counting.py`: 35 test functions, 49 cases (covers the docs/05 §6 list) | done | docs/05 §5a worked example |
| FR-7 Browser video | `video_io.H264Writer` | `test_writes_browser_compatible_h264`, `test_faststart_puts_index_before_data`, `test_video_supports_range_requests_for_seeking` | done | ADR-0008 browser check; owner tests M6, M9 (play + seek) |
| FR-8 Counts per class + direction | `events.count_events`, `apply_majority_class` | `test_counts_per_direction_class_and_total`, `test_apply_majority_fixes_flicker_at_crossing_frame` | done | ADR-0010 |
| FR-9 CSV export | `export.events_to_csv` / `write_csv` | `test_header_is_exact`, `test_time_always_has_three_decimals`, `test_csv_of_a_run_has_the_majority_class`, `test_job_runs_to_completed_with_counts_video_and_csv` | done | Owner test M9: CSV on a real click |
| FR-10 Display confidence | `annotate.visible_objects` | `test_object_below_display_conf_is_not_drawn`, `test_visible_objects_*` | partial | Streamlit only; not exposed in the API/Flutter (ADR-0015 gap) |
| FR-11 Progress + FPS | `pipeline.run(progress=...)`, `ui_helpers.ProgressMeter`, Flutter polling | `test_progress_is_increasing_and_ends_at_one`, `test_progress_meter_updates_once_per_percent_and_at_the_end`, `counter_screen_test.dart` | partial | Streamlit shows FPS; Flutter shows progress + elapsed time only (no FPS in the API) |
| NFR-1 Correctness | `evaluation.py`, `scripts/evaluate.py` | `test_nfr1_*`, `test_windows_show_errors_that_cancel_in_the_total`; slow `test_end_to_end_sample_matches_m5_counts` (app + API) | done | docs/06 M5: 0 % total on `sample`; window errors -2/-1/+3; **no held-out test clip** |
| NFR-2 Performance | `pipeline.run(frame_step=...)` | (measurement, not a unit test) | done, with a caveat | docs/06: 77 s for 30 s at step 1 (2026-12-15). M2-M4 were ~4.5x slower, cause unknown |
| NFR-3 Ubuntu + Windows | whole repo | - | partial / **Windows not verified** | Only run on Ubuntu (this laptop) |
| NFR-4 Understandability | core in `src/counter/`, docs/04 | `test_core_never_imports_ui_or_web_code`, `test_app_never_imports_cv_libraries`, `test_api_imports_only_stdlib_fastapi_and_the_core` | done | docs/04 module guide |
| NFR-5 Reproducibility | `requirements.txt`, `pubspec.yaml` + `pubspec.lock` | `test_counter_package_is_imported_from_src` | partial | All direct deps pinned. **A fresh install was not tested in M7** (existing venv used) |
| NFR-6 Offline | `pipeline.DEFAULT_WEIGHTS` (local file) | - | done (direct call) | PR #11: `run_counting` with HTTP(S) blocked by a dead proxy worked, `data/models/` unchanged. A direct call, not through the UI |
| V2-1 Flutter features | `flutter_app/lib/*`, `api/main.py` | `counter_screen_test.dart`, `api_client_test.dart`, `test_api.py` | done, with gaps | Owner manual test M9; gaps: no duration cap, no FPS, no duplicate warning, no class list (docs/07) |
| V2-2 Flutter only via API, no CV in api/ | `api/`, `flutter_app/lib/api_client.dart` | `test_api_imports_only_stdlib_fastapi_and_the_core` | done | Flutter has no counting code (review; `directionArrow` is drawing only) |
| V2-3 Local only | `api/main.py` CORS, `config.dart` | `test_cors_allows_only_the_flutter_dev_origin` | done | No hosting |
