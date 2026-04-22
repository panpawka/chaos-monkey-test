"""Regression test for run f7a656e7-fd9c-4c9e-b556-793594c046af.

Crash: KeyError on /checkout after /cart/back deleted the active currency key
from prices_by_currency, leaving the session currency (JPY) with no price entry.
"""
import pytest
from httpx import AsyncClient, ASGITransport
from demo_target.main import app, SESSIONS


@pytest.mark.asyncio
async def test_checkout_after_back_with_currency_change_no_500() -> None:
    """Reproduce: add item, switch EUR→JPY, go back, checkout → must not 500."""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.get("/")
        await client.post("/cart/add", json={"sku": "A"})
        await client.post("/cart/currency", json={"currency": "EUR"})
        await client.post("/cart/currency", json={"currency": "JPY"})
        await client.get("/cart/back")
        r = await client.post("/checkout")
        assert r.status_code == 200, (
            f"Expected 200 on /checkout after currency change + back, got {r.status_code}: {r.text}"
        )
        body = r.json()
        assert body["currency"] == "JPY"
        assert body["total"] > 0
