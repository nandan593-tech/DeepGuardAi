import subprocess
import tempfile
import time
from pathlib import Path
from typing import Dict, Optional

import cv2
import imageio_ffmpeg
import numpy as np


class LipSyncService:
    sample_rate = 16_000
    timeline_rate = 10
    max_waveform_points = 600

    def analyze(
        self,
        video_bytes: bytes,
        audio_bytes: Optional[bytes] = None,
        video_filename: str = "upload.mp4",
        audio_filename: str = "upload.wav",
        max_duration_seconds: int = 120,
    ) -> Dict[str, object]:
        started = time.perf_counter()
        if not video_bytes:
            raise ValueError("Uploaded video is empty.")

        with tempfile.TemporaryDirectory(prefix="deepguard-lipsync-") as directory:
            video_path = Path(directory) / self._safe_filename(video_filename, ".mp4")
            video_path.write_bytes(video_bytes)
            capture = cv2.VideoCapture(str(video_path))
            if not capture.isOpened():
                capture.release()
                raise ValueError("Could not decode the uploaded video.")

            fps = float(capture.get(cv2.CAP_PROP_FPS))
            frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
            width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
            duration = frame_count / fps if fps > 0 and frame_count > 0 else 0.0
            if duration <= 0:
                capture.release()
                raise ValueError("Video duration could not be determined.")
            if duration > max_duration_seconds:
                capture.release()
                raise ValueError(
                    f"Video exceeds the {max_duration_seconds}-second duration limit."
                )

            face_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            )
            if face_cascade.empty():
                capture.release()
                raise RuntimeError("OpenCV's frontal-face cascade is unavailable.")

            mouth_motion: list[Optional[float]] = []
            face_detected: list[bool] = []
            video_times: list[float] = []
            previous_mouth: Optional[np.ndarray] = None
            previous_face: Optional[tuple[int, int, int, int]] = None
            frame_index = 0
            sample_stride = max(1, round(fps / self.timeline_rate))

            while True:
                ok, frame = capture.read()
                if not ok:
                    break
                if frame_index % sample_stride == 0:
                    time_seconds = frame_index / fps
                    if frame.shape[1] > 640:
                        scaled_height = round(frame.shape[0] * 640 / frame.shape[1])
                        frame = cv2.resize(frame, (640, scaled_height), interpolation=cv2.INTER_AREA)
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    boxes = face_cascade.detectMultiScale(
                        gray,
                        scaleFactor=1.1,
                        minNeighbors=4,
                        minSize=(40, 40),
                    )
                    face = self._select_face(boxes, previous_face)
                    video_times.append(time_seconds)
                    face_detected.append(face is not None)
                    if face is None:
                        mouth_motion.append(None)
                        previous_mouth = None
                    else:
                        previous_face = face
                        x, y, w, h = face
                        left = max(0, x + int(w * 0.18))
                        right = min(gray.shape[1], x + int(w * 0.82))
                        top = max(0, y + int(h * 0.58))
                        bottom = min(gray.shape[0], y + int(h * 0.92))
                        mouth_region = gray[top:bottom, left:right]
                        if mouth_region.size == 0:
                            mouth_motion.append(None)
                            previous_mouth = None
                        else:
                            mouth_region = cv2.resize(
                                mouth_region, (64, 32), interpolation=cv2.INTER_AREA
                            )
                            movement = (
                                float(np.mean(cv2.absdiff(mouth_region, previous_mouth)) / 255.0)
                                if previous_mouth is not None
                                else None
                            )
                            mouth_motion.append(movement)
                            previous_mouth = mouth_region
                frame_index += 1
            capture.release()
            decoded_frame_count = frame_index

            if not video_times:
                raise ValueError("No video frames could be decoded.")

            selected_audio_path: Optional[Path] = None
            audio_source = "none"
            if audio_bytes:
                selected_audio_path = Path(
                    directory
                ) / self._safe_filename(audio_filename, ".wav")
                selected_audio_path.write_bytes(audio_bytes)
                audio_source = "uploaded_audio"
            else:
                audio_source = "embedded_video_audio"

            if selected_audio_path is None:
                selected_audio_path = video_path
            audio_samples, audio_status = self._decode_audio(selected_audio_path, duration)

        audio_envelope: list[dict[str, float]] = []
        if audio_samples is not None and audio_samples.size:
            window_size = max(1, round(self.sample_rate / self.timeline_rate))
            for start in range(0, len(audio_samples), window_size):
                window = audio_samples[start:start + window_size]
                if window.size:
                    audio_envelope.append({
                        "time_seconds": (start + window.size / 2) / self.sample_rate,
                        "rms": float(np.sqrt(np.mean(np.square(window), dtype=np.float64))),
                    })

        timeline_times = np.arange(
            max(1, int(np.ceil(duration * self.timeline_rate))),
            dtype=np.float64,
        ) / self.timeline_rate
        video_motion = self._interpolate_motion(video_times, mouth_motion, timeline_times)
        sampled_face = np.asarray(face_detected, dtype=np.float64)
        face_timeline = (
            np.interp(timeline_times, video_times, sampled_face)
            if video_times
            else np.zeros(len(timeline_times), dtype=np.float64)
        )
        audio_values = np.asarray([point["rms"] for point in audio_envelope], dtype=np.float64)
        face_sample_count = sum(face_detected)
        usable_motion_samples = sum(value is not None for value in mouth_motion)
        face_coverage = face_sample_count / len(face_detected) if face_detected else 0.0
        audio_quality = None
        if audio_samples is not None and audio_samples.size:
            audio_quality = {
                "mean_rms": float(np.sqrt(np.mean(np.square(audio_samples), dtype=np.float64))),
                "peak_amplitude": float(np.max(np.abs(audio_samples))),
                "clipped_sample_ratio": float(np.mean(np.abs(audio_samples) >= 0.999)),
                "duration_coverage_ratio": min(
                    1.0,
                    len(audio_samples) / self.sample_rate / duration,
                ),
                "interpretation": "Signal quality measurements only; not evidence of synthetic speech.",
            }
        offset = None
        correlation = None
        measurement_status = "INSUFFICIENT_EVIDENCE"
        if (
            audio_values.size >= self.timeline_rate * 2
            and len(video_motion) >= self.timeline_rate * 2
            and face_coverage >= 0.5
            and usable_motion_samples >= self.timeline_rate * 2
        ):
            aligned_length = min(len(audio_values), len(video_motion))
            offset, correlation = self._estimate_offset(
                audio_values[:aligned_length],
                video_motion[:aligned_length],
            )
            if offset is not None:
                measurement_status = "EXPERIMENTAL_ESTIMATE_NOT_VALIDATED"

        waveform_stride = max(1, len(audio_envelope) // self.max_waveform_points)
        audio_waveform = audio_envelope[::waveform_stride][:self.max_waveform_points]
        synchronization_timeline = []
        timeline_length = max(len(timeline_times), len(audio_envelope))
        for index in range(timeline_length):
            synchronization_timeline.append({
                "time_seconds": round(index / self.timeline_rate, 3),
                "audio_rms": audio_envelope[index]["rms"] if index < len(audio_envelope) else None,
                "mouth_motion": (
                    float(video_motion[index])
                    if index < len(video_motion) and face_timeline[index] >= 0.5
                    else None
                ),
                "face_detected": (
                    bool(face_timeline[index] >= 0.5)
                    if index < len(face_timeline)
                    else False
                ),
            })

        limitations = [
            "No validated lip-sync authenticity detector is available; authenticity assessment remains inconclusive.",
            "The mouth-region motion and audio-envelope correlation are experimental measurements, not validated indicators of manipulation.",
            "OpenCV Haar face localization can miss faces, especially under pose, occlusion, lighting, or compression changes.",
            "An estimated offset is not calibrated and must not be used alone to infer synthetic media.",
        ]
        return {
            "assessment": "INCONCLUSIVE",
            "synchronization_score": None,
            "score_semantics": "No validated synchronization score is available.",
            "experimental_audio_video_offset_ms": offset,
            "experimental_alignment_correlation": correlation,
            "offset_measurement_status": measurement_status,
            "audio_source": audio_source,
            "audio_track_status": audio_status,
            "audio_present": bool(audio_samples is not None and audio_samples.size),
            "audio_sample_rate_hz": self.sample_rate if audio_samples is not None else None,
            "audio_duration_seconds": (
                len(audio_samples) / self.sample_rate if audio_samples is not None else None
            ),
            "audio_quality": audio_quality,
            "audio_waveform": audio_waveform,
            "synchronization_timeline": synchronization_timeline,
            "suspicious_timestamps": [],
            "suspicious_intervals": [],
            "evidence_quality": {
                "status": (
                    "LOW"
                    if audio_samples is None
                    or usable_motion_samples < 10
                    or face_coverage < 0.5
                    else "EXPERIMENTAL"
                ),
                "face_sample_count": face_sample_count,
                "face_coverage": round(face_coverage, 4),
                "timeline_sample_count": len(video_times),
                "audio_sample_count": len(audio_envelope),
            },
            "video_quality": {
                "duration_seconds": round(duration, 3),
                "fps": fps,
                "frame_count": frame_count,
                "decoded_frame_count": decoded_frame_count,
                "decode_incomplete": decoded_frame_count < frame_count,
                "resolution": f"{width}x{height}",
            },
            "model_name": "No validated authenticity detector",
            "model_version": None,
            "method": "FFmpeg audio decode, OpenCV Haar face localization, mouth-region frame differences, and RMS-envelope cross-correlation",
            "model_limitations": limitations,
            "analysis_duration_ms": (time.perf_counter() - started) * 1000,
        }

    @staticmethod
    def _safe_filename(filename: str, fallback_suffix: str) -> str:
        suffix = Path(filename).suffix.lower()
        if not suffix or len(suffix) > 10 or not suffix[1:].isalnum():
            suffix = fallback_suffix
        return f"input{suffix}"

    @staticmethod
    def _select_face(boxes, previous_face) -> Optional[tuple[int, int, int, int]]:
        candidates = [tuple(int(value) for value in box) for box in boxes]
        if not candidates:
            return None
        if previous_face is None:
            return max(candidates, key=lambda box: box[2] * box[3])

        def overlap(box):
            x1, y1, w1, h1 = box
            x2, y2, w2, h2 = previous_face
            intersection = max(0, min(x1 + w1, x2 + w2) - max(x1, x2)) * max(
                0, min(y1 + h1, y2 + h2) - max(y1, y2)
            )
            union = w1 * h1 + w2 * h2 - intersection
            return intersection / union if union else 0.0

        best = max(candidates, key=overlap)
        return best if overlap(best) >= 0.05 else max(
            candidates, key=lambda box: box[2] * box[3]
        )

    def _decode_audio(
        self,
        source_path: Path,
        max_duration_seconds: float,
    ) -> tuple[Optional[np.ndarray], str]:
        command = [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v", "error",
            "-i", str(source_path),
            "-t", str(max_duration_seconds),
            "-map", "0:a:0",
            "-vn",
            "-ac", "1",
            "-ar", str(self.sample_rate),
            "-f", "f32le",
            "pipe:1",
        ]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                check=False,
                timeout=45,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Audio decoding exceeded the 45-second processing limit.") from exc
        except (OSError, RuntimeError) as exc:
            raise RuntimeError(f"FFmpeg audio decoding is unavailable: {exc}") from exc

        if completed.returncode != 0:
            message = completed.stderr.decode("utf-8", errors="replace").lower()
            no_stream = any(text in message for text in (
                "matches no streams",
                "does not contain any stream",
                "does not contain any audio",
            ))
            if source_path.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm", ".avi"} and no_stream:
                return None, "NO_AUDIO_TRACK"
            if no_stream:
                return None, "NO_AUDIO_TRACK"
            if source_path.suffix.lower() not in {".mp4", ".mov", ".mkv", ".webm", ".avi"}:
                raise ValueError("Could not decode the uploaded audio file.")
            return None, "AUDIO_TRACK_DECODE_FAILED"
        if not completed.stdout:
            return None, "NO_AUDIO_TRACK"
        samples = np.frombuffer(completed.stdout, dtype="<f4").copy()
        if not np.all(np.isfinite(samples)):
            raise ValueError("Decoded audio contains invalid sample values.")
        return samples, "DECODED"

    @staticmethod
    def _interpolate_motion(
        times: list[float],
        values: list[Optional[float]],
        target_times: np.ndarray,
    ) -> np.ndarray:
        indexes = [index for index, value in enumerate(values) if value is not None]
        if not indexes:
            return np.zeros(len(target_times), dtype=np.float64)
        return np.interp(
            target_times,
            np.asarray([times[index] for index in indexes], dtype=np.float64),
            np.asarray([values[index] for index in indexes], dtype=np.float64),
        )

    def _estimate_offset(
        self,
        audio_values: np.ndarray,
        visual_values: np.ndarray,
    ) -> tuple[Optional[int], Optional[float]]:
        audio = self._standardize(audio_values)
        visual = self._standardize(visual_values)
        if audio is None or visual is None:
            return None, None

        max_lag = int(min(self.timeline_rate * 1.5, len(audio) // 3))
        best: Optional[tuple[float, int]] = None
        for lag in range(-max_lag, max_lag + 1):
            if lag > 0:
                audio_part, visual_part = audio[lag:], visual[:-lag]
            elif lag < 0:
                audio_part, visual_part = audio[:lag], visual[-lag:]
            else:
                audio_part, visual_part = audio, visual
            if len(audio_part) < self.timeline_rate * 2:
                continue
            value = float(np.mean(audio_part * visual_part))
            if best is None or value > best[0]:
                best = (value, lag)
        if best is None or best[0] <= 0:
            return None, None
        return round(best[1] / self.timeline_rate * 1000), round(best[0], 4)

    @staticmethod
    def _standardize(values: np.ndarray) -> Optional[np.ndarray]:
        if values.size == 0 or not np.all(np.isfinite(values)):
            return None
        centered = values.astype(np.float64) - float(np.mean(values))
        deviation = float(np.std(centered))
        if deviation <= 1e-8:
            return None
        return centered / deviation
