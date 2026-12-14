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
