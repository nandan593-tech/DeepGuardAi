import io
import subprocess
from pathlib import Path
from types import SimpleNamespace

import cv2
import imageio_ffmpeg
import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from app.api import routes
from app.main import app
from app.services.lipsync_service import LipSyncService
from app.services.syncnet_service import SyncNetService


client = TestClient(app)


@pytest.fixture(autouse=True)
def disable_syncnet_in_api_tests(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    monkeypatch.setattr(
        routes,
        "syncnet_service",
        SyncNetService(
            tmp_path / "missing-syncnet-weights",
            tmp_path / "missing-syncnet-python",
        ),
    )


def _write_video(path: Path, frames: list[np.ndarray], fps: float = 10.0) -> bytes:
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (128, 128),
    )
    assert writer.isOpened()
    for frame in frames:
        writer.write(frame)
    writer.release()
    return path.read_bytes()


def _isolated_database(monkeypatch: pytest.MonkeyPatch, path: Path) -> None:
    monkeypatch.setattr(routes.database, "path", path)
    routes.database.init_db()


def test_lipsync_endpoint_returns_inconclusive_for_video_without_audio(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _isolated_database(monkeypatch, tmp_path / "lipsync.sqlite3")
    video = _write_video(
        tmp_path / "blank.mp4",
        [np.zeros((128, 128, 3), dtype=np.uint8) for _ in range(30)],
    )

    response = client.post(
        "/analyze/lipsync",
        files={"video": ("blank.mp4", video, "video/mp4")},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["assessment"] == "INCONCLUSIVE"
    assert result["synchronization_score"] is None
    assert result["experimental_audio_video_offset_ms"] is None
    assert result["audio_present"] is False
    assert result["audio_track_status"] == "NO_AUDIO_TRACK"
    assert result["evidence_quality"]["face_sample_count"] == 0
    assert result["evidence_quality"]["face_coverage"] == 0.0
    assert result["evidence_quality"]["status"] == "LOW"
    assert result["suspicious_timestamps"] == []
    assert result["analysis_id"]
    assert result["analysis_duration_ms"] > 0
    assert result["syncnet_model"]["status"] == "MODEL_UNAVAILABLE"
    assert result["syncnet_model"]["tracks"] == []
    records = client.get("/history").json()["records"]
    stored = next(record for record in records if record["id"] == result["analysis_id"])
    assert stored["type"] == "lipsync"
    assert stored["result"]["synchronization_score"] is None
    assert stored["mediaAvailable"] is False


def test_syncnet_readiness_reports_missing_weights_without_fake_measurements(
    tmp_path: Path,
):
    service = SyncNetService(
        tmp_path / "missing-syncnet-weights",
        tmp_path / "missing-syncnet-python",
    )

    readiness = service.readiness()
    result = service.analyze(
        b"video",
        None,
        "clip.mp4",
        "audio.wav",
        5.0,
    )

    assert readiness["status"] == "MODEL_UNAVAILABLE"
    assert readiness["missing_files"]
    assert result["status"] == "MODEL_UNAVAILABLE"
    assert result["tracks"] == []
    assert "synchronization_score" not in result


def test_lipsync_endpoint_rejects_corrupted_video():
    response = client.post(
        "/analyze/lipsync",
        files={"video": ("corrupt.mp4", b"not a video", "video/mp4")},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "INVALID_MEDIA"


def test_lipsync_endpoint_rejects_unsupported_video_extension():
    response = client.post(
        "/analyze/lipsync",
        files={"video": ("audio.wav", b"not a video", "video/mp4")},
    )

    assert response.status_code == 415
    assert response.json()["detail"]["code"] == "UNSUPPORTED_VIDEO_FORMAT"


@pytest.mark.parametrize(
    ("extension", "codec"),
    [
        ("mp4", "mpeg4"),
        ("mov", "mpeg4"),
        ("mkv", "mpeg4"),
        ("webm", "libvpx"),
        ("avi", "mjpeg"),
    ],
)
def test_supported_video_containers_decode(
    extension: str,
    codec: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _isolated_database(monkeypatch, tmp_path / "lipsync.sqlite3")
    source = tmp_path / "source.mp4"
    _write_video(
        source,
        [np.full((128, 128, 3), index * 5, dtype=np.uint8) for index in range(30)],
    )
    converted_path = tmp_path / f"sample.{extension}"
    converted = subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v", "error",
            "-y",
            "-i", str(source),
            "-c:v", codec,
            str(converted_path),
        ],
        capture_output=True,
        check=False,
    )
    assert converted.returncode == 0, converted.stderr.decode(errors="replace")

    response = client.post(
        "/analyze/lipsync",
        files={"video": (converted_path.name, converted_path.read_bytes(), "video/mp4")},
    )

    assert response.status_code == 200
    assert response.json()["video_quality"]["duration_seconds"] == 3.0
    assert response.json()["assessment"] == "INCONCLUSIVE"


def test_embedded_video_audio_is_extracted_and_measured(tmp_path: Path):
    silent_video = tmp_path / "silent.mp4"
    writer = cv2.VideoWriter(
        str(silent_video),
        cv2.VideoWriter_fourcc(*"mp4v"),
        10.0,
        (128, 128),
    )
    assert writer.isOpened()
    for index in range(30):
        writer.write(np.full((128, 128, 3), index * 5, dtype=np.uint8))
    writer.release()

    audio_path = tmp_path / "audio.wav"
    sf.write(
        audio_path,
        (0.1 * np.sin(2 * np.pi * 440 * np.arange(48_000) / 16_000)).astype(np.float32),
        16_000,
    )
    video_with_audio = tmp_path / "with-audio.mp4"
    muxed = subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v", "error",
            "-y",
            "-i", str(silent_video),
            "-i", str(audio_path),
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac",
            "-shortest",
            str(video_with_audio),
        ],
        capture_output=True,
        check=False,
    )
    assert muxed.returncode == 0, muxed.stderr.decode(errors="replace")

    result = LipSyncService().analyze(
        video_with_audio.read_bytes(),
        video_filename="with-audio.mp4",
    )

    assert result["audio_present"] is True
    assert result["audio_source"] == "embedded_video_audio"
    assert result["audio_track_status"] == "DECODED"
    assert result["audio_quality"]["duration_coverage_ratio"] == 1.0
    assert result["audio_waveform"]
    assert result["assessment"] == "INCONCLUSIVE"
    assert result["synchronization_score"] is None


def test_audio_video_offset_estimate_uses_measured_sample_shift():
    service = LipSyncService()
    rng = np.random.default_rng(42)
    mouth_motion = rng.normal(size=100)
    audio_rms = np.concatenate((np.zeros(3), mouth_motion[:-3]))

    offset_ms, correlation = service._estimate_offset(audio_rms, mouth_motion)

    assert offset_ms == 300
    assert correlation is not None
    assert correlation > 0.99


def test_audio_video_offset_estimate_is_zero_for_aligned_samples():
    service = LipSyncService()
    rng = np.random.default_rng(16)
    aligned = rng.normal(size=100)

    offset_ms, correlation = service._estimate_offset(aligned, aligned)

    assert offset_ms == 0
    assert correlation is not None
    assert correlation > 0.99


def test_audio_video_offset_sign_is_negative_when_audio_leads_video():
    service = LipSyncService()
    rng = np.random.default_rng(24)
    audio = rng.normal(size=100)
    mouth_motion = np.concatenate((np.zeros(2), audio[:-2]))

    offset_ms, correlation = service._estimate_offset(audio, mouth_motion)

    assert offset_ms == -200
    assert correlation is not None
    assert correlation > 0.99


def test_lipsync_route_allows_the_configured_frontend_origin():
    response = client.options(
        "/analyze/lipsync",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"


def test_uploaded_audio_and_face_motion_produce_only_experimental_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    class FaceCascade:
        def empty(self):
            return False

        def detectMultiScale(self, image, *args, **kwargs):
            return np.array([[10, 10, 100, 100]], dtype=np.int32)

    monkeypatch.setattr(cv2, "CascadeClassifier", lambda _path: FaceCascade())
    frames = []
    activity = np.random.default_rng(7).random(40) > 0.5
    for active in activity:
        frame = np.full((128, 128, 3), 100, dtype=np.uint8)
        frame[70:100, 30:95] = 220 if active else 40
        frames.append(frame)
    video = _write_video(tmp_path / "mouth.mp4", frames)

    samples = np.zeros(40 * 1600, dtype=np.float32)
    for index, active in enumerate(activity):
        amplitude = 0.2 if active else 0.005
        start = index * 1600
        samples[start:start + 1600] = amplitude
    audio_buffer = io.BytesIO()
    sf.write(audio_buffer, samples, 16_000, format="WAV")

    result = LipSyncService().analyze(
        video,
        audio_buffer.getvalue(),
        video_filename="mouth.mp4",
        audio_filename="speech.wav",
    )

    assert result["assessment"] == "INCONCLUSIVE"
    assert result["synchronization_score"] is None
    assert result["audio_present"] is True
    assert result["audio_source"] == "uploaded_audio"
    assert result["audio_waveform"]
    assert result["synchronization_timeline"]
    assert result["evidence_quality"]["face_sample_count"] > 0
    assert result["model_name"] == "No validated authenticity detector"
    assert result["suspicious_intervals"] == []
