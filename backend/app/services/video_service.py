import hashlib
import time
import uuid
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Dict, List, Optional, Set, Tuple

import cv2
import numpy as np

from ..core.config import settings


class VideoAnalysisService:
    MODEL_NAME = "dima806/deepfake_vs_real_image_detection"
    MODEL_VERSION = "ViT-base-224-local"
    MODEL_LICENSE = "Apache-2.0"
    MAX_SAMPLED_FRAMES = 24
    QUALITY_BLUR_VARIANCE_THRESHOLD = 50.0
    QUALITY_LOW_LIGHT_THRESHOLD = 40.0
    ANALYSIS_DEPTHS = {"quick": 6, "standard": 12, "detailed": 24}

    def __init__(self) -> None:
        self.model = None
        self.processor = None
        self.error: Optional[str] = None
        self._loaded = False
        self.path = Path(__file__).resolve().parents[3] / "models" / "weights" / "deepfake-image-vit"

    def load_model(self) -> bool:
        if self._loaded:
            return self.model is not None
        self._loaded = True
        if not self.path.exists():
            self.error = f"Model path not found: {self.path}"
            return False
        try:
            from transformers import AutoImageProcessor, AutoModelForImageClassification

            self.processor = AutoImageProcessor.from_pretrained(
                str(self.path), local_files_only=True
            )
            self.model = AutoModelForImageClassification.from_pretrained(
                str(self.path), local_files_only=True
            )
            self.model.eval()
            return True
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {exc}"
            return False

    def readiness(self) -> Dict[str, object]:
        if not self.load_model():
            return {
                "status": "MODEL_UNAVAILABLE",
                "model_name": self.MODEL_NAME,
                "model_version": self.MODEL_VERSION,
                "message": self.error or "Video model unavailable.",
            }
        labels = {
            str(index): str(label)
            for index, label in self.model.config.id2label.items()
        }
        fake_index = self._find_label_index(labels, {"fake", "synthetic", "deepfake"})
        real_index = self._find_label_index(labels, {"real", "genuine", "authentic"})
        labels_supported = fake_index is not None and real_index is not None
        return {
            "status": "READY" if labels_supported else "MODEL_UNAVAILABLE",
            "model_name": self.MODEL_NAME,
            "model_version": self.MODEL_VERSION,
            "license": self.MODEL_LICENSE,
            "labels": labels,
            "classification_status": "INCONCLUSIVE_UNTIL_INDEPENDENTLY_VALIDATED",
            "message": (
                "Local image classifier loaded. It is not independently validated as a video detector; "
                "scores are diagnostic and the overall assessment remains inconclusive."
                if labels_supported
                else "The local model does not expose supported genuine and synthetic class labels."
            ),
        }

    @staticmethod
    def _find_label_index(labels: Dict[str, str], expected: Set[str]) -> Optional[int]:
        for index, label in labels.items():
            if label.strip().lower() in expected:
                try:
                    return int(index)
                except ValueError:
                    return None
        return None

    @staticmethod
    def _sample_indices(frame_count: int, sample_budget: int) -> Set[int]:
        if frame_count <= 0 or sample_budget <= 0:
            return set()
        return {
            int(index)
            for index in np.linspace(
                0,
                frame_count - 1,
                min(frame_count, sample_budget),
                dtype=np.int64,
            )
        }

    @staticmethod
    def _frame_quality(frame: np.ndarray) -> Dict[str, object]:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        brightness = float(np.mean(gray))
        blur_variance = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        height, width = gray.shape
        return {
            "mean_luminance_0_255": brightness,
            "laplacian_variance": blur_variance,
            "low_light_heuristic": brightness < VideoAnalysisService.QUALITY_LOW_LIGHT_THRESHOLD,
            "blur_heuristic": blur_variance < VideoAnalysisService.QUALITY_BLUR_VARIANCE_THRESHOLD,
            "width": int(width),
            "height": int(height),
            "interpretation": "Input-quality measurements only; not manipulation evidence.",
        }

    @staticmethod
    def _letterbox_rgb(image: np.ndarray) -> np.ndarray:
        height, width = image.shape[:2]
        side = max(height, width)
        canvas = np.full((side, side, 3), 127, dtype=np.uint8)
        top = (side - height) // 2
        left = (side - width) // 2
        canvas[top:top + height, left:left + width] = image
        return canvas

    @staticmethod
    def _frame_fingerprint(frame: np.ndarray) -> bytes:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        thumbnail = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA)
        return hashlib.sha256(thumbnail.tobytes()).digest()

    @staticmethod
    def _decode_timestamp(capture: cv2.VideoCapture, frame_index: int, fps: float) -> Optional[float]:
        timestamp_ms = float(capture.get(cv2.CAP_PROP_POS_MSEC))
        if np.isfinite(timestamp_ms) and timestamp_ms >= 0:
            return timestamp_ms / 1000.0
        if fps > 0 and np.isfinite(fps):
            return frame_index / fps
        return None

    def analyze(
        self,
        data: bytes,
        max_sampled_frames: int = 12,
        analysis_depth: str = "standard",
    ) -> Dict[str, object]:
        started = time.perf_counter()
        if not data:
            raise ValueError("Video file is empty")
        if (
            isinstance(max_sampled_frames, bool)
            or not isinstance(max_sampled_frames, int)
            or not 1 <= max_sampled_frames <= self.MAX_SAMPLED_FRAMES
        ):
            raise ValueError(
                f"Sample budget must be between 1 and {self.MAX_SAMPLED_FRAMES}"
            )

        with NamedTemporaryFile(suffix=".mp4") as temp:
            temp.write(data)
            temp.flush()
            capture = cv2.VideoCapture(temp.name)
            if not capture.isOpened():
                capture.release()
                raise ValueError("Could not decode video")
            try:
                fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
                declared_frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
                height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
                fourcc_value = int(capture.get(cv2.CAP_PROP_FOURCC) or 0)
                codec = "".join(
                    chr((fourcc_value >> (8 * index)) & 0xFF)
                    for index in range(4)
                ).strip("\x00 ")
                declared_duration = (
                    declared_frame_count / fps
                    if fps > 0 and declared_frame_count > 0
                    else None
                )
                if (
                    declared_duration is not None
                    and declared_duration > settings.max_duration_seconds
                ):
                    raise ValueError(
                        f"Video exceeds the {settings.max_duration_seconds}-second duration limit"
                    )

                planned_indices = self._sample_indices(
                    declared_frame_count, max_sampled_frames
                )
                sampling_method = "uniform_temporal" if planned_indices else "sequential_fallback"
                frames: List[Tuple[int, Optional[float], np.ndarray]] = []
                frame_index = 0
                decode_failed = False
                previous_timestamp: Optional[float] = None
                while True:
                    ok, frame = capture.read()
                    if not ok:
                        decode_failed = (
                            declared_frame_count > 0
                            and frame_index < declared_frame_count
                        )
                        break
                    timestamp = self._decode_timestamp(capture, frame_index, fps)
                    if (
                        timestamp is not None
                        and previous_timestamp is not None
                        and timestamp <= previous_timestamp
                        and fps > 0
                    ):
                        timestamp = frame_index / fps
                    if timestamp is not None:
                        previous_timestamp = timestamp
                        if timestamp > settings.max_duration_seconds:
                            capture.release()
                            raise ValueError(
                                f"Video exceeds the {settings.max_duration_seconds}-second duration limit"
                            )
                    should_sample = (
                        frame_index in planned_indices
                        if planned_indices
                        else len(frames) < max_sampled_frames
                    )
                    if should_sample:
                        frames.append((frame_index, timestamp, frame.copy()))
                    frame_index += 1
                decoded_frame_count = frame_index
            finally:
                capture.release()

        if not frames:
            raise ValueError("Video contains no decodable frames")
        if not self.load_model():
            raise RuntimeError("MODEL_UNAVAILABLE")

        import torch

        id2label = {
            str(index): str(label)
            for index, label in self.model.config.id2label.items()
        }
        fake_index = self._find_label_index(id2label, {"fake", "synthetic", "deepfake"})
        real_index = self._find_label_index(id2label, {"real", "genuine", "authentic"})
        if fake_index is None or real_index is None or fake_index == real_index:
            raise RuntimeError("MODEL_LABEL_UNSUPPORTED")

        face_cascade = None
        try:
            face_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            )
            if face_cascade.empty():
                face_cascade = None
        except AttributeError:
            face_cascade = None

        frame_scores: List[dict] = []
        video_scores: List[float] = []
        face_counts: List[int] = []
        inference_times: List[float] = []
        quality_rows: List[Dict[str, object]] = []
        fingerprints: Dict[bytes, int] = {}
        decoded_fps = fps if np.isfinite(fps) and fps > 0 else None
        for sample_number, (frame_index, timestamp, frame) in enumerate(frames):
            frame_height, frame_width = frame.shape[:2]
            quality = self._frame_quality(frame)
            quality_rows.append(quality)
            fingerprint = self._frame_fingerprint(frame)
            duplicate_of = fingerprints.get(fingerprint)
            if duplicate_of is None:
                fingerprints[fingerprint] = frame_index

            boxes: List[Tuple[int, int, int, int]] = []
            if face_cascade is not None and duplicate_of is None:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                detected = face_cascade.detectMultiScale(gray, 1.1, 5)
                boxes = [
                    (max(0, int(x)), max(0, int(y)), max(1, int(w)), max(1, int(h)))
                    for x, y, w, h in detected[:4]
                ]

            face_results: List[dict] = []
            face_counts.append(len(boxes))
            if duplicate_of is None and face_cascade is not None:
                for x, y, w, h in boxes:
                    x2 = min(frame_width, x + w)
                    y2 = min(frame_height, y + h)
                    face = frame[y:y2, x:x2]
                    if face.size == 0:
                        continue
                    rgb = cv2.cvtColor(face, cv2.COLOR_BGR2RGB)
                    prepared = self._letterbox_rgb(rgb)
                    inference_started = time.perf_counter()
                    inputs = self.processor(images=prepared, return_tensors="pt")
                    with torch.inference_mode():
                        logits = self.model(**inputs).logits
                        probabilities = torch.softmax(logits, dim=-1).squeeze(0)
                    latency_ms = (time.perf_counter() - inference_started) * 1000
                    inference_times.append(latency_ms)
                    raw_logits = logits.detach().cpu().squeeze(0).tolist()
                    class_scores = probabilities.detach().cpu().tolist()
                    fake_score = float(class_scores[fake_index])
                    real_score = float(class_scores[real_index])
                    face_results.append({
                        "bounding_box_xywh": [x, y, x2 - x, y2 - y],
                        "raw_logits": [float(value) for value in raw_logits],
                        "class_scores": {
                            id2label[str(index)]: float(value)
                            for index, value in enumerate(class_scores)
                            if str(index) in id2label
                        },
                        "fake_class_score": fake_score,
                        "real_class_score": real_score,
                        "model_confidence_uncalibrated": float(max(class_scores)),
                        "inference_latency_ms": latency_ms,
                    })

            frame_score = (
                float(np.median([item["fake_class_score"] for item in face_results]))
                if face_results
                else None
            )
            if frame_score is not None:
                video_scores.append(frame_score)
            provisional_class = (
                "SUSPICIOUS_SYNTHETIC"
                if frame_score is not None and frame_score >= 0.65
                else "GENUINE"
                if frame_score is not None and frame_score <= 0.35
                else "INCONCLUSIVE"
            )
            frame_scores.append({
                "frame_id": sample_number,
                "frame_index": frame_index,
                "time_seconds": timestamp,
                "model_name": self.MODEL_NAME,
                "model_version": self.MODEL_VERSION,
                "raw_logits": (
                    [float(value) for value in np.mean(
                        [item["raw_logits"] for item in face_results], axis=0
                    )]
                    if face_results
                    else None
                ),
                "score": frame_score,
                "score_semantics": "Uncalibrated Fake-class softmax output; not a probability of video manipulation.",
                "provisional_model_classification": provisional_class,
                "model_confidence_uncalibrated": (
                    float(np.median([
                        item["model_confidence_uncalibrated"]
                        for item in face_results
                    ]))
                    if face_results
                    else None
                ),
                "uncertainty": None,
                "quality": quality,
                "face_available": bool(face_results),
                "face_count": len(boxes),
                "face_boxes_xywh": [list(box) for box in boxes],
                "face_results": face_results,
                "inference_latency_ms": float(sum(
                    item["inference_latency_ms"] for item in face_results
                )),
                "duplicate_of_frame": duplicate_of,
                "evidence_available": bool(face_results),
            })

        score = float(np.median(video_scores)) if video_scores else None
        frame_probabilities = [
            float(point["score"])
            for point in frame_scores
            if isinstance(point["score"], (int, float))
        ]
        score_deltas = [
            abs(current - previous)
            for previous, current in zip(frame_probabilities, frame_probabilities[1:])
        ]
        sampled_frame_count = len(frames)
        usable_frame_count = len(video_scores)
        detected_face_counts = [count for count in face_counts if count > 0]
        face_consistency = (
            float(np.clip(
                1.0 - np.std(detected_face_counts) /
                max(np.mean(detected_face_counts), 1.0),
                0.0,
                1.0,
            ))
            if detected_face_counts and face_cascade is not None
            else None
        )
        planned_sample_count = len(planned_indices) if planned_indices else min(
            max_sampled_frames, declared_frame_count or max_sampled_frames
        )
        rejected_frame_count = max(0, planned_sample_count - sampled_frame_count)
        face_detected_sample_count = sum(count > 0 for count in face_counts)
        average_inference_latency = (
            float(np.mean(inference_times)) if inference_times else None
        )
        duration_seconds = (
            declared_duration
            if declared_duration is not None
            else max(
                (point["time_seconds"] for point in frame_scores
                 if isinstance(point["time_seconds"], (int, float))),
                default=None,
            )
        )
        estimated_bitrate_kbps = (
            len(data) * 8 / duration_seconds / 1000
            if duration_seconds and duration_seconds > 0
            else None
        )
        model_prediction = (
            "SUSPICIOUS_SYNTHETIC"
            if score is not None and score >= 0.65
            else "GENUINE"
            if score is not None and score <= 0.35
            else "INCONCLUSIVE"
        )
        suspicious_frames = [
            {
                "sample_number": point["frame_id"],
                "frame_index": point["frame_index"],
                "time_seconds": point["time_seconds"],
                "uncalibrated_score": round(float(point["score"]), 4),
                "face_count": point["face_count"],
                "evidence_quality": point["quality"],
            }
            for point in frame_scores
            if isinstance(point["score"], (int, float)) and point["score"] >= 0.65
        ]
        return {
            "analysis_id": str(uuid.uuid4()),
            "model_name": self.MODEL_NAME,
            "model_version": self.MODEL_VERSION,
            "model_license": self.MODEL_LICENSE,
            "model_task": "Image classifier applied to sampled face crops; not a temporal video detector.",
            "assessment": "INCONCLUSIVE",
            "assessment_reason": (
                "The local image classifier has not passed independent video-level validation. "
                "Its current 20-sample smoke evaluation is not suitable for authenticity decisions."
            ),
            "provisional_model_classification": model_prediction,
            "actual_model_score": score,
            "score_semantics": (
                "Uncalibrated median Fake-class softmax score across usable sampled frames; "
                "not a calibrated probability or validated video risk."
            ),
            "analysis_depth": analysis_depth,
            "video_quality": {
                "width": width,
                "height": height,
                "resolution": f"{width}x{height}" if width > 0 and height > 0 else None,
                "fps": decoded_fps,
                "total_frame_count": declared_frame_count or None,
                "decoded_frame_count": decoded_frame_count,
                "sampled_frame_count": sampled_frame_count,
                "analyzed_frame_count": sampled_frame_count,
                "usable_frame_count": usable_frame_count,
                "rejected_frame_count": rejected_frame_count,
                "inconclusive_frame_count": sampled_frame_count - usable_frame_count,
                "planned_sample_count": planned_sample_count,
                "sampling_budget": max_sampled_frames,
                "sampling_method": sampling_method,
                "duration_seconds": duration_seconds,
                "decode_incomplete": decode_failed,
                "codec_fourcc": codec or None,
                "estimated_bitrate_kbps": estimated_bitrate_kbps,
                "compression_quality": "NOT_MEASURED",
                "frame_quality_summary": {
                    "mean_luminance_0_255": (
                        float(np.mean([
                            float(row["mean_luminance_0_255"])
                            for row in quality_rows
                        ]))
                        if quality_rows
                        else None
                    ),
                    "blurred_sample_count": sum(
                        bool(row["blur_heuristic"]) for row in quality_rows
                    ),
                    "low_light_sample_count": sum(
                        bool(row["low_light_heuristic"]) for row in quality_rows
                    ),
                },
            },
            "face_detection": {
                "method": (
                    "OpenCV Haar frontal-face detector"
                    if face_cascade is not None
                    else "Unavailable; face localization was not performed"
                ),
                "proof_status": (
                    "Face localization only; not deepfake evidence"
                    if face_cascade is not None
                    else "No face localization was available; model inference was omitted"
                ),
                "analyzed_face_count": sum(face_counts),
                "face_detection_coverage": (
                    face_detected_sample_count / sampled_frame_count
                    if sampled_frame_count and face_cascade is not None
                    else None
                ),
                "temporal_face_consistency": face_consistency,
                "temporal_face_consistency_interpretation":
                    "Descriptive face-count stability only; not manipulation evidence.",
                "face_tracking": "NOT_IMPLEMENTED",
                "occlusion_assessment": "NOT_IMPLEMENTED",
            },
            "suspicious_frames": suspicious_frames,
            "frame_scores": frame_scores,
            "temporal_consistency": {
                "method": "Absolute score changes between usable sampled frames in timestamp order.",
                "mean_absolute_score_change": (
                    float(np.mean(score_deltas)) if score_deltas else None
                ),
                "maximum_absolute_score_change": (
                    float(np.max(score_deltas)) if score_deltas else None
                ),
                "interpretation": "Descriptive model-score variability only; not manipulation evidence.",
            },
            "inference_latency_ms": (
                float(sum(inference_times)) if inference_times else None
            ),
            "frame_inference_latency_ms": average_inference_latency,
            "analysis_duration_ms": (time.perf_counter() - started) * 1000,
            "uncertainty": None,
            "model_validation": {
                "status": "NOT_INDEPENDENTLY_VALIDATED",
                "reason": "No independent held-out video evaluation or score calibration is available.",
            },
            "model_limitations": [
                "The available model is an image classifier; it was not trained or independently validated as a temporal video detector.",
                "The current local smoke evaluation is poor and is not an independent held-out or cross-generator benchmark; it is not suitable for authenticity decisions.",
                "Frame scores are uncalibrated model outputs, not probabilities or verified risk.",
                "Frame quality measurements and score variability are descriptive; they are not manipulation evidence.",
                "Haar face localization is heuristic; tracking, occlusion analysis, and scene-aware sampling are not implemented.",
                "Compression quality, lip-sync, audio-video fusion, and model-derived attribution are not included in this analysis response.",
                "No usable face frames produce no model score and no authenticity conclusion.",
            ],
            "recommended_verification_action":
                "Verify the participant through a previously trusted channel.",
        }
