"""Regression: the auth middlewares must check the routed path, not request.url.

Starlette <= 1.0.0 rebuilt ``request.url`` from an unvalidated Host header, so a
request carrying ``Host: x/health?`` made ``request.url.path`` read ``/health``
while the router still dispatched the real path (GHSA-86qp-5c8j-p5mr). Any
middleware that exempted ``/health`` by looking at ``request.url.path`` could be
skipped. The middlewares now compare ``request.scope["path"]``, the value the
router itself uses, so the bypass is closed on every Starlette version.
"""
from fastapi.testclient import TestClient

from mypa.main import app as api_app
from mypa.mcp_server import app as mcp_app

POISONED_HOST = {"host": "x/health?"}


def test_api_poisoned_host_cannot_skip_auth():
    client = TestClient(api_app)
    r = client.get("/zz-not-a-route", headers=POISONED_HOST)
    assert r.status_code == 401, f"auth skipped: got {r.status_code}"


def test_mcp_poisoned_host_cannot_skip_auth():
    with TestClient(mcp_app) as client:
        r = client.get("/zz-not-a-route", headers=POISONED_HOST)
    assert r.status_code == 401, f"auth skipped: got {r.status_code}"


def test_api_health_stays_public():
    client = TestClient(api_app)
    assert client.get("/health").status_code == 200
