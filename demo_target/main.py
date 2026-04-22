"""Demo target FastAPI app — 2 planted bugs for Chaos Monkey weird-user exploration."""
from __future__ import annotations

import logging
import uuid
from contextvars import ContextVar
from typing import Any

from fastapi import Cookie, FastAPI, Response
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

# ---------------------------------------------------------------------------
# Logging — filter ensures request_id is always present on every log record
# ---------------------------------------------------------------------------
class _RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = "-"  # type: ignore[attr-defined]
        return True


_handler = logging.StreamHandler()
_handler.addFilter(_RequestIdFilter())
_handler.setFormatter(
    logging.Formatter("%(asctime)s %(levelname)s req=%(request_id)s %(message)s")
)
logging.root.setLevel(logging.DEBUG)
logging.root.handlers = [_handler]
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Catalogue & in-memory session store
# ---------------------------------------------------------------------------
CATALOGUE: dict[str, dict[str, Any]] = {
    "A": {"name": "Widget A", "prices": {"USD": 10.00, "EUR": 9.20, "JPY": 1550.0}},
    "B": {"name": "Widget B", "prices": {"USD": 25.00, "EUR": 22.95, "JPY": 3800.0}},
    "C": {"name": "Widget C", "prices": {"USD": 5.00, "EUR": 4.60, "JPY": 750.0}},
}
SESSIONS: dict[str, dict[str, Any]] = {}

_req_id: ContextVar[str] = ContextVar("request_id", default="-")


def _session(session_id: str | None) -> tuple[str, dict[str, Any]]:
    if not session_id or session_id not in SESSIONS:
        session_id = str(uuid.uuid4())
        SESSIONS[session_id] = {"items": [], "currency": "USD", "orders": []}
    return session_id, SESSIONS[session_id]


def _log(level: str, msg: str) -> None:
    getattr(logger, level)(msg, extra={"request_id": _req_id.get()})


# ---------------------------------------------------------------------------
# Pure-ASGI request-ID middleware — sits outside BaseHTTPMiddleware so that
# unhandled endpoint exceptions still propagate to ServerErrorMiddleware (→ 500)
# rather than blowing through a BaseHTTPMiddleware call_next re-raise.
# ---------------------------------------------------------------------------
class RequestIdMiddleware:
    """Inject X-Request-ID header on every response and propagate to ContextVar."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        rid = str(uuid.uuid4())
        _req_id.set(rid)

        async def send_with_rid(message: Any) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", rid.encode()))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_rid)


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(title="chaos-monkey-demo")
app.add_middleware(RequestIdMiddleware)  # outermost middleware


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
async def home(session_id: str | None = Cookie(default=None)) -> HTMLResponse:
    sid, _ = _session(session_id)
    _log("info", f"GET / sid={sid}")
    items_html = "".join(
        f'<li>{sku}: {info["name"]} ${info["prices"]["USD"]:.2f}'
        f' <button data-testid="add-{sku}" onclick="addItem(\'{sku}\')">'
        f"Add {info['name']}</button></li>"
        for sku, info in CATALOGUE.items()
    )
    html = f"""<html><body>
<h1>Shop</h1>
<ul>{items_html}</ul>
<div>
  <label>Currency:
    <select data-testid="currency" onchange="setCurrency(this.value)">
      <option>USD</option>
      <option>EUR</option>
      <option>JPY</option>
    </select>
  </label>
</div>
<div data-testid="cart"></div>
<button data-testid="back" onclick="goBack()">Back</button>
<button data-testid="checkout" onclick="doCheckout()">Checkout</button>
<script>
async function addItem(sku) {{
  const r = await fetch('/cart/add', {{method:'POST', credentials:'include',
    headers:{{'Content-Type':'application/json'}},
    body: JSON.stringify({{sku}})}});
  console.log('add', r.status, await r.text());
}}
async function setCurrency(currency) {{
  const r = await fetch('/cart/currency', {{method:'POST', credentials:'include',
    headers:{{'Content-Type':'application/json'}},
    body: JSON.stringify({{currency}})}});
  console.log('currency', r.status, await r.text());
}}
async function goBack() {{
  const r = await fetch('/cart/back', {{credentials:'include'}});
  console.log('back', r.status, await r.text());
}}
async function doCheckout() {{
  const r = await fetch('/checkout', {{method:'POST', credentials:'include'}});
  console.log('checkout', r.status, await r.text());
}}
</script>
</body></html>"""
    resp = HTMLResponse(html)
    resp.set_cookie("session_id", sid)
    return resp


@app.post("/cart/add")
async def cart_add(
    payload: dict[str, Any],
    response: Response,
    session_id: str | None = Cookie(default=None),
) -> dict[str, Any]:
    sid, s = _session(session_id)
    sku = payload.get("sku", "")
    if sku not in CATALOGUE:
        return JSONResponse({"error": "unknown sku"}, status_code=400)
    cur = s["currency"]
    # BUG #1 seed: prices_by_currency only has the at-add-time currency key
    s["items"].append({
        "sku": sku,
        "name": CATALOGUE[sku]["name"],
        "prices_by_currency": {cur: CATALOGUE[sku]["prices"][cur]},
    })
    _log("info", f"cart_add sku={sku} sid={sid}")
    response.set_cookie("session_id", sid)
    return {"cart": s["items"], "currency": cur}


@app.post("/cart/currency")
async def cart_currency(
    payload: dict[str, Any],
    response: Response,
    session_id: str | None = Cookie(default=None),
) -> dict[str, Any]:
    sid, s = _session(session_id)
    new_cur = payload.get("currency", "USD")
    if new_cur not in ("USD", "EUR", "JPY"):
        return JSONResponse({"error": "unsupported currency"}, status_code=400)
    for item in s["items"]:
        # Adds new currency key; BUG #1: old key intentionally NOT removed
        item["prices_by_currency"][new_cur] = CATALOGUE[item["sku"]]["prices"][new_cur]
    s["currency"] = new_cur
    _log("info", f"cart_currency ->{new_cur} sid={sid}")
    response.set_cookie("session_id", sid)
    return {"currency": new_cur, "cart": s["items"]}


@app.get("/cart/back")
async def cart_back(
    response: Response,
    session_id: str | None = Cookie(default=None),
) -> dict[str, Any]:
    sid, s = _session(session_id)
    cur = s["currency"]
    # BUG #1 trigger: removes current-currency key; s["currency"] left unchanged
    for item in s["items"]:
        item["prices_by_currency"].pop(cur, None)
    _log("info", f"cart_back cur={cur} sid={sid}")
    response.set_cookie("session_id", sid)
    return {"status": "back", "currency": cur}


@app.post("/checkout")
async def checkout(
    response: Response,
    session_id: str | None = Cookie(default=None),
) -> dict[str, Any]:
    sid, s = _session(session_id)
    cur = s["currency"]
    items = s["items"]
    # BUG #1: KeyError if /cart/back deleted the current-currency key
    total = sum(item["prices_by_currency"][cur] for item in items)
    # BUG #2: IndexError on second checkout — cart is empty after first call
    first_item = items[0]
    order = {
        "order_id": str(uuid.uuid4()),
        "currency": cur,
        "items": list(items),
        "subtotal": round(total, 2),
        "tax": round(total * 0.1, 2),
        "total": round(total * 1.1, 2),
        "reference_sku": first_item["sku"],
    }
    s["orders"].append(order)
    s["items"] = []  # clear cart — makes double-submit hit empty-cart path
    _log("info", f"checkout order={order['order_id']} total={order['total']} sid={sid}")
    response.set_cookie("session_id", sid)
    return order


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(session_id: str | None = Cookie(default=None)) -> HTMLResponse:
    sid, s = _session(session_id)
    _log("info", f"GET /dashboard sid={sid}")
    order_count = len(s.get("orders", []))
    cart_count = len(s.get("items", []))
    html = f"""<html><body>
<h1>Dashboard</h1>
<p>Cart items: {cart_count}</p>
<p>Orders placed: {order_count}</p>
<a href="/">Back to shop</a>
</body></html>"""
    resp = HTMLResponse(html)
    resp.set_cookie("session_id", sid)
    return resp


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}
