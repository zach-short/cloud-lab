# Page through items

New file: `stockroom/cursor.py` with `page(store, secret, limit, after=None, sort="sku")`.

- Return `(items, next_cursor)`. `next_cursor` is `None` when no items remain, also when the last page is full.
- `sort` is `"sku"` or `"quantity"`. Sorting by quantity is descending, with SKU ascending for equal quantities. Another value raises `ValueError`.
- `limit` is 1 to 100. Another value raises `ValueError`.
- `after` is a cursor from an earlier call. A page starts after the last item of the earlier page, also when that item was deleted. No item is repeated or skipped when other items do not change.
- The cursor is URL safe text and is signed with HMAC SHA-256 and `secret` (bytes). A changed cursor, a cursor made with another secret or a cursor made for another sort raises `BadCursor`, a `ValueError`. Compare signatures in constant time.
