# ADR-0008: Write the output video as H.264 through imageio-ffmpeg's bundled ffmpeg

- Status: accepted (M4 spike, 2026-12-15)
- Date: 2026-12-15

## Context
FR-7: the annotated video must play in a browser (the Streamlit UI in M6 shows it with a `<video>` tag). Browsers play H.264 in MP4, but only with pixel format yuv420p (not High 4:4:4). The M3 videos use OpenCV's `mp4v` (MPEG-4 Part 2), which browsers refuse. The pip build of `opencv-python` (5.1.0.95) is compiled against its own FFmpeg without libx264, so it cannot write H.264.

## Spike (2026-12-15)
Same 300 frames of `data/sample.mp4` (1280x720), each option, encoder settings `libx264 -preset veryfast -crf 23 -pix_fmt yuv420p`, `+faststart`. Checked with `ffprobe`, then in browsers with a test page whose `<video>` writes `loadeddata`/`error` into the page. Control: an M3 `mp4v` file.

| Option | Result | Encode time (300 frames) | Download / installed size | License |
|---|---|---|---|---|
| cv2 `VideoWriter` fourcc `avc1` | **fails**: `isOpened()` is False, falls back to `h264_v4l2m2m` (hardware device, not present); no file written | - | 0 (already installed) | Apache-2.0 |
| **imageio-ffmpeg 0.8.2**: our code pipes raw `bgr24` frames to its ffmpeg binary | H.264 High, yuv420p, 300 frames | 4.25 s = **14.2 ms/frame**, in a separate process | wheel 68 MB, installed 165 MB | package BSD-2-Clause; bundled ffmpeg binary built with `--enable-gpl --enable-version3 --enable-libx264` = **GPL-3.0-or-later** (`ffmpeg -L`) |
| PyAV (`av`) 19.1.0, in-process | H.264 High, yuv420p, 300 frames | 6.03 s = 20.1 ms/frame, inside our process | wheel 30 MB, installed ~107 MB | package BSD-3-Clause; bundled FFmpeg shared libs include libx264 (so the shipped build is GPL too) |

Browser check (headless Chrome `--dump-dom`, headless Firefox screenshot):

| File | Chrome | Firefox |
|---|---|---|
| imageio-ffmpeg output | `LOADED 1280x720 duration=5.00`, `play()` accepted (first frame decoded) | `LOADED 1280x720`, first frame visible |
| PyAV output | `LOADED 1280x720 duration=5.00`, `play()` accepted (first frame decoded) | not tested (same codec settings) |
| M3 `mp4v` file (negative control) | `ERROR code=4 DEMUXER_ERROR_NO_SUPPORTED_STREAMS` | `ERROR code=4 Failed to open media` |

The control fails in both browsers, so the check really separates playable from unplayable files.

Later check on the real M4 outputs (docs/06, M4): started at 10 s with `#t=10`, Chrome reports `readyState=4` and `currentTime` going from 10.00 to 11.50 after 1.5 s of `play()`. So the middle of the file decodes and plays, not only the first frame. (Headless virtual time does not move the media clock from 0, and an explicit seek did not finish headless; the `#t=` start avoids both.)

## Decision
- `video_io.H264Writer` starts `imageio_ffmpeg.get_ffmpeg_exe()` with `subprocess.Popen` and writes raw BGR frames to its stdin. Flags: `-c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p -movflags +faststart`, plus `-vf pad=ceil(iw/2)*2:ceil(ih/2)*2` (yuv420p needs even sizes; odd sizes are padded, never resized).
- We call the binary ourselves instead of `imageio_ffmpeg.write_frames()`: that helper resizes frames to a multiple of 16 by default (`macro_block_size`), which would silently change the video size.
- Reading frames stays with OpenCV (`cv2.VideoCapture`): it reads H.264 fine.
- New pinned dependency: `imageio-ffmpeg==0.8.2` (no Python dependencies of its own).

## Alternatives considered
- cv2 `avc1`: does not work with the pip OpenCV build (above). Building OpenCV with libx264 ourselves breaks one-command setup (NFR-5).
- PyAV: smaller download, valid output, but encoding runs in our process (20 ms/frame on the same thread as detection) and its API changes between versions (the spike already hit deprecation warnings for `stream.width/height/pix_fmt/options`).
- System `ffmpeg` (`/usr/bin/ffmpeg`): works on this laptop, but it is not pinned and usually missing on Windows (NFR-3, NFR-5). Used only as a cross-check (`ffprobe`).
- Re-encoding the mp4v file afterwards: two passes over the video and a temp file for nothing.

## Trade-offs and consequences
- Encoding runs in a separate ffmpeg process, in parallel with detection. It competes with torch for CPU cores; the frame-step measurement (ADR-0009, docs/06) includes it.
- +68 MB download / 165 MB on disk. Acceptable next to CPU torch, but it is the biggest cost of this choice.
- Licensing: the bundled ffmpeg binary is GPL-3.0-or-later. Our repo is AGPL-3.0-only (ADR-0006). GPLv3 section 13 explicitly allows combining GPLv3 and AGPLv3 work, and here ffmpeg is a separate program we run, not a library we link. We redistribute nothing ourselves: pip downloads it. If the project's license ever changes away from (A)GPL, this must be re-checked (and x264 has commercial licensing). Not legal advice.
- If the bundled binary is missing for a platform, `get_ffmpeg_exe()` falls back to the `IMAGEIO_FFMPEG_EXE` env var or a system ffmpeg.
