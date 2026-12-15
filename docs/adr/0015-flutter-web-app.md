# ADR-0015: Flutter Web app: SDK pin, packages, structure, testing

- Status: accepted. The open points of the spikes below (file dialog + `readAsBytes()`, CSV on a real click) passed in the owner's manual browser test on 2026-12-15 (docs/03, M9).
- Date: 2026-12-15

## Context
M9 builds the Flutter Web front end of ADR-0011. It talks only to the M8 HTTP API (docs/02, ADR-0014). The owner is new to Flutter and Dart and must be able to explain every file. So the app must stay small: `setState` only, few packages, one job per file. Open points before coding:
1. Which Flutter SDK, and how is it pinned?
2. Which packages: upload from the browser, video playback with seeking, CSV download?
3. How is the page tested without a browser, a server or a file dialog?
4. What do we do where the API gives less than the Streamlit app shows?

## Decision
- **SDK: Flutter 3.50.1 (stable), Dart 3.14.0.** It was already installed outside the repo, in `~/devolpment/flutter`, like the venv rule. `flutter doctor` sees Chrome 158. No `flutter upgrade` during v2. `pubspec.yaml` can only set a minimum (`sdk: ^3.14.0`, `flutter: ">=3.50.1"`), so the exact version is recorded here and in the README.
- **Packages: exact pins in `pubspec.yaml` + the committed `pubspec.lock`** (the repo's "pinned" rule, NFR-5). All of them support Web, and all licenses are compatible with AGPL-3.0 (ADR-0006). Checked on pub.dev on 2026-12-15:

| Package | Version | License, publisher | Why | Without it |
|---|---|---|---|---|
| `material_ui` | 1.14.0 | BSD-3, flutter.dev | Material widgets. Flutter 3.47+ deprecates `package:flutter/material.dart`, and the 3.50 template imports this package instead (found in the spike). | the deprecated import |
| `http` | 1.7.0 | BSD-3, dart.dev | GET/POST, multipart upload; `MockClient` for tests is included | browser `fetch` through JS interop: web-only, not testable on the Dart VM |
| `file_picker` | 13.6.3 | MIT, victorcarreras.dev | browser file dialog: `FilePicker.pickFile(...)`, then `readAsBytes()` (on Web there is no path) | `<input type=file>` through JS interop |
| `video_player` | 2.14.1 | BSD-3, flutter.dev | `networkUrl` playback, `VideoProgressIndicator(allowScrubbing: true)` = seek bar (Web through `video_player_web` 2.4.0) | `HtmlElementView` + raw `<video>` |
| `url_launcher` | 6.3.3 | BSD-3, flutter.dev | CSV download: opens `/jobs/{id}/events.csv` in a new tab; the API's `Content-Disposition: attachment` makes Chrome save it | Blob + `<a download>` through JS interop |

  Dev only: `flutter_lints` 6.0.0 (template). Not used: Provider/Riverpod/Bloc (ADR-0011), `dio`, `mockito`, `package:web`.
- **Flat `lib/`, one job per file:**
  - `config.dart`: the base URL, the only place, overridable with `--dart-define=API_BASE_URL`;
  - `models.dart`: JSON -> Dart and the error `detail` parser;
  - `api_client.dart`: the only HTTP code;
  - `line_geometry.dart`: pure mapping helpers;
  - `line_painter.dart`;
  - `counter_screen.dart`: the page;
  - `video_view.dart`;
  - `counts_table.dart`;
  - `main.dart`.
- **Mapping:** `BoxFit.contain` in a fixed 450 px high box as wide as the page. A tap is mapped with the scale AND the letterbox offset. The `GestureDetector` covers the whole box, bars included, and taps on the bars are ignored. The video size comes from `POST /videos`. The 4 number fields are the source of truth, as in Streamlit.
- **Direction arrow:** `directionArrow` uses the same rule as the core's `annotate.direction_arrow`. Its tests use values computed with the Python function. This is drawing, not counting: the API still decides every crossing.
- **Light line check in the client** (owner decision): whole numbers, inside the frame, A != B. It disables Start with a reason. The API's 400 stays the final word.
- **Polling:** an `await` loop (no `Timer.periodic`), 1 s apart, so requests never overlap. It stops on `completed`, on `failed`, on any error (404 = API restarted), when the widget is disposed (`mounted`), or when a new upload or job replaces the current one.
- **Errors:**
  - both POSTs must answer 201, the GETs 200;
  - `{"detail": ...}` is read in both shapes: a string from `HTTPException`, or a list from the 422 -> 400 handler;
  - a network error and a CORS block look the same in a browser, so the message names both.
- **Testability by injection:** `CounterScreen` gets the `ApiClient` (with an injectable `http.Client`), the file picker, "open a URL", the video widget builder and the poll interval through its constructor. Tests pass fakes, so they run on the Dart VM. No file a test touches imports `package:web` or `dart:js_interop`.
- **Spikes first (2026-12-15, real Chrome 158 headless, page served from `http://localhost:8080`, API on 8000):**
  - upload: 22 MB `sample.mp4` sent as multipart bytes -> 201. The spike fetched the bytes over HTTP, because a headless browser has no file dialog. The dialog + `readAsBytes()` path is read from file_picker's source only, and is part of the manual check;
  - first frame: 200 `image/jpeg`;
  - JSON POST: preflight OPTIONS 200, POST 201;
  - polling: reached `completed`;
  - video: loaded, and seeking to 2.5 s -> 0.8 s -> 2.0 s landed exactly, with 206 answers;
  - CSV: NOT fully proven. The spike called `launchUrl` without a click, and Chrome blocked the tab (no request reached the API, yet `launchUrl` returned `true`: on Web it always does). With the popup blocker turned off, Chrome requested `events.csv` (200) and saved it. A real click should be allowed, because `url_launcher_web` calls `window.open` at once inside the click, but this was only read in the source, not observed: it is part of the manual check. Fallback if it fails: fetch the CSV text with `ApiClient` and show it in a dialog (or a Blob download in a web-only file).

## Alternatives considered
- **Caret version ranges (`^1.7.0`) with only the lock file pinning:** this is the Dart habit. Exact pins match the rest of the repo and make upgrades a visible decision.
- **`Image.network` for the first frame:** the API client gives one place for errors (404 etc.), and `MockClient` tests it.
- **`Timer.periodic` polling:** a slow answer would let requests pile up.
- **Flutter Linux desktop:** `video_player` has no Linux support (ADR-0011).
- **file_picker's `saveFile` for the CSV:** the download would then depend on a third-party package; the URL + `Content-Disposition` path needs no bytes in Dart.

## Trade-offs and consequences
- **API gaps, accepted for M9 (owner decision, a later "API v2.1" step):**
  - no duration or frame count from `POST /videos`, so "first N seconds" is not capped like in Streamlit;
  - no FPS or frames processed in `GET /jobs/{id}` (FR-11: the app shows only the elapsed time it measures itself);
  - no possible-duplicate warning;
  - no class list endpoint (the 4 names are hard-coded in `models.dart`, same table as the Streamlit `CLASS_NAMES`);
  - `display_conf` not exposed (docs/02).
- The whole video is read into browser memory before upload (fine for short demo clips; `readAsByteStream` + a streamed request would be the fix for big files).
- The page must be opened at `http://localhost:8080`: `127.0.0.1` is another origin, and CORS blocks it.
- `VideoView` and the CSV tab are only tested in the browser (manual checklist in the README): they need a real `<video>` element and a real tab.
- `defaultLine` rounds .5 up, Python rounds to even. A few odd video sizes can start 1 px apart from Streamlit; it is only a starting suggestion.
