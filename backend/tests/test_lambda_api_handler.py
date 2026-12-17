"""B4: the API Lambda handler serves HTTP API v2 events and imports no ingestion code."""

import json
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
IMPORT_BUDGET_S = 4.0  # generous: CI machines vary; the real numbers are in work/backend/04


def _event(path: str) -> dict:
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": path,
        "rawQueryString": "",
        "headers": {"host": "example.execute-api.us-east-2.amazonaws.com"},
        "requestContext": {
            "accountId": "123456789012",
            "apiId": "api",
            "domainName": "example.execute-api.us-east-2.amazonaws.com",
            "http": {"method": "GET", "path": path, "protocol": "HTTP/1.1",
                     "sourceIp": "127.0.0.1", "userAgent": "pytest"},
            "requestId": "r1",
            "stage": "$default",
            "time": "01/Jan/2026:00:00:00 +0000",
            "timeEpoch": 1767225600000,
        },
        "isBase64Encoded": False,
    }


def test_handler_serves_health():
    sys.path.insert(0, str(BACKEND))
    try:
        from lambdas.api_handler import handler
    finally:
        sys.path.remove(str(BACKEND))
    response = handler(_event("/api/v1/health"), None)
    assert response["statusCode"] == 200
    assert json.loads(response["body"])["status"] == "ok"


def _import_probe() -> tuple[float, list[str]]:
    code = (
        "import sys, time; sys.path[:0] = ['src', '.']; t = time.perf_counter();"
        "import lambdas.api_handler;"
        "bad = [m for m in ('pymupdf', 'bs4', 'lxml', 'responsible_rag.ingest.loaders', 'responsible_rag.ingest.worker') if m in sys.modules];"
        "print(json.dumps([time.perf_counter() - t, bad]))"
    ).replace("import sys, time;", "import sys, time, json;")
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, check=True)
    return tuple(json.loads(out.stdout.strip().splitlines()[-1]))


def test_api_import_time_budget():
    seconds, _ = _import_probe()
    assert seconds < IMPORT_BUDGET_S


def test_api_does_not_import_ingestion_libraries():
    _, bad = _import_probe()
    assert bad == [], f"api handler imported ingestion modules: {bad}"
