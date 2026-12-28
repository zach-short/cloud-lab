import hashlib
import hmac
import json
import re

SCHEMA = "CREATE TABLE IF NOT EXISTS webhook_events (id TEXT PRIMARY KEY)"
MAX_INT = 2**63 - 1


class Rejected(Exception):
    pass


class Receiver:
    def __init__(self, store, secret, clock, tolerance=300):
        self.store = store
        self.secret = secret
        self.clock = clock
        self.tolerance = tolerance
        with store.db:
            store.db.execute(SCHEMA)

    def receive(self, headers, body):
        self._verify(headers, body)
        event = self._parse(body)
        event_id = _text(event, "id")
        if _text(event, "type") != "stock.adjusted":
            return "ignored"
        return self._apply(event_id, _text(event, "sku"), _delta(event))

    def _verify(self, headers, body):
        values = [value for name, value in headers.items() if name.lower() == "x-signature"]
        if len(values) != 1 or not isinstance(values[0], str):
            raise Rejected("missing or repeated signature header")
        times, signatures = [], []
        for part in values[0].split(","):
            key, _, value = part.strip().partition("=")
            if key == "t":
                times.append(value)
            elif key == "v1":
                signatures.append(value)
        if len(times) != 1 or not re.fullmatch(r"[0-9]{1,20}", times[0]):
            raise Rejected("bad signature timestamp")
        expected = hmac.new(self.secret, times[0].encode() + b"." + body, hashlib.sha256).hexdigest().encode()
        if not any(hmac.compare_digest(expected, s.encode("utf-8", "replace")) for s in signatures):
            raise Rejected("bad signature")
        if abs(self.clock() - int(times[0])) > self.tolerance:
            raise Rejected("timestamp outside tolerance")

    def _parse(self, body):
        try:
            event = json.loads(body.decode("utf-8"))
        except (ValueError, RecursionError) as error:
            raise Rejected("bad JSON") from error
        if not isinstance(event, dict):
            raise Rejected("body is not an object")
        return event

    def _apply(self, event_id, sku, delta):
        lowest = max(-delta, 0)
        highest = MAX_INT - max(delta, 0)
        with self.store.db as db:
            if not db.execute("INSERT OR IGNORE INTO webhook_events VALUES (?)", (event_id,)).rowcount:
                return "duplicate"
            updated = db.execute(
                "UPDATE items SET quantity = quantity + ? WHERE sku = ? AND quantity BETWEEN ? AND ?",
                (delta, sku, lowest, highest),
            )
            if not updated.rowcount:
                raise Rejected("unknown SKU or quantity out of range")
        return "applied"


def _text(event, field):
    value = event.get(field)
    if not isinstance(value, str):
        raise Rejected(f"missing or invalid {field}")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as error:
        raise Rejected(f"invalid {field}") from error
    return value


def _delta(event):
    value = event.get("delta")
    if type(value) is not int or not -MAX_INT <= value <= MAX_INT:
        raise Rejected("missing or invalid delta")
    return value
