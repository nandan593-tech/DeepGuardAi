from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.main import app


client = TestClient(app)


@pytest.fixture
def isolated_database(monkeypatch, tmp_path: Path):
    database = routes.database
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    monkeypatch.setattr(database, "path", data_dir / "deepguard.sqlite3")
    database.init_db()
    return database


def table_count(database, table: str) -> int:
    with database.connect() as con:
        return con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_clear_history_removes_records_sessions_events_and_retained_media(isolated_database):
    database = isolated_database
    media_dir = database.path.parent / "media"
    media_dir.mkdir()
    audio_path = media_dir / "audio.wav"
    video_path = media_dir / "video.mp4"
    monitoring_path = media_dir / "monitoring.webm"
    for path in (audio_path, video_path, monitoring_path):
        path.write_bytes(b"isolated test media")

    database.save_analysis(
        "audio", "isolated audio", {"assessment": "GENUINE"},
        media_name=audio_path.name, media_path=str(audio_path),
    )
    database.save_analysis(
        "video", "isolated video", {"assessment": "SUSPICIOUS"},
        media_name=video_path.name, media_path=str(video_path),
    )
    session = database.start_session("isolated test", True)
    session_id = session["session_id"]
    database.save_event(session_id, {"assessment": "INCONCLUSIVE"})
    database.stop_session(session_id, {"waveform": [0.1, 0.2]})
    with database.connect() as con:
        con.execute(
            "UPDATE monitoring_sessions SET media_path=?,media_name=? WHERE id=?",
            (str(monitoring_path), monitoring_path.name, session_id),
        )
        con.execute(
            "INSERT INTO privacy_settings "
            "(id,privacy_mode,retain_media,retention_days,updated_at) VALUES (1,1,0,7,'test')"
        )
    database.save_test_run("preserved", [{"status": "PASSED"}])
    database.save_evaluation_run({"status": "NOT_EVALUATED"}, [])
    job = database.create_job("audio", "preserved.wav")

    assert table_count(database, "analysis_records") == 2
    assert table_count(database, "monitoring_sessions") == 1
    assert table_count(database, "monitoring_events") == 1

    response = client.delete("/history")

    assert response.status_code == 200
    result = response.json()
    assert result["deleted"] == 3
    assert result["deleted_counts"] == {
        "analysis_records": 2,
        "monitoring_sessions": 1,
        "monitoring_events": 1,
        "media_cleanup_errors": [],
    }
    assert client.get("/history").json()["records"] == []
    assert client.get("/monitoring/sessions").json()["sessions"] == []
    assert client.get("/dashboard/stats").json()["total_analyses"] == 0
    assert not audio_path.exists()
    assert not video_path.exists()
    assert not monitoring_path.exists()

    assert table_count(database, "analysis_records") == 0
    assert table_count(database, "monitoring_sessions") == 0
    assert table_count(database, "monitoring_events") == 0
    assert table_count(database, "privacy_settings") == 1
    assert table_count(database, "test_runs") == 1
    assert table_count(database, "evaluation_runs") == 1
    assert database.get_job(job["id"]) is not None


def test_clear_history_refuses_to_delete_media_outside_managed_directory(
    isolated_database, tmp_path: Path,
):
    outside_media = tmp_path / "outside.wav"
    outside_media.write_bytes(b"preserve")
    isolated_database.save_analysis(
        "audio", "outside path", {"assessment": "INCONCLUSIVE"},
        media_name=outside_media.name, media_path=str(outside_media),
    )

    response = client.delete("/history")

    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "HISTORY_CLEAR_FAILED"
    assert table_count(isolated_database, "analysis_records") == 1
    assert outside_media.read_bytes() == b"preserve"
