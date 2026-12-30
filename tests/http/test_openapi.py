import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import create_app
from app.core.config import settings
from app.core.response import apply_global_response_interface


def _contains_boolean_type(node: object) -> bool:
    if isinstance(node, dict):
        return node.get("type") == "boolean" or any(
            _contains_boolean_type(value) for value in node.values()
        )
    if isinstance(node, list):
        return any(_contains_boolean_type(item) for item in node)
    return False


def test_openapi_is_served_without_response_envelope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "APP_ENABLE_DOCS", True)
    app = create_app()
    with TestClient(app) as client:
        response = client.get("/openapi.json")

        assert response.status_code == 200
        schema = response.json()
        assert schema["openapi"] == app.openapi_version
        assert "info" in schema
        assert schema["paths"]
        assert "ok" not in schema
        assert "content" not in schema
        assert client.get("/docs").status_code == 200
        assert client.get("/redoc").status_code == 200


def test_openapi_documents_integer_envelope_flags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "APP_ENABLE_DOCS", True)
    schema = create_app().openapi()

    health_response = schema["paths"]["/health"]["get"]["responses"]["200"]
    health_schema = health_response["content"]["application/json"]["schema"]
    assert health_schema["properties"]["ok"] == {"type": "integer", "const": 1}

    forecast_error = schema["paths"]["/api/pto/banks/current/forecast"]["get"][
        "responses"
    ]["401"]
    error_schema = forecast_error["content"]["application/json"]["schema"]
    assert error_schema["properties"]["ok"] == {"type": "integer", "const": 0}

    forecast_response = schema["paths"]["/api/pto/banks/current/forecast"]["get"][
        "responses"
    ]["200"]
    forecast_schema = forecast_response["content"]["application/json"]["schema"]
    forecast_schema = forecast_schema["properties"]["content"]
    if "$ref" in forecast_schema:
        schema_name = forecast_schema["$ref"].rsplit("/", 1)[-1]
        forecast_schema = schema["components"]["schemas"][schema_name]
    forecast_properties = forecast_schema["properties"]
    for flag in ("on_track", "budget_exhausted"):
        assert forecast_properties[flag]["type"] == "integer"
        assert forecast_properties[flag]["enum"] == [0, 1]

    savings_response = schema["paths"]["/api/pto/banks/current/savings-forecast"][
        "post"
    ]["responses"]["200"]
    savings_schema = savings_response["content"]["application/json"]["schema"]
    savings_schema = savings_schema["properties"]["content"]
    if "$ref" in savings_schema:
        schema_name = savings_schema["$ref"].rsplit("/", 1)[-1]
        savings_schema = schema["components"]["schemas"][schema_name]
    savings_properties = savings_schema["properties"]
    for flag in ("on_track", "target_reachable", "budget_exhausted"):
        assert savings_properties[flag]["type"] == "integer"
        assert savings_properties[flag]["enum"] == [0, 1]
    assert savings_properties["target_balance"]["type"] == "integer"

    savings_request = schema["paths"]["/api/pto/banks/current/savings-forecast"][
        "post"
    ]["requestBody"]["content"]["application/json"]["schema"]
    if "$ref" in savings_request:
        schema_name = savings_request["$ref"].rsplit("/", 1)[-1]
        savings_request = schema["components"]["schemas"][schema_name]
    request_target = savings_request["properties"]["target_balance"]
    assert request_target["type"] == "integer"
    assert request_target["minimum"] == 0

    assert not _contains_boolean_type(schema)


def test_configured_openapi_url_is_served_without_response_envelope() -> None:
    app = FastAPI(openapi_url="/schema.json")
    apply_global_response_interface(app)
    with TestClient(app) as client:
        response = client.get("/schema.json")

    assert response.status_code == 200
    assert response.json()["openapi"] == app.openapi_version
    assert "ok" not in response.json()


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_documentation_routes_are_disabled(
    monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    monkeypatch.setattr(settings, "APP_ENABLE_DOCS", False)
    with TestClient(create_app()) as client:
        response = client.get(path)

    assert response.status_code == 404
    body = response.json()
    assert body["ok"] == 0
    assert type(body["ok"]) is int
