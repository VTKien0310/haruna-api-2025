from fastapi.testclient import TestClient


def test_get_health_returns_ok_without_authentication(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body == {"ok": 1, "content": {"status": "ok"}}
    assert type(body["ok"]) is int
    elapsed = float(response.headers["X-Process-Time"])
    assert elapsed >= 0
