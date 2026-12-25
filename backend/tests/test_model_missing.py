from types import SimpleNamespace

from app.services import audio_service
from app.services.audio_service import AudioAnalysisService


def test_missing_model_readiness(monkeypatch, tmp_path):
    monkeypatch.setattr(
        audio_service,
        "settings",
        SimpleNamespace(model_path=tmp_path / "missing"),
    )
    service = AudioAnalysisService()
    result = service.readiness()
    assert result["status"] == "MODEL_UNAVAILABLE"
    assert "not found" in result["message"].lower()