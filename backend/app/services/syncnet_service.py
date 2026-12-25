import hashlib
import json
import math
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional


SYNCNET_SHA256 = "961e8696f888fce4f3f3a6c3d5b3267cf5b343100b238e79b2659bff2c605442"
S3FD_SHA256 = "d54a87c2b7543b64729c9a25eafd188da15fd3f6e02f0ecec76ae1b30d86c491"
SYNCNET_SOURCE = "https://www.robots.ox.ac.uk/~vgg/software/lipsync/"
SYNCNET_LICENSE = "CC-BY research use; not cleared for commercial use"


class SyncNetInferenceError(RuntimeError):
    pass


class SyncNetService:
    model_name = "Oxford SyncNet V2"
    model_version = "syncnet_v2"

    def __init__(
        self,
        weights_path: Path,
        worker_python: Path,
        max_duration_seconds: int = 10,
    ) -> None:
        self.weights_path = Path(weights_path)
        self.worker_python = Path(worker_python)
        self.max_duration_seconds = max_duration_seconds
        self.worker_script = (
            Path(__file__).resolve().parents[3] / "scripts" / "syncnet_worker.py"
        )
        self.project_root = self.worker_script.parents[1]
        self._verified_weights = False

    def readiness(self) -> dict[str, object]:
        missing_weights = [
            str(path)
            for path in self._weight_paths()
            if not path.is_file() or path.stat().st_size == 0
        ]
        if missing_weights:
            return self._unavailable(
                "Required SyncNet weight files are missing or empty.",
                missing_weights,
            )
        try:
            self._verify_weights()
        except (OSError, SyncNetInferenceError) as exc:
            return self._unavailable(
                f"SyncNet weight verification failed: {exc}",
                [],
            )
        if not self.worker_python.is_file():
            return self._unavailable(
                "The isolated SyncNet Python environment is not installed.",
                [],
            )
        if not self.worker_script.is_file():
            return self._unavailable(
                f"SyncNet worker script was not found: {self.worker_script}",
                [],
            )
        try:
            completed = subprocess.run(
                [
                    str(self.worker_python),
                    "-m",
                    "scripts.syncnet_worker",
                    "--check",
                ],
                capture_output=True,
                check=False,
                timeout=15,
                cwd=self.project_root,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return self._unavailable(
                f"Could not verify the isolated SyncNet runtime: {exc}",
                [],
            )
        if completed.returncode != 0:
            detail = completed.stdout.decode("utf-8", errors="replace").strip()
            if not detail:
                detail = completed.stderr.decode("utf-8", errors="replace").strip()
            return self._unavailable(
                f"SyncNet runtime dependency check failed: {detail}",
                [],
            )
        return {
            "status": "READY",
            "model_name": self.model_name,
            "model_version": self.model_version,
            "reason": None,
            "missing_files": [],
            "license": SYNCNET_LICENSE,
            "source": SYNCNET_SOURCE,
            "task": "Audio-video synchronization measurement only",
        }

    def analyze(
        self,
        video_bytes: bytes,
        audio_bytes: Optional[bytes],
        video_filename: str,
        audio_filename: str,
        duration_seconds: float,
        audio_available: bool = True,
    ) -> dict[str, object]:
        ready = self.readiness()
        result: dict[str, object] = {
            **ready,
            "tracks": [],
            "offset_units": "frames at 25 fps",
            "score_semantics": (
                "LSE-C and LSE-D are raw SyncNet alignment measurements, "
                "not probabilities, calibrated scores, or authenticity evidence."
            ),
            "model_limitations": [
                "SyncNet measures audio-video synchronization; it does not detect deepfakes or determine authenticity.",
                "The Oxford weights are licensed for research use and have not been independently validated for DeepGuardAI.",
                "Only the first configured duration of longer media is measured.",
                "Audio and video are assumed to share the same starting timestamp.",
                "SyncNet measurements are withheld when the decoded audio does not cover the detected face track.",
            ],
        }
        if ready["status"] != "READY":
            return result
        if not audio_available:
            result.update({
                "status": "INSUFFICIENT_EVIDENCE",
                "reason": "The video has no decodable audio track and no separate audio was supplied.",
            })
            return result
        if duration_seconds < 2:
            result.update({
                "status": "INSUFFICIENT_EVIDENCE",
                "reason": "SyncNet requires a longer continuous face-and-speech segment.",
            })
            return result
        if not video_bytes:
            raise SyncNetInferenceError("The uploaded video is empty.")

        self._verify_weights()
        started = time.perf_counter()
        try:
            with tempfile.TemporaryDirectory(prefix="deepguard-syncnet-") as directory:
                root = Path(directory)
                video_path = root / self._safe_filename(video_filename, ".mp4")
                video_path.write_bytes(video_bytes)
                command = [
                    str(self.worker_python),
                    "-m",
                    "scripts.syncnet_worker",
                    "--video",
                    str(video_path),
                    "--weights",
                    str(self.weights_path),
                    "--duration",
                    str(duration_seconds),
                    "--max-duration",
                    str(self.max_duration_seconds),
                ]
                if audio_bytes:
                    audio_path = root / self._safe_filename(audio_filename, ".wav")
                    audio_path.write_bytes(audio_bytes)
                    command.extend(["--audio", str(audio_path)])
                completed = subprocess.run(
                    command,
                    capture_output=True,
                    check=False,
                    timeout=180,
                    cwd=self.project_root,
                )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise SyncNetInferenceError(f"SyncNet worker could not complete: {exc}") from exc

        inference_duration_ms = (time.perf_counter() - started) * 1000
        if completed.returncode != 0:
            detail = completed.stderr.decode("utf-8", errors="replace").strip()
            if not detail:
                detail = completed.stdout.decode("utf-8", errors="replace").strip()
            raise SyncNetInferenceError(
                f"SyncNet worker exited with status {completed.returncode}: {detail[-2000:]}"
            )
        try:
            worker_result = json.loads(completed.stdout)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise SyncNetInferenceError(
                "SyncNet worker returned invalid JSON."
            ) from exc

        tracks = worker_result.get("tracks")
        if not isinstance(tracks, list) or not all(
            isinstance(track, dict) for track in tracks
        ):
            raise SyncNetInferenceError("SyncNet worker response did not contain track results.")
        try:
            measured_duration = float(worker_result.get("measured_duration_seconds", 0))
            audio_duration = float(worker_result.get("audio_duration_seconds", 0))
        except (TypeError, ValueError) as exc:
            raise SyncNetInferenceError(
                "SyncNet worker returned invalid media durations."
            ) from exc
        if (
            not math.isfinite(measured_duration)
            or measured_duration <= 0
            or not math.isfinite(audio_duration)
            or audio_duration <= 0
        ):
            raise SyncNetInferenceError(
                "SyncNet worker returned invalid media durations."
            )
        diagnostics = worker_result.get("diagnostics")
        if not isinstance(diagnostics, dict):
            raise SyncNetInferenceError(
                "SyncNet worker response did not contain face-tracking diagnostics."
            )
        result.update({
            "measured_duration_seconds": measured_duration,
            "duration_coverage_ratio": round(
                min(1.0, measured_duration / duration_seconds),
                4,
            ),
            "audio_duration_seconds": audio_duration,
            "audio_window_coverage_ratio": round(
                min(1.0, audio_duration / measured_duration),
                4,
            ) if measured_duration > 0 else None,
            "face_tracking_diagnostics": diagnostics,
            "inference_duration_ms": inference_duration_ms,
        })
        if not worker_result.get("has_face") or not tracks:
            if not worker_result.get("has_face"):
                reason = (
                    "S3FD did not detect a face at its configured confidence threshold."
                )
                reason_code = "NO_FACE_DETECTIONS"
            elif diagnostics.get("tracking_eligible_scene_count") == 0:
                reason = (
                    "S3FD detected faces, but scene detection produced no eligible "
                    "scene of at least 50 frames for tracking."
                )
                reason_code = "NO_ELIGIBLE_SCENE"
            else:
                reason = (
                    "S3FD detected faces, but none passed SyncNet's tracking filters "
                    "(more than 50 detections per track, IoU above 0.5, and average "
                    "face dimension above 100 pixels)."
                )
                reason_code = "NO_USABLE_FACE_TRACK"
            result.update({
                "status": "INSUFFICIENT_EVIDENCE",
                "reason": reason,
                "reason_code": reason_code,
                "face_track_count": 0,
            })
            return result
        track_segments = diagnostics.get("face_track_segments")
        frame_rate = diagnostics.get("frame_rate")
        if (
            not isinstance(track_segments, list)
            or len(track_segments) != len(tracks)
            or not isinstance(frame_rate, (int, float))
            or frame_rate <= 0
        ):
            raise SyncNetInferenceError(
                "SyncNet worker returned incomplete face-track timing metadata."
            )
        audio_coverages: list[float] = []
        track_end_seconds: list[float] = []
        for segment in track_segments:
            if not isinstance(segment, dict):
                raise SyncNetInferenceError(
                    "SyncNet worker returned invalid face-track timing metadata."
                )
            start_frame = segment.get("start_frame")
            end_frame = segment.get("end_frame")
            if not isinstance(start_frame, int) or not isinstance(end_frame, int):
                raise SyncNetInferenceError(
                    "SyncNet worker returned invalid face-track timing metadata."
                )
            start_seconds = start_frame / frame_rate
            end_seconds = (end_frame + 1) / frame_rate
            duration = end_seconds - start_seconds
            if duration <= 0:
                raise SyncNetInferenceError(
                    "SyncNet worker returned an invalid face-track duration."
                )
            overlap = max(
                0.0,
                min(end_seconds, audio_duration) - start_seconds,
            )
            audio_coverages.append(min(1.0, overlap / duration))
            track_end_seconds.append(end_seconds)
        result["track_audio_coverage_ratios"] = [
            round(coverage, 4) for coverage in audio_coverages
        ]
        if any(
            audio_duration + 1 / frame_rate < end_seconds
            for end_seconds in track_end_seconds
        ):
            result.update({
                "status": "INSUFFICIENT_EVIDENCE",
                "reason_code": "AUDIO_DOES_NOT_COVER_FACE_TRACK",
                "reason": (
                    "The supplied audio does not cover the full detected face-track "
                    "window, so SyncNet measurements are withheld."
                ),
                "face_track_count": len(tracks),
                "tracks": [],
            })
            return result
        for track, segment, audio_coverage in zip(
            tracks,
            track_segments,
            audio_coverages,
        ):
            for key in ("offset_ms", "lse_c", "lse_d"):
                if not isinstance(track.get(key), (int, float)) or not math.isfinite(track[key]):
                    raise SyncNetInferenceError(
                        f"SyncNet worker returned an invalid {key} value."
                    )
            track["start_seconds"] = round(
                segment["start_frame"] / frame_rate,
                3,
            )
            track["end_seconds"] = round(
                (segment["end_frame"] + 1) / frame_rate,
                3,
            )
            track["duration_seconds"] = round(
                (segment["end_frame"] - segment["start_frame"] + 1) / frame_rate,
                3,
            )
            track["audio_coverage_ratio"] = round(audio_coverage, 4)

        result.update({
            "status": "MEASURED_UNCALIBRATED",
            "reason": None,
            "reason_code": None,
            "tracks": tracks,
            "face_track_count": len(tracks),
            "measured_duration_seconds": measured_duration,
            "duration_coverage_ratio": round(
                min(1.0, measured_duration / duration_seconds),
                4,
            ),
            "inference_duration_ms": inference_duration_ms,
        })
        return result

    def _weight_paths(self) -> tuple[Path, Path]:
        return (
            self.weights_path / "syncnet_v2.model",
            self.weights_path / "sfd_face.pth",
        )

    def _verify_weights(self) -> None:
        if self._verified_weights:
            return
        expected = (
            (self._weight_paths()[0], SYNCNET_SHA256),
            (self._weight_paths()[1], S3FD_SHA256),
        )
        for path, digest in expected:
            if self._sha256(path) != digest:
                raise SyncNetInferenceError(
                    f"SyncNet weight checksum mismatch for {path.name}."
                )
        self._verified_weights = True

    def _unavailable(
        self,
        reason: str,
        missing_files: list[str],
    ) -> dict[str, object]:
        return {
            "status": "MODEL_UNAVAILABLE",
            "model_name": self.model_name,
            "model_version": self.model_version,
            "reason": reason,
            "missing_files": missing_files,
            "license": SYNCNET_LICENSE,
            "source": SYNCNET_SOURCE,
        }

    def _sha256(self, path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _safe_filename(filename: str, fallback_suffix: str) -> str:
        suffix = Path(filename).suffix.lower()
        if not suffix or len(suffix) > 10 or not suffix[1:].isalnum():
            suffix = fallback_suffix
        return f"input{suffix}"
