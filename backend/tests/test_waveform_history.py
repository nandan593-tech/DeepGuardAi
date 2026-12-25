from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_monitoring_session_waveform_persistence():
    started = client.post(
        "/monitoring/sessions",
        json={"source": "microphone", "consent": True},
    )
    assert started.status_code == 200
    session_id = started.json()["session_id"]
    stopped = client.post(
        f"/monitoring/sessions/{session_id}/stop",
        json={
            "status": "COMPLETED",
            "assessment": "INCONCLUSIVE",
            "average_risk": 25.0,
            "maximum_risk": 50.0,
            "waveform": [0.1, -0.2, 0.3, -0.1],
            "waveform_timestamps": [0.0, 1.0, 2.0, 3.0],
            "risk_timeline": [{"time": "00:00", "risk": 25}],
            "confidence_timeline": [{"time": "00:00", "confidence": 50}],
            "classification_timeline": [{"time": "00:00", "label": "INCONCLUSIVE"}],
        },
    )
    assert stopped.status_code == 200
    detail = client.get(f"/monitoring/sessions/{session_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["waveform"] == [0.1, -0.2, 0.3, -0.1]
    assert body["risk_timeline"][0]["risk"] == 25
    assert body["confidence_timeline"][0]["confidence"] == 50


def test_monitoring_session_delete_removes_waveform():
    started = client.post(
        "/monitoring/sessions",
        json={"source": "microphone", "consent": True},
    )
    session_id = started.json()["session_id"]
    client.post(
        f"/monitoring/sessions/{session_id}/stop",
        json={"status": "COMPLETED", "waveform": [0.25]},
    )
    deleted = client.delete(f"/monitoring/sessions/{session_id}")
    assert deleted.status_code == 200
    detail = client.get(f"/monitoring/sessions/{session_id}")
    assert detail.status_code == 404


def test_monitoring_media_not_available_when_retention_disabled():
    started = client.post(
        "/monitoring/sessions",
        json={"source": "microphone", "consent": True},
    )
    session_id = started.json()["session_id"]
    client.post(
        f"/monitoring/sessions/{session_id}/stop",
        json={"status": "COMPLETED", "waveform": [0.1]},
    )
    media = client.get(f"/monitoring/sessions/{session_id}/media")
    assert media.status_code == 404
    assert media.json()["detail"]["code"] == "MEDIA_NOT_RETAINED"


def test_monitoring_multipart_recording_retention():
    started = client.post(
        "/monitoring/sessions",
        json={"source": "microphone", "consent": True},
    )
    session_id = started.json()["session_id"]
    stopped = client.post(
        f"/monitoring/sessions/{session_id}/stop",
        data={"summary": '{"status":"COMPLETED","waveform":[0.1,-0.2]}'},
        files={"media": ("test.webm", b"test-recording", "audio/webm")},
    )
    assert stopped.status_code == 200
    assert stopped.json()["media_available"] is True
    download = client.get(f"/monitoring/sessions/{session_id}/media")
    assert download.status_code == 200
    assert download.content == b"test-recording"


def test_monitoring_session_delete_removes_media_reference():
    started = client.post(
        "/monitoring/sessions",
        json={"source": "microphone", "consent": True},
    )
    session_id = started.json()["session_id"]
    client.post(
        f"/monitoring/sessions/{session_id}/stop",
        json={"status": "COMPLETED", "waveform": [0.25]},
    )
    deleted = client.delete(f"/monitoring/sessions/{session_id}")
    assert deleted.status_code == 200
    detail = client.get(f"/monitoring/sessions/{session_id}")
    assert detail.status_code == 404
