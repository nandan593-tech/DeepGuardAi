from pathlib import Path

from app.services.database_service import DatabaseService


def test_database_service_initializes_the_configured_path(tmp_path: Path):
    database_path = tmp_path / "isolated" / "deepguard.sqlite3"

    database = DatabaseService(database_path)

    assert database.path == database_path
    with database.connect() as connection:
        assert connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='analysis_records'"
        ).fetchone()
