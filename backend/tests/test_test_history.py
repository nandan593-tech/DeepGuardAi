from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_clear_test_history():
    client.post("/testing/run", json={"type": "system"})
    cleared = client.delete("/testing/runs")
    assert cleared.status_code == 200
    runs = client.get("/testing/runs")
    assert runs.status_code == 200
    assert runs.json()["runs"] == []
