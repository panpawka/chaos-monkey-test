import pytest
from httpx import AsyncClient, ASGITransport
from demo_target.main import app


@pytest.mark.asyncio
async def test_bug_1_currency_change_state_crash() -> None:
    # raise_app_exceptions=False: Starlette 1.x always re-raises after sending
    # the 500 response; setting this to False makes httpx return the response
    # object instead of propagating the exception to the test.
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Exploit sequence
        r = await client.get("/")
        r = await client.post("/cart/add", json={"sku": "A"})
        r = await client.post("/cart/currency", json={"currency": "EUR"})
        r = await client.post("/cart/currency", json={"currency": "JPY"})
        r = await client.get("/cart/back")
        r = await client.post("/checkout")
        # Bug #1 triggers HTTP 500 (KeyError on prices_by_currency lookup)
        assert r.status_code >= 500


@pytest.mark.asyncio
async def test_bug_2_double_submit_crash() -> None:
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Setup cart
        await client.post("/cart/add", json={"sku": "A"})
        # First checkout — may succeed
        r1 = await client.post("/checkout")
        # Second checkout on now-empty cart — should 500 (IndexError on items[0])
        r2 = await client.post("/checkout")
        assert r2.status_code >= 500 or r2.json() == r1.json()
