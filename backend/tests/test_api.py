import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from app.main import app


def test_health_endpoint():
    client = TestClient(app)
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert "rtmp_input_url" in data


def test_start_and_stop_session():
    client = TestClient(app)
    response = client.post("/api/sessions", json={"scenario": "support"})
    assert response.status_code == 200
    sid = response.json()["session_id"]
    stop = client.post(f"/api/sessions/{sid}/stop")
    assert stop.status_code == 200
    assert stop.json()["ok"] is True
