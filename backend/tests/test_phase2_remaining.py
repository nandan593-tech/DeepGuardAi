from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_transcription_readiness_contract():
    response = client.get("/transcription/readiness")
    assert response.status_code == 200
    assert response.json()["status"] in {"READY", "MODEL_UNAVAILABLE"}


def test_controlled_notification_event():
    response = client.post("/notifications/test", json={"risk": 75})
    assert response.status_code == 200
    assert response.json()["status"] == "CONTROLLED_TEST_EVENT"
    assert "No AI model prediction" in response.json()["message"]


def test_remaining_feature_status_api():
    response = client.get("/phase2/remaining-features")
    assert response.status_code == 200
    body = response.json()
    assert body["total_mandatory_features"] == 18


def test_transcription_actual_audio_endpoint():
    wav = b"RIFF" + b"\x00" * 44
    response = client.post(
        "/transcribe/audio",
        files={"file": ("tiny.wav", wav, "audio/wav")},
    )
    assert response.status_code in {200, 400, 503}


def test_attribution_endpoint_contract():
    response = client.post(
        "/video/attribution",
        files={"file": ("bad.mp4", b"not video", "video/mp4")},
    )
    assert response.status_code in {400, 503}


def test_performance_stats_contract():
    response = client.get("/performance/stats")
    assert response.status_code == 200
    body = response.json()
    assert "hardware" in body
    assert "process" in body
    assert "model_sizes_bytes" in body
