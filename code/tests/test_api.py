"""Pruebas de la API HTTP con TestClient."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health() -> None:
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert set(body) == {"status", "version", "uptime_seconds", "evaluations"}


def test_evaluate_ok() -> None:
    res = client.post("/api/v1/evaluate", json={"expression": "(12+8)*3/2", "angle": "deg"})
    assert res.status_code == 200
    body = res.json()
    assert body["result"] == 30
    assert body["result_text"] == "30"
    assert body["angle"] == "deg"


def test_evaluate_radians() -> None:
    res = client.post("/api/v1/evaluate", json={"expression": "sin(pi/2)", "angle": "rad"})
    assert res.status_code == 200
    assert abs(res.json()["result"] - 1) < 1e-9


def test_evaluate_error_shape() -> None:
    res = client.post("/api/v1/evaluate", json={"expression": "1/0"})
    assert res.status_code == 400
    detail = res.json()["detail"]
    assert detail["code"] == "division_by_zero"
    assert "cero" in detail["message"]


def test_evaluate_rejects_code() -> None:
    res = client.post(
        "/api/v1/evaluate",
        json={"expression": "__import__('os').system('id')"},
    )
    assert res.status_code == 400


def test_validation_empty_expression() -> None:
    res = client.post("/api/v1/evaluate", json={"expression": ""})
    assert res.status_code == 422


def test_history_roundtrip() -> None:
    client.delete("/api/v1/history")
    client.post("/api/v1/evaluate", json={"expression": "2+2"})
    client.post("/api/v1/evaluate", json={"expression": "3*3"})

    res = client.get("/api/v1/history?limit=5")
    assert res.status_code == 200
    items = res.json()
    assert [item["expression"] for item in items[:2]] == ["3*3", "2+2"]

    assert client.delete("/api/v1/history").json()["cleared"] is True
    assert client.get("/api/v1/history").json() == []


def test_index_serves_ui() -> None:
    res = client.get("/")
    assert res.status_code == 200
    assert "CalcVibe" in res.text


def test_static_assets() -> None:
    for path in ("/static/styles.css", "/static/app.js"):
        res = client.get(path)
        assert res.status_code == 200
        assert len(res.text) > 1000


def test_docs_available() -> None:
    assert client.get("/api/docs").status_code == 200
    assert client.get("/api/openapi.json").status_code == 200


def test_unknown_api_route_json() -> None:
    res = client.get("/api/v1/nope")
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "not_found"
