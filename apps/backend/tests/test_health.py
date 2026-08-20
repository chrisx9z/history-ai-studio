from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_create_and_list_project():
    r = client.post("/projects", json={"title": "Test", "topic": "Rome"})
    assert r.status_code == 200
    pid = r.json()["id"]
    r2 = client.get("/projects")
    assert any(p["id"] == pid for p in r2.json())
