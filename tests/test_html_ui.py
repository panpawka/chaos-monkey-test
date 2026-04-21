"""Assert the HTML UI exposes the testids needed by the weird-user planner."""
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from demo_target.main import app


@pytest.mark.asyncio
async def test_home_has_required_testids() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/")
        assert r.status_code == 200
        html = r.text
        # Per-SKU add buttons
        for sku in ("A", "B", "C"):
            assert f'data-testid="add-{sku}"' in html, f"missing add-{sku} testid"
        # Currency select with all three options
        assert 'data-testid="currency"' in html
        assert ">USD<" in html
        assert ">EUR<" in html
        assert ">JPY<" in html
        # Back and checkout
        assert 'data-testid="back"' in html
        assert 'data-testid="checkout"' in html


@pytest.mark.asyncio
async def test_home_still_sets_session_cookie() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/")
        # Session cookie must still be set (used by all cart endpoints)
        set_cookie = r.headers.get("set-cookie", "")
        assert "session_id=" in set_cookie


@pytest.mark.asyncio
async def test_html_contains_fetch_wiring() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/")
        html = r.text
        # Verify JS fetch wiring is present (exact format free, but must call the endpoints)
        assert "/cart/add" in html
        assert "/cart/currency" in html
        assert "/cart/back" in html
        assert "/checkout" in html
