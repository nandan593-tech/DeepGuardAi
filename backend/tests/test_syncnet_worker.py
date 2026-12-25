import json
import runpy
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.syncnet_service import SyncNetService


summarize_face_detections = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "scripts" / "syncnet_worker.py")
)["summarize_face_detections"]
summarize_scene_lengths = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "scripts" / "syncnet_worker.py")
)["summarize_scene_lengths"]
preserve_face_detection_evidence = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "scripts" / "syncnet_worker.py")
)["preserve_face_detection_evidence"]


def test_face_detection_summary_reports_coverage_and_continuity() -> None:
    detections = json.dumps([
        {"frame": 0, "conf": 0.91},
        {"frame": 1, "conf": 0.94},
        {"frame": 1, "conf": 0.92},
        {"frame": 3, "conf": 0.95},
    ])

    summary = summarize_face_detections(
        detections,
        decoded_frame_count=10,
        frame_rate=25,
        min_track=50,
        min_face_size=100,
        max_failed_det=25,
    )

    assert summary["face_detection_count"] == 4
    assert summary["face_detection_frame_count"] == 3
    assert summary["face_detection_coverage_ratio"] == 0.3
    assert summary["longest_consecutive_detection_run_frames"] == 2
    assert summary["minimum_face_track_detections_exclusive"] == 50
    assert summary["face_detection_confidence_min"] == 0.91
    assert summary["face_detection_confidence_max"] == 0.95


def test_scene_summary_reports_tracking_eligibility() -> None:
    summary = summarize_scene_lengths(
        [49, 200],
        decoded_frame_count=249,
        minimum_scene_frames=50,
    )

    assert summary == {
        "scene_count": 2,
        "scene_lengths_frames": [49, 200],
        "tracking_eligible_scene_count": 1,
        "scene_fallback_used": False,
    }


def test_face_detection_evidence_survives_syncnet_no_track_result() -> None:
    captured = [
        {"frame": 0, "bbox": [10.0, 20.0, 50.0, 70.0], "conf": 0.96},
        {"frame": 1, "bbox": [11.0, 20.0, 51.0, 70.0], "conf": 0.98},
    ]

    detections_json, has_face = preserve_face_detection_evidence("", captured)

    assert has_face is True
    assert json.loads(detections_json) == captured


def test_face_detection_evidence_does_not_invent_detections() -> None:
    detections_json, has_face = preserve_face_detection_evidence("", [])

    assert detections_json == ""
    assert has_face is False


@pytest.mark.parametrize(
    ("has_face", "track_attempt_count", "reason_code"),
    [
        (False, 0, "NO_FACE_DETECTIONS"),
        (True, 1, "NO_USABLE_FACE_TRACK"),
        (True, 0, "NO_ELIGIBLE_SCENE"),
    ],
)
def test_syncnet_insufficient_evidence_preserves_worker_diagnostics(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    has_face: bool,
    track_attempt_count: int,
    reason_code: str,
) -> None:
    diagnostics = {
        "decoded_frame_count": 250,
        "face_detection_frame_count": 38,
        "face_detection_coverage_ratio": 0.152,
        "longest_consecutive_detection_run_frames": 34,
        "face_track_lengths_frames": [],
        "face_track_attempt_count": track_attempt_count,
        "tracking_eligible_scene_count": 1 if track_attempt_count else 0,
        "minimum_face_track_detections_exclusive": 50,
        "frame_rate": 25,
    }
    worker_response = {
        "has_face": has_face,
        "measured_duration_seconds": 10.0,
        "audio_duration_seconds": 10.0,
        "diagnostics": diagnostics,
        "tracks": [],
    }
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout=json.dumps(worker_response).encode(),
            stderr=b"",
        ),
    )
    service = SyncNetService(
        tmp_path / "weights",
        tmp_path / "python",
        max_duration_seconds=10,
    )
    monkeypatch.setattr(service, "readiness", lambda: {"status": "READY"})
    monkeypatch.setattr(service, "_verify_weights", lambda: None)

    result = service.analyze(
        b"video",
        b"audio",
        "sample.mp4",
        "sample.wav",
        duration_seconds=20,
    )

    assert result["status"] == "INSUFFICIENT_EVIDENCE"
    assert result["reason_code"] == reason_code
    assert result["face_track_count"] == 0
    assert result["measured_duration_seconds"] == 10.0
    assert result["duration_coverage_ratio"] == 0.5
    assert result["face_tracking_diagnostics"] == diagnostics
    assert result["tracks"] == []


@pytest.mark.parametrize(
    ("audio_duration", "expected_status", "expected_track_count"),
    [
        (5.2, "INSUFFICIENT_EVIDENCE", 0),
        (10.0, "MEASURED_UNCALIBRATED", 1),
    ],
)
def test_syncnet_withholds_tracks_without_full_audio_coverage(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    audio_duration: float,
    expected_status: str,
    expected_track_count: int,
) -> None:
    diagnostics = {
        "frame_rate": 25,
        "face_track_lengths_frames": [250],
        "face_track_segments": [{
            "start_frame": 0,
            "end_frame": 249,
            "duration_seconds": 10.0,
        }],
    }
    worker_response = {
        "has_face": True,
        "measured_duration_seconds": 10.0,
        "audio_duration_seconds": audio_duration,
        "diagnostics": diagnostics,
        "tracks": [{
            "track_index": 0,
            "offset_ms": -600.0,
            "lse_c": 0.79,
            "lse_d": 13.18,
        }],
    }
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout=json.dumps(worker_response).encode(),
            stderr=b"",
        ),
    )
    service = SyncNetService(
        tmp_path / "weights",
        tmp_path / "python",
        max_duration_seconds=10,
    )
    monkeypatch.setattr(service, "readiness", lambda: {"status": "READY"})
    monkeypatch.setattr(service, "_verify_weights", lambda: None)

    result = service.analyze(
        b"video",
        b"audio",
        "sample.mp4",
        "sample.wav",
        duration_seconds=10,
    )

    assert result["status"] == expected_status
    if expected_status == "INSUFFICIENT_EVIDENCE":
        assert result["reason_code"] == "AUDIO_DOES_NOT_COVER_FACE_TRACK"
        assert result["tracks"] == []
        assert result["track_audio_coverage_ratios"] == [0.52]
    else:
        assert len(result["tracks"]) == expected_track_count
        assert result["tracks"][0]["duration_seconds"] == 10.0
        assert result["tracks"][0]["audio_coverage_ratio"] == 1.0
