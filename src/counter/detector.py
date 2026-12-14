"""YOLO detection + ByteTrack tracking, converted to plain TrackedObjects.

This is the ONLY module that imports ultralytics (ADR-0004). Everything after
it (counting, annotation, export) works with counter.types only.

Two layers:
1. results_to_tracked_objects(): a pure adapter from one Ultralytics result to
   list[TrackedObject]. It only reads attributes, so tests feed it a fake
   object and never load a model.
2. Detector: owns the model and the tracker state; track(frame) runs one frame.

Verified API and defaults: ADR-0002 (ultralytics 8.4.237).
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
from ultralytics import YOLO
from ultralytics.utils import YAML
from ultralytics.utils.checks import check_yaml

from counter.types import TrackedObject

# COCO class ids: car, motorcycle, bus, truck.
VEHICLE_CLASSES: tuple[int, ...] = (2, 3, 5, 7)


def results_to_tracked_objects(result: Any) -> list[TrackedObject]:
    """Convert one Ultralytics result (one frame) to a list of TrackedObject.

    - Boxes without a track ID are skipped. If no box has an ID,
      result.boxes.id is None and we return [].
    - No confidence filter: counting must see every tracked object
      (docs/02-architecture.md, Confidence boundary).
    - In real Boxes, id and cls are columns of one float tensor, so .tolist()
      gives 3.0, not 3. We call int() on purpose.
    """
    boxes = result.boxes
    if boxes is None or boxes.id is None:
        return []

    names = result.names  # dict: class id -> class name
    objects = []
    for box, cls, conf, track_id in zip(
        boxes.xyxy.tolist(), boxes.cls.tolist(), boxes.conf.tolist(), boxes.id.tolist()
    ):
        class_id = int(cls)
        x1, y1, x2, y2 = (float(v) for v in box)
        objects.append(
            TrackedObject(
                track_id=int(track_id),
                class_id=class_id,
                class_name=str(names[class_id]),
                box=(x1, y1, x2, y2),
                confidence=float(conf),
            )
        )
    return objects


class Detector:
    """YOLO + ByteTrack on one frame at a time.

    Use ONE Detector per video. track() passes persist=True, so the tracker
    keeps its state (track IDs, lost tracks) between calls. Reusing the same
    Detector on a second video would carry old track IDs over into it.
    The pipeline must create a new Detector for every run.
    """

    def __init__(
        self,
        weights: str | Path,
        classes: Sequence[int] = VEHICLE_CLASSES,
        tracker: str = "bytetrack.yaml",
        imgsz: int = 640,
    ) -> None:
        """weights: path to a .pt file. If the file is missing and the name is
        an official one (e.g. yolo26n.pt), Ultralytics downloads it to that path.
        """
        weights = Path(weights)
        weights.parent.mkdir(parents=True, exist_ok=True)
        self._model = YOLO(str(weights))
        self._classes = list(classes)
        self._tracker = tracker
        self._imgsz = imgsz

    @property
    def track_buffer(self) -> int:
        """Frames (track() calls) a lost track is kept alive by the tracker."""
        config = YAML.load(check_yaml(self._tracker))
        return int(config["track_buffer"])

    def track(self, frame: np.ndarray) -> list[TrackedObject]:
        """Detect and track vehicles in one BGR frame (as read by OpenCV).

        No conf argument: track() then uses conf=0.1, which ByteTrack needs
        for its second matching stage. The UI confidence slider is applied
        only when drawing (ADR-0002).
        """
        results = self._model.track(
            frame,
            persist=True,
            tracker=self._tracker,
            classes=self._classes,
            imgsz=self._imgsz,
            verbose=False,
        )
        return results_to_tracked_objects(results[0])
