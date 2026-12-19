"""Verify AWS Lambda ASGI integration using Mangum and backend.lambda_handler.handler."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.lambda_handler import handler  # noqa: E402


class _MockLambdaContext:
    function_name = "shunya-seating-solver"
    memory_limit_in_mb = 1024
    invoked_function_arn = "arn:aws:lambda:ap-south-1:123456789012:function:shunya-seating-solver"
    aws_request_id = "test-request-id-001"


def _apigw_v2_event(
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    raw_body = json.dumps(body) if body is not None else None
    merged_headers = {"content-type": "application/json"}
    if headers:
        merged_headers.update(headers)
    return {
        "version": "2.0",
        "routeKey": f"{method} {path}",
        "rawPath": path,
        "rawQueryString": "",
        "headers": merged_headers,
        "requestContext": {
            "accountId": "123456789012",
            "apiId": "shunya-api",
            "domainName": "shunya.execute-api.ap-south-1.amazonaws.com",
            "domainPrefix": "shunya",
            "http": {
                "method": method,
                "path": path,
                "protocol": "HTTP/1.1",
                "sourceIp": "127.0.0.1",
                "userAgent": "pytest-mangum",
            },
            "requestId": "req-001",
            "routeKey": f"{method} {path}",
            "stage": "$default",
            "time": "19/Dec/2026:10:15:00 +0000",
            "timeEpoch": 1797675300000,
        },
        "body": raw_body,
        "isBase64Encoded": False,
    }


def test_mangum_health_endpoint() -> None:
    resp = handler(_apigw_v2_event("GET", "/api/health"), _MockLambdaContext())
    assert resp["statusCode"] == 200
    payload = json.loads(resp["body"])
    assert payload == {"status": "ok"}


def test_mangum_phase1_scenarios_and_compare_solve() -> None:
    scenarios_resp = handler(_apigw_v2_event("GET", "/api/phase1/scenarios"), _MockLambdaContext())
    assert scenarios_resp["statusCode"] == 200
    scenarios = json.loads(scenarios_resp["body"])["scenarios"]
    assert len(scenarios) >= 1

    problem = scenarios[0]["problem"]
    login_resp = handler(
        _apigw_v2_event(
            "POST",
            "/api/v1/auth/organisation/login",
            {"email": "org@shunya.test", "password": "12345"},
        ),
        _MockLambdaContext(),
    )
    assert login_resp["statusCode"] == 200
    tok = json.loads(login_resp["body"])["access_token"]

    compare_resp = handler(
        _apigw_v2_event(
            "POST",
            "/api/compare",
            {"problem": problem},
            headers={"authorization": f"Bearer {tok}"},
        ),
        _MockLambdaContext(),
    )
    assert compare_resp["statusCode"] == 200
    data = json.loads(compare_resp["body"])
    assert data["cpsat"]["status"] == "OPTIMAL"
    assert data["cpsat"]["feasible"] is True
    assert data["cpsat"]["hard_violations"] == []
    assert data["greedy"]["feasible"] is True
    assert data["greedy"]["hard_violations"] == []


def test_lambda_env_routes_sqlite_data_dir_to_tmp(monkeypatch) -> None:
    import importlib
    import backend.core.config as cfg_mod
    import backend.db as db_mod

    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "shunya-prod-fn")
    monkeypatch.delenv("SHUNYA_DATA_DIR", raising=False)
    try:
        importlib.reload(cfg_mod)
        importlib.reload(db_mod)
        assert cfg_mod.DATA_DIR == Path("/tmp/shunya_data")
        assert db_mod.DATA_DIR == Path("/tmp/shunya_data")
    finally:
        monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
        importlib.reload(cfg_mod)
        importlib.reload(db_mod)
