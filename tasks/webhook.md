# Receive signed webhooks

New file: `stockroom/webhook.py` with `class Receiver(store, secret, clock, tolerance=300)` and `receive(headers, body)`. `secret` and `body` are bytes.

- Header names are not case sensitive. `X-Signature` is `t=<unix seconds>,v1=<hex>`. The signature is HMAC SHA-256 of `<t>.<body>`. There can be more than one `v1`. One match is enough. Compare in constant time.
- Raise `Rejected` for a missing or bad signature, or when the time differs from `clock()` by more than `tolerance` in either direction. Rejected requests change nothing.
- The body is JSON: `{"id": "...", "type": "stock.adjusted", "sku": "...", "delta": -2}`. Apply `delta` to the stored quantity.
- The same event `id` is applied once, also after a restart with the same database. Return `"applied"`, `"duplicate"`, or `"ignored"` for another `type`.
- An unknown SKU, or a delta that makes the quantity negative, raises `Rejected`. The event is not recorded, so a later delivery can succeed. The change and the record of the event are saved together.
- Bad JSON or missing fields raise `Rejected`, never another error.
