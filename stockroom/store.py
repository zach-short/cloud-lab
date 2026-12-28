import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity >= 0),
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0)
);
"""


class Store:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def put(self, sku, name, quantity, price_cents):
        with self.db:
            self.db.execute(
                "INSERT INTO items VALUES (?, ?, ?, ?) ON CONFLICT(sku) DO UPDATE SET "
                "name = excluded.name, quantity = excluded.quantity, price_cents = excluded.price_cents",
                (sku, name, quantity, price_cents),
            )

    def get(self, sku):
        row = self.db.execute("SELECT * FROM items WHERE sku = ?", (sku,)).fetchone()
        return dict(row) if row else None

    def all(self):
        return [dict(row) for row in self.db.execute("SELECT * FROM items ORDER BY sku")]
