# Sample videos

Videos are **never committed** (`data/` is gitignored). This file records where each one comes from and under which license, so anyone can get the same file.

## data/sample.mp4 (M2 benchmark clip)
| Field | Value |
|---|---|
| Title | Traffic Flow In The Highway |
| Author | Mike Bird (Pexels) |
| Page | https://www.pexels.com/video/traffic-flow-in-the-highway-2103099/ |
| File used | https://videos.pexels.com/video-files/2103099/2103099-hd_1280_720_60fps.mp4 (the 1280x720 rendition, not the 4K one) |
| Properties | 1280x720, 60 fps, 3600 frames (60 s); fixed, elevated camera over a 4-lane road, dense traffic, dusk |
| SHA-256 | `9e18115c6dd7ec9fb41734d497c71effaa4f6184e7df5acaca4185a4f72f6794` |
| Downloaded | 2026-12-15 |
| License | Pexels License |

Get it:
```bash
curl -L -o data/sample.mp4 https://videos.pexels.com/video-files/2103099/2103099-hd_1280_720_60fps.mp4
sha256sum data/sample.mp4
```

### License check (read at https://www.pexels.com/license/ on 2026-12-15)
- Allowed: free use, also commercial; modification allowed; attribution not required (we credit the author anyway).
- Not allowed: selling unaltered copies; redistributing it on other stock or wallpaper platforms; implying endorsement by people or brands shown; using it in a trademark.
- How we use it: local testing and benchmarking only. It is not committed, not redistributed, and not used to train models, so it fits the license. It does not affect the code's AGPL-3.0 license (the video is input data, not part of the program).
- Number plates are readable in the clip. Do not publish crops or frames that show them.

## data/clip2_download/highway_heavy.mp4 (M5 clip 2, `highway`)
| Field | Value |
|---|---|
| Title | Highway with Heavy Traffic |
| Author | Кайрат Сатдиков (Pexels) |
| Page | https://www.pexels.com/video/highway-with-heavy-traffic-11014949/ |
| File checked | https://videos.pexels.com/video-files/11014949/11014949-hd_1920_1080_30fps.mp4 (20,732,481 bytes) |
| Properties | 1920x1080, 29.97 fps, 851 frames (28.4 s), H.264 + AAC audio; free-flowing traffic, both carriageways, trees hide part of the far one |
| SHA-256 | `530e55bdfe7a31bf0f4b5f12d739bbe22498b453f6e9cf4b4ca63d6e337f04d8` |
| Downloaded | 2026-12-15, to `data/clip2_download/` (gitignored) |
| License | Pexels License (same terms as above) |

**Camera drift (measured):** the camera is not perfectly fixed. Image shift against frame 0 (OpenCV phase correlation): dy = -7 px at 2 s, -32 px at 10 s, -44 px at 20 s, -55 px at 28.4 s; dx reaches -10 px. That is a slow drift of about 2 px/s.

What it means for M5:
- It does **not** enter the count error: the hand count (on the line-only video) and the system count the same pixel line on the same frames.
- It does **not** matter for step 1 vs step 3: that compares the system with itself.
- It is far too slow to make a vehicle cross twice (vehicles move hundreds of px/s) or to confuse ByteTrack.
- The only effect: the line slides about 55 px along the road during the clip, so the lanes it spans (and how close it is to the trees) change a little. Pick the line with this in mind.

Status: **used** as M5 clip 2 (owner's OK, 2026-12-15), with the tilt recorded here. Because of the tilt, the M5 line counts only the near carriageway (docs/06, M5).

Traffic speed vs `sample` (docs/06, M5): median 353 px/s vs 30 px/s; 5.3 vs 0.34 box heights per second.

Get it:
```bash
mkdir -p data/clip2_download
curl -L -o data/clip2_download/highway_heavy.mp4 https://videos.pexels.com/video-files/11014949/11014949-hd_1920_1080_30fps.mp4
sha256sum data/clip2_download/highway_heavy.mp4
```

Also rejected while searching (from the page or the file header): Pixabay 27260 "Highway Traffic" (fixed camera, but only 11.2 s, 29.97 fps); Pexels 8996085 and 16589518 (30 fps but 11-13 s); Pexels 3696060, 5057529, 6269483, 38854045 (24-25 fps).
