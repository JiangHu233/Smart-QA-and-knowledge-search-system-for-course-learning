from __future__ import annotations


def test_health_contract(client) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["database"] == "ok"
    assert body["checks"]["fts5"] == "ok"
    assert body["checks"]["worker"] in ("disabled", "running")
