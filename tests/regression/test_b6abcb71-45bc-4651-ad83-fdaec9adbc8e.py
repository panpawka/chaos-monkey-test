"""Regression test for chaos-monkey run b6abcb71-45bc-4651-ad83-fdaec9adbc8e.

Repro: add item (USD), switch currency to EUR, call /cart/back, then /checkout.
/cart/back was popping the current-currency key from prices_by_currency, so
/checkout raised KeyError: 'EUR'.
"""
import pytest
import httpx
from demo_target.main import app, SESSIONS


@pytest.mark.anyio
async def test_checkout_after_currency_change_and_back():
    """Checkout must succeed (not 500) after: add → set EUR → back → checkout."""
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        # 1. Add item A (default currency USD)
        r = await client.post("/cart/add", json={"sku": "A"})
        assert r.status_code == 200
        session_cookie = r.cookies.get("session_id")
        assert session_cookie

        cookies = {"session_id": session_cookie}

        # 2. Switch currency to EUR
        r = await client.post("/cart/currency", json={"currency": "EUR"}, cookies=cookies)
        assert r.status_code == 200

        # 3. Call /cart/back (this was the bug trigger: popped EUR from prices_by_currency)
        r = await client.get("/cart/back", cookies=cookies)
        assert r.status_code == 200

        # 4. Checkout — must NOT return 500
        r = await client.post("/checkout", cookies=cookies)
        assert r.status_code == 200, f"Expected 200 but got {r.status_code}: {r.text}"
        body = r.json()
        assert body["currency"] == "EUR"
        assert body["total"] > 0
