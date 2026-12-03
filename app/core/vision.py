"""Computer Vision & Density Module using YOLOv8 and OpenCV."""

import base64
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from app.config import COCO_VEHICLE_CLASSES, LANES
from app.core.signal_controller import calculate_adaptive_green_times, compute_pcu


class TrafficVisionAnalyzer:
    """Detects vehicles in intersection frames, assigns lane ROIs, and computes PCU density."""

    def __init__(self, model_name: str = "yolov8n.pt") -> None:
        self.model_name = model_name
        self._model = None
        self._load_error: Optional[str] = None

    def _get_model(self):
        if self._model is None and self._load_error is None:
            try:
                from ultralytics import YOLO

                self._model = YOLO(self.model_name)
            except Exception as exc:  # pragma: no cover
                self._load_error = str(exc)
        return self._model

    @staticmethod
    def _assign_lane_roi(cx: float, cy: float, width: int, height: int) -> str:
        """Divide frame into 4 quadrant ROIs corresponding to N, S, E, W approach lanes."""
        nx = cx / max(1, width)
        ny = cy / max(1, height)
        # Diagonal split around image center
        if ny < 0.5 and abs(nx - 0.5) <= abs(ny - 0.5) + 0.12:
            return "N"
        if ny >= 0.5 and abs(nx - 0.5) <= abs(ny - 0.5) + 0.12:
            return "S"
        if nx < 0.5:
            return "W"
        return "E"

    @staticmethod
    def _draw_roi_guides(frame: np.ndarray) -> None:
        h, w = frame.shape[:2]
        color = (90, 210, 255)
        cv2.line(frame, (w // 2, 0), (w // 2, h), color, 1, cv2.LINE_AA)
        cv2.line(frame, (0, h // 2), (w, h // 2), color, 1, cv2.LINE_AA)
        labels = [
            ("NORTH LANE", (w // 2 - 60, 28)),
            ("SOUTH LANE", (w // 2 - 60, h - 18)),
            ("WEST LANE", (16, h // 2 - 12)),
            ("EAST LANE", (w - 130, h // 2 - 12)),
        ]
        for text, pos in labels:
            cv2.putText(
                frame, text, pos, cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2, cv2.LINE_AA
            )

    def analyze_image_bytes(self, image_bytes: bytes, conf: float = 0.30) -> dict:
        """Run YOLOv8 vehicle detection on an uploaded image and compute lane PCUs."""
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("Could not decode image file.")
        return self.analyze_frame(frame, conf=conf)

    def analyze_video_file(
        self, video_path: Path, sample_every_n: int = 15, max_samples: int = 6, conf: float = 0.30
    ) -> dict:
        """Sample frames from a video file, run YOLOv8, and aggregate density metrics."""
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise ValueError("Could not open video file.")

        frame_idx = 0
        sampled_results: List[dict] = []
        last_result: Optional[dict] = None

        try:
            while len(sampled_results) < max_samples:
                ok, frame = cap.read()
                if not ok:
                    break
                if frame_idx % sample_every_n == 0:
                    res = self.analyze_frame(frame, conf=conf)
                    sampled_results.append(res)
                    last_result = res
                frame_idx += 1
        finally:
            cap.release()

        if not sampled_results or last_result is None:
            raise ValueError("No readable frames found in video.")

        # Average vehicle counts across sampled frames
        avg_lane_counts: Dict[str, Dict[str, int]] = {
            lane: {"car": 0, "motorcycle": 0, "bus": 0, "truck": 0} for lane in LANES
        }
        n = len(sampled_results)
        for res in sampled_results:
            for lane in LANES:
                for cls_name in avg_lane_counts[lane]:
                    avg_lane_counts[lane][cls_name] += res["lane_counts"][lane][cls_name]

        for lane in LANES:
            for cls_name in avg_lane_counts[lane]:
                avg_lane_counts[lane][cls_name] = round(avg_lane_counts[lane][cls_name] / n)

        lane_pcus = {lane: compute_pcu(avg_lane_counts[lane]) for lane in LANES}
        recommended_green = calculate_adaptive_green_times(lane_pcus)

        return {
            "source_type": "video",
            "frames_analyzed": n,
            "model": last_result["model"],
            "total_vehicles": sum(sum(c.values()) for c in avg_lane_counts.values()),
            "lane_counts": avg_lane_counts,
            "lane_pcus": lane_pcus,
            "recommended_green_times": recommended_green,
            "detections": last_result["detections"],
            "annotated_image_base64": last_result["annotated_image_base64"],
        }

    def analyze_frame(self, frame: np.ndarray, conf: float = 0.30) -> dict:
        """Analyze a single BGR OpenCV frame with YOLOv8 and return annotated base64 + stats."""
        h, w = frame.shape[:2]
        annotated = frame.copy()
        self._draw_roi_guides(annotated)

        lane_counts: Dict[str, Dict[str, int]] = {
            lane: {"car": 0, "motorcycle": 0, "bus": 0, "truck": 0} for lane in LANES
        }
        detections: List[dict] = []

        model = self._get_model()
        used_model = self.model_name

        if model is not None:
            results = model.predict(frame, conf=conf, verbose=False)
            for r in results:
                if r.boxes is None:
                    continue
                for box in r.boxes:
                    cls_id = int(box.cls[0].item())
                    if cls_id not in COCO_VEHICLE_CLASSES:
                        continue
                    cls_name = COCO_VEHICLE_CLASSES[cls_id]
                    score = float(box.conf[0].item())
                    x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                    cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
                    lane = self._assign_lane_roi(cx, cy, w, h)

                    lane_counts[lane][cls_name] += 1
                    detections.append(
                        {
                            "class": cls_name,
                            "confidence": round(score, 2),
                            "lane": lane,
                            "bbox": [x1, y1, x2, y2],
                        }
                    )

                    box_colors = {
                        "car": (46, 204, 113),
                        "motorcycle": (241, 196, 15),
                        "bus": (52, 152, 219),
                        "truck": (231, 76, 60),
                    }
                    c = box_colors.get(cls_name, (255, 255, 255))
                    cv2.rectangle(annotated, (x1, y1), (x2, y2), c, 2)
                    cv2.putText(
                        annotated,
                        f"{cls_name} {score:.2f} [{lane}]",
                        (x1, max(16, y1 - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.48,
                        c,
                        2,
                        cv2.LINE_AA,
                    )
        else:
            used_model = f"fallback-unavailable ({self._load_error})"

        lane_pcus = {lane: compute_pcu(lane_counts[lane]) for lane in LANES}
        recommended_green = calculate_adaptive_green_times(lane_pcus)

        _, buf = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
        b64 = base64.b64encode(buf.tobytes()).decode("ascii")

        return {
            "source_type": "image",
            "frames_analyzed": 1,
            "model": used_model,
            "total_vehicles": len(detections),
            "lane_counts": lane_counts,
            "lane_pcus": lane_pcus,
            "recommended_green_times": recommended_green,
            "detections": detections,
            "annotated_image_base64": f"data:image/jpeg;base64,{b64}",
        }
