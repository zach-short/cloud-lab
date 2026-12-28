# Limit request rates

New file: `stockroom/limiter.py` with `class Limiter(rate, burst, clock)`. It is a token bucket for each key.

- `allow(key, cost=1)` returns `(allowed, retry_after)`. A new key starts with `burst` tokens. Tokens return at `rate` per second up to `burst`. An allowed call removes `cost` tokens and returns `retry_after` 0.
- A refused call removes nothing. `retry_after` is the time in seconds until the same call can succeed. A call made exactly then succeeds.
- A cost above `burst` can never succeed: return `(False, None)`. A cost not above zero raises `ValueError`. A rate or burst not above zero raises `ValueError`.
- If the clock goes back, do not add or remove tokens.
- Remove a key from memory when its bucket is full again. `len(limiter)` is the number of keys in memory. `allow` must not get slower as old keys collect: calls for new keys must also remove old full buckets.
- Safe for use from many threads.
