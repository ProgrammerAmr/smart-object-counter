# Tracking concepts (what ByteTrack does for us)

Written problem-first, before milestone M3 (it was docs/04 until M7). Background for docs/05 and the study guide (docs/08).

## 1. The problem
A detector looks at each frame alone. Frame 10 says "car at (300, 400)". Frame 11 says "car at (305, 398)". The detector does not know these are the same car. To count crossings we must know that, otherwise every frame looks like a new car.

## 2. Why it is hard
- Many similar objects (ten white cars) appear at once.
- Objects get hidden (a bus passes in front) and come back.
- The detector misses an object in some frames or gives a low score.
- Boxes jitter a few pixels between frames even when the car is still.

## 3. Older approaches and why they were not enough
- **Nearest center**: match each new box to the closest old box. Breaks when two cars are close or cross paths.
- **IoU matching** (overlap between old and new box): better, but fails when the object moves fast (no overlap) or is missed for a frame.
- **SORT** (2016): adds a Kalman filter to *predict* where each box will be, then matches predictions to detections by IoU. Good, but throws away low-confidence detections, so a partly hidden car loses its track.

## 4. ByteTrack's big idea
Do not throw away low-score boxes. Match in two rounds:
1. Match high-score detections (>= `track_high_thresh`) to predicted track positions.
2. Match the remaining tracks to low-score detections (between `track_low_thresh` and `track_high_thresh`). A partly hidden car often has a low score; this round keeps its ID alive.
Unmatched high-score detections (>= `new_track_thresh`) start new tracks.

## 5. Components and how they interact, per frame
1. **Predict**: a Kalman filter moves each existing track's box to where it should be now (constant-velocity guess).
2. **Associate**: build a cost matrix (based on IoU between predicted boxes and detections), solve the assignment (Hungarian algorithm), keep pairs better than `match_thresh`.
3. **Update**: matched tracks correct their Kalman state with the real detection.
4. **Lost tracks**: a track with no match becomes *lost*. It keeps predicting for up to `track_buffer` frames. If a detection matches it again, it comes back with the same ID.
5. **Removed tracks**: lost for longer than `track_buffer` frames, it is deleted. If that car appears again it gets a **new ID**.
6. **New tracks**: need confirmation before they get reported (`is_activated`), which filters one-frame false detections.

## 6. Terms we will use
- **Track ID**: integer that should stay the same for the same physical object. It is what makes counting possible.
- **ID switch**: the tracker gives the same car a new ID, or swaps IDs between two cars. Main source of counting errors.
- **Track persistence**: how long a track survives without detections (`track_buffer`). Higher = survives occlusion, but higher risk of attaching the old ID to a different car.

## 7. What this means for our counter
- Counting uses the ID's history, so it inherits every tracker mistake. An ID switch while the car is inside the line's buffer band can lose one count (see doc 05).
- Our state per track must be forgotten some time after the tracker removes the track, so memory does not grow (`forget_after_frames`).

## 8. How we will check it (M3)
Draw IDs on a sample clip and watch: do IDs stay stable through occlusion? Count ID switches by eye in a 20 s clip and record the number.

Done in M3: two ID switches seen, both in the far, dense top region; ByteTrack defaults kept (docs/06 M3, ADR-0002).

## Questions to be able to answer
1. What is the difference between detection and tracking?
2. Why does ByteTrack keep low-confidence boxes?
3. What happens when a car is hidden for 20 frames? For 50 frames?
4. Why do we pass `persist=True`?
