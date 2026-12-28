import contextlib
import uuid

SCHEMA = """
CREATE TABLE IF NOT EXISTS holds (
    id TEXT PRIMARY KEY,
    sku TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    expires REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'held'
);
"""


class OutOfStock(Exception):
    pass


class Expired(Exception):
    pass


class Reservations:
    def __init__(self, store, clock):
        self.db = store.db
        self.clock = clock
        self.db.executescript(SCHEMA)

    @contextlib.contextmanager
    def _write(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            yield

    def reserve(self, sku, quantity, ttl):
        if not quantity >= 1:
            raise ValueError("quantity must be at least 1")
        if not ttl > 0:
            raise ValueError("ttl must be above 0")
        hold_id = uuid.uuid4().hex
        with self._write():
            if quantity > self.available(sku):
                raise OutOfStock(sku)
            self.db.execute(
                "INSERT INTO holds (id, sku, quantity, expires) VALUES (?, ?, ?, ?)",
                (hold_id, sku, quantity, self.clock() + ttl),
            )
        return hold_id

    def available(self, sku):
        row = self.db.execute(
            "SELECT quantity - (SELECT COALESCE(SUM(quantity), 0) FROM holds "
            "WHERE holds.sku = items.sku AND status = 'held' AND expires > ?) "
            "FROM items WHERE sku = ?",
            (self.clock(), sku),
        ).fetchone()
        if row is None:
            raise KeyError(sku)
        return row[0]

    def confirm(self, id):
        with self._write():
            hold = self._hold(id)
            if hold["status"] == "confirmed":
                return
            if hold["status"] == "released":
                raise ValueError("hold was released")
            if self.clock() >= hold["expires"]:
                raise Expired(id)
            updated = self.db.execute(
                "UPDATE items SET quantity = quantity - ? WHERE sku = ? AND quantity >= ?",
                (hold["quantity"], hold["sku"], hold["quantity"]),
            )
            if not updated.rowcount:
                raise OutOfStock(hold["sku"])
            self.db.execute("UPDATE holds SET status = 'confirmed' WHERE id = ?", (id,))

    def release(self, id):
        with self._write():
            hold = self._hold(id)
            if hold["status"] == "confirmed":
                raise ValueError("hold was confirmed")
            self.db.execute(
                "UPDATE holds SET status = 'released' WHERE id = ? AND expires > ?",
                (id, self.clock()),
            )

    def _hold(self, id):
        hold = self.db.execute("SELECT * FROM holds WHERE id = ?", (id,)).fetchone()
        if hold is None:
            raise KeyError(id)
        return hold
