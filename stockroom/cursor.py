import base64
import hashlib
import hmac
import json

ORDERS = {"sku": "sku", "quantity": "quantity DESC, sku"}


class BadCursor(ValueError):
    pass


def page(store, secret, limit, after=None, sort="sku"):
    if sort not in ("sku", "quantity"):
        raise ValueError("sort must be 'sku' or 'quantity'")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be from 1 to 100")
    where, params = "", []
    if after is not None:
        quantity, sku = _decode(secret, after, sort)
        if sort == "sku":
            where, params = "WHERE sku > ?", [sku]
        else:
            where, params = "WHERE quantity < ? OR (quantity = ? AND sku > ?)", [quantity, quantity, sku]
    rows = store.db.execute(f"SELECT * FROM items {where} ORDER BY {ORDERS[sort]} LIMIT ?", (*params, limit + 1))
    items = [dict(row) for row in rows]
    if len(items) <= limit:
        return items, None
    items = items[:limit]
    return items, _encode(secret, sort, items[-1])


def _encode(secret, sort, item):
    body = _b64(json.dumps([sort, item["quantity"], item["sku"]]).encode())
    return f"{body}.{_sign(secret, body)}"


def _decode(secret, cursor, sort):
    if not isinstance(cursor, str) or not cursor.isascii():
        raise BadCursor("invalid cursor")
    body, _, signature = cursor.partition(".")
    if not hmac.compare_digest(signature.encode(), _sign(secret, body).encode()):
        raise BadCursor("invalid cursor")
    cursor_sort, quantity, sku = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    if cursor_sort != sort:
        raise BadCursor("cursor was made for another sort")
    return quantity, sku


def _sign(secret, body):
    return _b64(hmac.new(secret, body.encode(), hashlib.sha256).digest())


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()
