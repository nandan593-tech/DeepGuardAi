from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_workspace_provider_files_exist():
    root = Path(__file__).resolve().parents[2]
    assert (root / "frontend/src/workspaceContext.tsx").is_file()
    assert "<WorkspaceProvider>" in (root / "frontend/src/main.tsx").read_text()


def test_audio_and_video_workspace_state_is_independent():
    root = Path(__file__).resolve().parents[2]
    provider = (root / "frontend/src/workspaceContext.tsx").read_text()
    assert "audioFile" in provider
    assert "videoFile" in provider
    assert "transcriptionFile" in provider
    assert "clearAudio" in provider
    assert "clearVideo" in provider
    assert "clearTranscription" in provider


def test_analysis_job_lifecycle_api():
    created = client.post(
        "/analysis/jobs",
        json={"analysis_type": "audio", "filename": "persist.wav"},
    )
    assert created.status_code == 200
    job_id = created.json()["id"]
    running = client.patch(
        f"/analysis/jobs/{job_id}",
        json={"status": "running", "progress": None},
    )
    assert running.status_code == 200
    cancelled = client.patch(
        f"/analysis/jobs/{job_id}",
        json={"status": "cancelled", "error": "Cancelled by test"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
