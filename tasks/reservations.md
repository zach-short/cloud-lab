# Reserve stock

New file: `stockroom/reservations.py` with `class Reservations(store, clock)`. `clock()` returns the time in seconds as a number.

- `reserve(sku, quantity, ttl)` returns an id string and holds the quantity until `clock() + ttl`. Raise `KeyError` for an unknown SKU, `ValueError` for a quantity below 1 or a ttl not above 0, and `OutOfStock` if the available quantity is too low.
- `available(sku)` is the stored quantity minus active holds. A hold is not active when the clock reaches its expiry time.
- `confirm(id)` reduces the stored quantity by the held amount. A second `confirm` of the same id does nothing and raises no error. Raise `Expired` if the hold has expired. Raise `KeyError` for an unknown id.
- `release(id)` ends a hold. A second release does nothing. Releasing a confirmed hold raises `ValueError`.
- Holds live in the store's database. A second `Reservations` object on the same store sees them.
- Two objects on the same database file must never reserve more than the stock, also when they run in different threads with their own `Store`.
