import argparse
import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import time
import wave
from pathlib import Path


os.environ.setdefault("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", "1")


def summarize_face_detections(
    detections_json: str,
    decoded_frame_count: int,
    frame_rate: int,
    min_track: int,
    min_face_size: int,
    max_failed_det: int,
) -> dict[str, object]:
    detections = json.loads(detections_json) if detections_json else []
    if not isinstance(detections, list):
        raise RuntimeError("SyncNet face detector returned invalid diagnostics.")

    frame_indices: set[int] = set()
    confidences: list[float] = []
    for detection in detections:
        if not isinstance(detection, dict) or not isinstance(detection.get("frame"), int):
            raise RuntimeError("SyncNet face detector returned invalid frame metadata.")
        frame_indices.add(detection["frame"])
        confidence = detection.get("conf")
        if isinstance(confidence, (int, float)):
            confidences.append(float(confidence))

    longest_detection_run = current_detection_run = 0
    previous_frame: int | None = None
    for frame in sorted(frame_indices):
        current_detection_run = (
            current_detection_run + 1
            if previous_frame is not None and frame == previous_frame + 1
            else 1
        )
        longest_detection_run = max(longest_detection_run, current_detection_run)
        previous_frame = frame

    expected_face_track_frames = decoded_frame_count
    return {
        "decoded_frame_count": decoded_frame_count,
        "face_detection_count": len(detections),
        "face_detection_frame_count": len(frame_indices),
        "face_detection_coverage_ratio": (
            round(len(frame_indices) / expected_face_track_frames, 4)
            if expected_face_track_frames
            else None
        ),
        "longest_consecutive_detection_run_frames": longest_detection_run,
        "longest_consecutive_detection_run_seconds": round(
            longest_detection_run / frame_rate, 3
        ) if frame_rate > 0 else None,
        "face_detection_confidence_min": min(confidences) if confidences else None,
        "face_detection_confidence_max": max(confidences) if confidences else None,
        "face_track_lengths_frames": [],
        "face_track_durations_seconds": [],
        "minimum_face_track_detections_exclusive": min_track,
        "minimum_face_dimension_px": min_face_size,
        "maximum_detection_gap_frames": max_failed_det,
        "detector_confidence_threshold": 0.9,
        "frame_rate": frame_rate,
        "face_crop_size_px": [224, 224],
    }


def summarize_scene_lengths(
    scene_lengths: list[int],
    decoded_frame_count: int,
    minimum_scene_frames: int,
) -> dict[str, object]:
    used_fallback_scene = not scene_lengths and decoded_frame_count > 0
    lengths = scene_lengths or (
        [decoded_frame_count] if decoded_frame_count > 0 else []
    )
    return {
        "scene_count": len(lengths),
        "scene_lengths_frames": lengths,
        "tracking_eligible_scene_count": sum(
            length >= minimum_scene_frames for length in lengths
        ),
        "scene_fallback_used": used_fallback_scene,
    }


def preserve_face_detection_evidence(
    reported_detections_json: str,
    captured_detections: list[dict[str, object]],
) -> tuple[str, bool]:
    if reported_detections_json:
        return reported_detections_json, True
    if captured_detections:
        return json.dumps(captured_detections), True
    return "", False


def ensure_ffmpeg_path() -> tuple[str, tempfile.TemporaryDirectory | None]:
    import imageio_ffmpeg

    existing = shutil.which("ffmpeg")
    if existing:
        return existing, None
    executable = imageio_ffmpeg.get_ffmpeg_exe()
    shim = tempfile.TemporaryDirectory(prefix="deepguard-syncnet-ffmpeg-")
    (Path(shim.name) / "ffmpeg").symlink_to(executable)
    os.environ["PATH"] = f"{shim.name}{os.pathsep}{os.environ.get('PATH', '')}"
    return executable, shim


def trim_media(
    video_path: Path,
    audio_path: Path | None,
    duration: float,
    ffmpeg_path: str,
    temporary_directory: Path,
) -> tuple[Path, Path | None]:
    video_target = temporary_directory / f"limited{video_path.suffix}"
    command = [
        ffmpeg_path, "-v", "error", "-y", "-i", str(video_path),
        "-t", str(duration), "-map", "0:v:0", "-map", "0:a?",
        "-c", "copy", str(video_target),
    ]
    completed = subprocess.run(command, capture_output=True, check=False, timeout=45)
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace")
        raise RuntimeError(f"Could not limit SyncNet video duration: {message}")

    if audio_path is None:
        return video_target, None
    audio_target = temporary_directory / "limited-audio.wav"
    command = [
        ffmpeg_path, "-v", "error", "-y", "-i", str(audio_path),
        "-t", str(duration), "-ac", "1", "-ar", "16000",
        "-c:a", "pcm_s16le", str(audio_target),
    ]
    completed = subprocess.run(command, capture_output=True, check=False, timeout=45)
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace")
        raise RuntimeError(f"Could not limit SyncNet audio duration: {message}")
    return video_target, audio_target


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--video", type=Path)
    parser.add_argument("--audio", type=Path)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--duration", type=float)
    parser.add_argument("--max-duration", type=float, default=10)
    args = parser.parse_args()

    try:
        from syncnet_python import SyncNetPipeline
        from syncnet_python import syncnet_pipeline as syncnet_pipeline_module
    except ImportError as exc:
        print(json.dumps({"error": f"SyncNet runtime dependency unavailable: {exc}"}))
        return 2

    if args.check:
        print(json.dumps({"status": "READY"}))
        return 0
    if (
        args.video is None
        or args.weights is None
        or args.duration is None
        or not args.video.is_file()
    ):
        parser.error("--video, --weights, and --duration are required for inference")

    ffmpeg_path, ffmpeg_shim = ensure_ffmpeg_path()
    try:
        with tempfile.TemporaryDirectory(prefix="deepguard-syncnet-worker-") as directory:
            work = Path(directory)
            video_path = args.video
            audio_path = args.audio
            measured_duration = min(args.duration, args.max_duration)
            if args.duration > measured_duration:
                video_path, audio_path = trim_media(
                    video_path,
                    audio_path,
                    measured_duration,
                    ffmpeg_path,
                    work,
                )
            detected_scene_lengths: list[int] = []
            original_scene_manager = syncnet_pipeline_module.SceneManager

            class DiagnosticSceneManager(original_scene_manager):
                def get_scene_list(self, *scene_args, **scene_kwargs):
                    scenes = super().get_scene_list(*scene_args, **scene_kwargs)
                    if scenes:
                        detected_scene_lengths.extend(
                            end.frame_num - start.frame_num
                            for start, end in scenes
                        )
                    return scenes

            syncnet_pipeline_module.SceneManager = DiagnosticSceneManager
            class DiagnosticSyncNetPipeline(SyncNetPipeline):
                def __init__(self, *pipeline_args, **pipeline_kwargs):
                    self.face_track_attempt_count = 0
                    self.track_attempt_scene_lengths_frames: list[int] = []
                    self.face_track_lengths: list[int] = []
                    self.face_track_segments: list[dict[str, float | int]] = []
                    self.model_load_durations_ms: dict[str, float] = {}
                    self.face_detections: list[dict[str, object]] = []
                    self.face_detection_frame_index = 0
                    self.face_frame_width_px: int | None = None
                    self.face_frame_height_px: int | None = None
                    super().__init__(*pipeline_args, **pipeline_kwargs)

                def _load_s3fd(self, *load_args, **load_kwargs):
                    load_started = time.perf_counter()
                    model = super()._load_s3fd(*load_args, **load_kwargs)
                    self.model_load_durations_ms["s3fd"] = (
                        time.perf_counter() - load_started
                    ) * 1000
                    detect_faces = model.detect_faces

                    def detect_and_record(image, *args, **kwargs):
                        frame_index = self.face_detection_frame_index
                        self.face_detection_frame_index += 1
                        self.face_frame_height_px, self.face_frame_width_px = (
                            image.shape[:2]
                        )
                        boxes = detect_faces(image, *args, **kwargs)
                        for box in boxes:
                            values = box.tolist()
                            if len(values) < 5:
                                raise RuntimeError(
                                    "S3FD returned an invalid face detection."
                                )
                            self.face_detections.append({
                                "frame": frame_index,
                                "bbox": [float(value) for value in values[:4]],
                                "conf": float(values[4]),
                            })
                        return boxes

                    model.detect_faces = detect_and_record
                    return model

                def _load_syncnet(self, *load_args, **load_kwargs):
                    load_started = time.perf_counter()
                    model = super()._load_syncnet(*load_args, **load_kwargs)
                    self.model_load_durations_ms["syncnet"] = (
                        time.perf_counter() - load_started
                    ) * 1000
                    return model

                def _track(self, frame_detections):
                    self.face_track_attempt_count += 1
                    self.track_attempt_scene_lengths_frames.append(
                        len(frame_detections)
                    )
                    tracks = super()._track(frame_detections)
                    for track in tracks:
                        frame_indices = track["frame"]
                        start_frame = int(frame_indices[0])
                        end_frame = int(frame_indices[-1])
                        length = len(frame_indices)
                        self.face_track_lengths.append(length)
                        self.face_track_segments.append({
                            "start_frame": start_frame,
                            "end_frame": end_frame,
                            "duration_seconds": round(
                                length / self.cfg.frame_rate,
                                3,
                            ),
                        })
                    return tracks

            model_load_started = time.perf_counter()
            pipeline = DiagnosticSyncNetPipeline(
                {
                    "syncnet_weights": str(args.weights / "syncnet_v2.model"),
                    "s3fd_weights": str(args.weights / "sfd_face.pth"),
                    "ffmpeg_bin": ffmpeg_path,
                },
                device="cpu",
            )
            model_load_duration_ms = (time.perf_counter() - model_load_started) * 1000
            pipeline_started = time.perf_counter()
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    offsets, confidences, distances, _, _, detections_json, has_face = pipeline.inference(
                        video_path=str(video_path),
                        audio_path=str(audio_path) if audio_path is not None else None,
                        cache_dir=str(work / "cache"),
                    )
            finally:
                syncnet_pipeline_module.SceneManager = original_scene_manager
            pipeline_duration_ms = (time.perf_counter() - pipeline_started) * 1000
            decoded_frame_count = len(list((work / "cache" / "frames").glob("*.jpg")))
            with wave.open(str(work / "cache" / "speech.wav"), "rb") as audio_file:
                audio_duration_seconds = (
                    audio_file.getnframes() / audio_file.getframerate()
                )
            reported_detections_json, has_detected_face = (
                preserve_face_detection_evidence(
                    detections_json,
                    pipeline.face_detections,
                )
            )
            diagnostics = summarize_face_detections(
                reported_detections_json,
                decoded_frame_count,
                pipeline.cfg.frame_rate,
                pipeline.cfg.min_track,
                pipeline.cfg.min_face_size,
                pipeline.cfg.num_failed_det,
            )
            diagnostics["face_detections"] = pipeline.face_detections
            diagnostics["frame_width_px"] = pipeline.face_frame_width_px
            diagnostics["frame_height_px"] = pipeline.face_frame_height_px
            diagnostics["face_track_lengths_frames"] = pipeline.face_track_lengths
            diagnostics["face_track_attempt_count"] = pipeline.face_track_attempt_count
            diagnostics["track_attempt_scene_lengths_frames"] = (
                pipeline.track_attempt_scene_lengths_frames
            )
            diagnostics["face_track_segments"] = pipeline.face_track_segments
            diagnostics["face_track_durations_seconds"] = [
                round(length / pipeline.cfg.frame_rate, 3)
                for length in pipeline.face_track_lengths
            ]
            diagnostics["model_load_duration_ms"] = round(model_load_duration_ms, 2)
            diagnostics["model_component_load_durations_ms"] = {
                name: round(duration, 2)
                for name, duration in pipeline.model_load_durations_ms.items()
            }
            diagnostics["pipeline_duration_ms"] = round(pipeline_duration_ms, 2)
            diagnostics.update(summarize_scene_lengths(
                detected_scene_lengths,
                decoded_frame_count,
                pipeline.cfg.min_track,
            ))
            print(json.dumps({
                "has_face": bool(has_face or has_detected_face),
                "measured_duration_seconds": measured_duration,
                "audio_duration_seconds": round(audio_duration_seconds, 3),
                "diagnostics": diagnostics,
                "tracks": [
                    {
                        "track_index": index,
                        "offset_frames": int(offset),
                        "offset_ms": round(float(offset) * 1000 / 25, 2),
                        "lse_c": float(confidence),
                        "lse_d": float(distance),
                    }
                    for index, (offset, confidence, distance) in enumerate(
                        zip(offsets, confidences, distances)
                    )
                ],
            }))
    finally:
        if ffmpeg_shim is not None:
            ffmpeg_shim.cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
