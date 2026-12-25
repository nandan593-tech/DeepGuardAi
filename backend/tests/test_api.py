import io
import base64
import json
import numpy as np
import soundfile as sf
import os
import tempfile
import subprocess
import imageio_ffmpeg
from fastapi.testclient import TestClient

from app.main import app
from app.api import routes as route_module
from app.services.audio_service import AudioAnalysisService


client = TestClient(app)


def wav_bytes(duration=1.0, sr=16000, tone=220.0):
    t = np.arange(int(duration * sr), dtype=np.float32) / sr
    samples = (0.1 * np.sin(2 * np.pi * tone * t)).astype(np.float32)
    buffer = io.BytesIO()
    sf.write(buffer, samples, sr, format="WAV")
    return buffer.getvalue()


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_model_readiness():
    response = client.get("/model/readiness")
    assert response.status_code == 200
    assert response.json()["status"] in {"READY", "MODEL_UNAVAILABLE"}


def test_silent_audio():
    data = wav_bytes(duration=1.0, tone=0.0)
    response = client.post(
        "/analyze/audio",
        files={"file": ("silent.wav", data, "audio/wav")},
    )
    assert response.status_code in {200, 503}
    if response.status_code == 200:
        body = response.json()
        assert body["assessment"] == "INCONCLUSIVE"
        assert body["actual_model_score"] is None
        assert body["evidence_summary"]["window_count"] == 0


def test_invalid_file():
    response = client.post(
        "/analyze/audio",
        files={"file": ("bad.wav", b"not an audio file", "audio/wav")},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] in {
        "INVALID_AUDIO",
        "UNSUPPORTED_OR_CORRUPT_AUDIO",
        "EMPTY_FILE",
    }


def test_empty_file():
    response = client.post(
        "/analyze/audio",
        files={"file": ("empty.wav", b"", "audio/wav")},
    )
    assert response.status_code == 400


def test_unsupported_type():
    response = client.post(
        "/analyze/audio",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] in {
        "INVALID_AUDIO",
        "UNSUPPORTED_OR_CORRUPT_AUDIO",
        "EMPTY_FILE",
    }


def test_valid_format_with_wrong_mime():
    data = wav_bytes(duration=1.0)
    response = client.post(
        "/analyze/audio",
        files={"file": ("content.bin", data, "application/octet-stream")},
    )
    assert response.status_code in {200, 503}
    if response.status_code == 200:
        assert "assessment" in response.json()


def test_ffmpeg_converts_mp3_to_inference_input():
    wav = wav_bytes(duration=1.0)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    with tempfile.TemporaryDirectory() as tmp:
        source = os.path.join(tmp, "source.wav")
        mp3 = os.path.join(tmp, "source.mp3")
        with open(source, "wb") as handle:
            handle.write(wav)
        result = subprocess.run(
            [ffmpeg, "-v", "error", "-y", "-i", source,
             "-ac", "1", "-ar", "16000", "-codec:a", "libmp3lame", mp3],
            capture_output=True,
        )
        assert result.returncode == 0
        with open(mp3, "rb") as handle:
            data = handle.read()
    response = client.post(
        "/analyze/audio",
        files={"file": ("sample.mp3", data, "text/plain")},
    )
    assert response.status_code in {200, 503}
    if response.status_code == 200:
        assert "assessment" in response.json()


def test_websocket_connection():
    with client.websocket_connect("/ws/analyze") as websocket:
        websocket.send_bytes(wav_bytes(duration=0.5))
        result = websocket.receive_json()
        assert "assessment" in result or "error" in result


def test_websocket_pcm_uses_upload_resampler(monkeypatch):
    sr = 44100
    wav = wav_bytes(duration=3.0, sr=sr)
    service = AudioAnalysisService()
    expected, _ = service.decode_audio(wav)
    actual = {}

    def capture_analysis(data):
        actual["audio"], actual["sample_rate"] = service.decode_audio(data)
        return {
            "assessment": "INCONCLUSIVE",
            "actual_model_score": None,
            "audio_quality": {"usable_for_inference": False},
            "evidence_summary": {},
        }

    monkeypatch.setattr(route_module.audio_service, "analyze", capture_analysis)
    samples, _ = sf.read(io.BytesIO(wav), dtype="float32")
    pcm = (samples * 32767).astype("<i2")
    envelope = {
        "type": "pcm",
        "sequence": 1,
        "sampleRate": sr,
        "data": base64.b64encode(pcm.tobytes()).decode(),
    }

    with client.websocket_connect("/ws/analyze") as websocket:
        websocket.send_text(json.dumps(envelope))
        result = websocket.receive_json()

    assert result["assessment"] == "INCONCLUSIVE"
    assert actual["sample_rate"] == 16000
    assert np.allclose(actual["audio"], expected, atol=2 / 32768)
