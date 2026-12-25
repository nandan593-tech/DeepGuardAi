import io
from fastapi.testclient import TestClient
import cv2
import numpy as np
import asyncio
import base64
import json
import sqlite3
import websockets
import soundfile as sf
import pytest

from app.main import app
from app.services.fusion_service import MultimodalFusionService
from app.services.scam_service import ScamIntelligenceService
from app.services.audio_service import AudioAnalysisService
from app.services.speaker_service import (
    EMBEDDING_DIMENSION,
    EMBEDDING_VERSION,
    InsufficientAudioEvidence,
    SpeakerService,
)


client = TestClient(app)


def test_scam_digital_arrest():
    result = ScamIntelligenceService().analyze(
        "This is a digital arrest warrant. Send money immediately and share OTP."
    )
    assert result["risk_score"] >= 31
    assert "digital_arrest" in result["indicator_categories"]
    assert "credentials" in result["indicator_categories"]


def test_multimodal_missing_modalities():
    result = MultimodalFusionService().fuse()
    assert result["inconclusive"] is True
    assert result["risk_category"] == "INCONCLUSIVE"
    assert result["overall_risk_score"] is None


def test_multimodal_does_not_invent_missing_scores():
    result = MultimodalFusionService().fuse(
        audio={"assessment": "INCONCLUSIVE", "audio_quality": {"score": 0.8}},
        video={"assessment": "INCONCLUSIVE", "video_quality": {"score": 0.9}},
    )
    assert result["inconclusive"] is True
    assert result["overall_risk_score"] is None
    assert result["contributions"] == {}


def test_multimodal_preserves_measured_zero_score():
    result = MultimodalFusionService().fuse(
        audio={
            "assessment": "GENUINE",
            "actual_model_score": 0.0,
            "audio_quality": {"score": 1.0},
        },
    )
    assert result["inconclusive"] is False
    assert result["overall_risk_score"] == 0.0
    assert result["contributions"]["audio"]["risk_0_100"] == 0.0


def test_multimodal_excludes_inconclusive_audio_and_speaker_mismatch():
    result = MultimodalFusionService().fuse(
        audio={
            "assessment": "INCONCLUSIVE",
            "actual_model_score": 0.99,
            "audio_quality": {"score": 1.0},
        },
        speaker={
            "assessment": "INCONCLUSIVE",
            "similarity_score": -0.4,
            "calibration_status": "NOT_CALIBRATED",
        },
    )
    assert result["inconclusive"] is True
    assert result["overall_risk_score"] is None
    assert result["contributions"] == {}
    assert result["non_risk_evidence"]["speaker_similarity"]["included_in_deepfake_risk"] is False


def _speaker_service_for_test(tmp_path):
    service = SpeakerService.__new__(SpeakerService)
    service.db = tmp_path / "speaker.sqlite3"
    service.session = None
    service.input_name = None
    service.embedding_dimension = EMBEDDING_DIMENSION
    service.load_error = None
    service.audio_service = AudioAnalysisService()
    service.init_db()
    return service


def _store_speaker_reference(service, embedding):
    with sqlite3.connect(service.db) as con:
        con.execute(
            "INSERT INTO voice_references "
            "(subject_id, embedding, consent_at, embedding_version) "
            "VALUES (?, ?, datetime('now'), ?)",
            (
                "consented-subject",
                ",".join(str(float(value)) for value in embedding),
                EMBEDDING_VERSION,
            ),
        )


def test_speaker_fbank_uses_expected_dimensions_and_cmvn():
    sample_rate = 16000
    times = np.arange(sample_rate * 2, dtype=np.float32) / sample_rate
    samples = (0.1 * np.sin(2 * np.pi * 220 * times)).astype(np.float32)

    features = SpeakerService._fbank_features(samples, sample_rate)

    assert features.shape == (198, 80)
    assert np.allclose(features.mean(axis=0), 0.0, atol=5e-5)


def test_speaker_enrollment_requires_explicit_consent(tmp_path):
    service = _speaker_service_for_test(tmp_path)

    with pytest.raises(ValueError, match="Consent is required"):
        service.enroll("consented-subject", False, b"")


def test_speaker_similarity_stays_inconclusive_without_calibration(tmp_path, monkeypatch):
    service = _speaker_service_for_test(tmp_path)
    reference = np.zeros(EMBEDDING_DIMENSION, dtype=np.float32)
    reference[0] = 1.0
    _store_speaker_reference(service, reference)
    quality = {"usable_for_inference": True, "voiced_duration_seconds": 2.0}
    monkeypatch.setattr(
        service,
        "_extract_embedding_and_quality",
        lambda _: (reference.copy(), quality, 1.0),
    )

    result = service.verify("consented-subject", b"audio")

    assert result["similarity_score"] == 1.0
    assert result["assessment"] == "INCONCLUSIVE"
    assert result["calibration_status"] == "NOT_CALIBRATED"


def test_speaker_silence_returns_inconclusive_without_inference(tmp_path):
    service = _speaker_service_for_test(tmp_path)
    reference = np.zeros(EMBEDDING_DIMENSION, dtype=np.float32)
    reference[0] = 1.0
    _store_speaker_reference(service, reference)

    audio = io.BytesIO()
    sf.write(audio, np.zeros(16000 * 3, dtype=np.float32), 16000, format="WAV")
    result = service.verify("consented-subject", audio.getvalue())

    assert result["assessment"] == "INCONCLUSIVE"
    assert result["similarity_score"] is None
    assert result["audio_quality"]["usable_for_inference"] is False
    assert service.session is None


def test_scam_endpoint():
    response = client.post(
        "/scam/intelligence",
        json={"text": "The CEO demands an urgent UPI payment and password."},
    )
    assert response.status_code == 200
    assert "indicator_categories" in response.json()


def test_invalid_scam_text():
    response = client.post("/scam/intelligence", json={"text": "  "})
    assert response.status_code == 400


def test_video_readiness_contract():
    response = client.get("/model/readiness/video")
    assert response.status_code == 200
    assert response.json()["status"] in {"READY", "MODEL_UNAVAILABLE"}


def test_speaker_readiness_contract():
    response = client.get("/speaker/readiness")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"READY", "MODEL_UNAVAILABLE"}
    assert body["embedding_dimension"] == EMBEDDING_DIMENSION


def test_onnx_status_contract():
    response = client.get("/onnx/status")
    assert response.status_code == 200
    assert response.json()["enabled_for_inference"] is False


def test_invalid_video_upload():
    response = client.post(
        "/analyze/video",
        files={"file": ("bad.mp4", b"not video", "video/mp4")},
    )
    assert response.status_code in {400, 503}


def test_websocket_pcm_envelope():
    sr = 16000
    pcm = (np.sin(2 * np.pi * 220 * np.arange(sr * 3) / sr) * 32767).astype("<i2")
    envelope = {
        "type": "pcm",
        "sampleRate": sr,
        "data": base64.b64encode(pcm.tobytes()).decode(),
    }
    with client.websocket_connect("/ws/analyze") as websocket:
        websocket.send_text(json.dumps(envelope))
        result = websocket.receive_json()
        assert "assessment" in result
        assert result["assessment"] == "INCONCLUSIVE"


def test_extension_session_event_contract():
    response = client.post(
        "/sessions/test-session/event",
        json={"type": "monitoring_status", "active": True, "status": "Connected"},
    )
    assert response.status_code == 200
    status = client.get("/sessions/test-session")
    assert status.status_code == 200
    assert status.json()["event_count"] >= 1


def test_actual_evaluation_metrics_contract():
    response = client.get("/evaluation/metrics")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"EVALUATED", "NOT_EVALUATED"}
    if body["status"] == "EVALUATED":
        assert "audio" in body["modalities"]
        assert "video" in body["modalities"]


def test_compression_results_contract():
    response = client.get("/compression/results")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"EVALUATED", "NOT_EVALUATED"}


def test_onnx_status_contract():
    response = client.get("/onnx/status")
    assert response.status_code == 200
    body = response.json()
    assert body["quantized_status"] in {"WORKING", "BLOCKED", "NOT_IMPLEMENTED"}
    assert body["enabled_for_inference"] is False


def test_database_history_and_session_contract():
    session = client.post(
        "/monitoring/sessions",
        json={"source": "microphone", "consent": True},
    )
    assert session.status_code == 200
    session_id = session.json()["session_id"]
    stopped = client.post(
        f"/monitoring/sessions/{session_id}/stop",
        json={"assessment": "INCONCLUSIVE", "total_segments": 0},
    )
    assert stopped.status_code == 200
    history = client.get("/history")
    assert history.status_code == 200
    assert "records" in history.json()
    stats = client.get("/dashboard/stats")
    assert stats.status_code == 200
    assert "total_analyses" in stats.json()


def test_evaluation_history_contract():
    saved = client.post(
        "/evaluation/runs",
        json={"results": {"status": "NOT_EVALUATED"}, "gaps": []},
    )
    assert saved.status_code == 200
    runs = client.get("/evaluation/runs")
    assert runs.status_code == 200
    assert len(runs.json()["runs"]) >= 1
