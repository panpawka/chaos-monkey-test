"""Regression test for run 43cbd9db-aba9-4977-9df9-7af6993c3e58.

Repro: goto / -> wait 300ms -> goto /dashboard
Bug:   /dashboard route missing -> 404
Fix:   add GET /dashboard endpoint
"""
import pytest
from httpx import AsyncClient, ASGITransport
from demo_target.main import app


@pytest.mark.asyncio
async def test_dashboard_route_not_404() -> None:
    """GET /dashboard must not return 404 (missing route)."""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Navigate home first (as repro does)
        await client.get("/")
        # Then navigate to dashboard — must not be 404
        r = await client.get("/dashboard")
        assert r.status_code != 404, (
            f"/dashboard returned 404 — route is missing (status={r.status_code})"
        )
