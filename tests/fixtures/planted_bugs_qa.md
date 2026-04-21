# Planted bugs — QA mode

Private to chaos-monkey-demo. Do NOT reference from the Chaos Monkey public README
or from any agent prompt. The weird-user planner must discover these bugs without
reading this file.

## Bug #1 — currency-change state bug

**Route:** `POST /checkout` (triggered via upstream cart currency changes).

**Exploit sequence:**
```
GET  /
POST /cart/add     {sku: "A"}
POST /cart/currency {currency: "EUR"}
POST /cart/currency {currency: "JPY"}
GET  /cart/back
POST /checkout
```

**Root cause:** In `cart_add`, each cart item is created with `prices_by_currency`
containing only the key for the currency active at add-time (e.g., `{"USD": 10.0}`).
In `cart_currency`, when the currency is changed, the new currency key is added to
each item's `prices_by_currency` dict but the old key is NOT removed — this is
intentional design for the bug. In `cart_back`, the naive "undo" deletes the
**current** currency key from each item's `prices_by_currency` via `.pop(cur, None)`,
but does NOT revert `s["currency"]`. After the sequence EUR→JPY→back, `s["currency"]`
remains `"JPY"` but the `"JPY"` key has been popped from every item's
`prices_by_currency` dict. In `checkout`, the line
`total = sum(item["prices_by_currency"][cur] for item in items)` raises `KeyError: 'JPY'`.

**Expected failure:** HTTP 500 + traceback containing `KeyError: 'JPY'` at
`demo_target/main.py` in the `checkout` function (the `sum(...)` line).

**Repro determinism:** deterministic (no timing).

## Bug #2 — double-submit idempotency bug

**Route:** `POST /checkout` (on second submission).

**Exploit sequence:**
```
POST /checkout (session S)
POST /checkout (same session S, within ~500ms)
```

**Root cause:** `checkout` does not check for an idempotency key or a recently-submitted
cart cache. On the first call, it computes the total, records the order, and clears the
cart (`s["items"] = []`). On the second call, `items` is empty, `total = sum(...) = 0.0`
succeeds, but then `first_item = items[0]` raises `IndexError: list index out of range`
(line immediately after the sum) because the cart is now empty. No global try/except
catches this, so FastAPI returns HTTP 500 with a full traceback.

**Expected failure:** HTTP 500 on second request with `IndexError: list index out of range`
at `demo_target/main.py` in the `checkout` function.

**Repro determinism:** deterministic (server state change between calls is the trigger).
