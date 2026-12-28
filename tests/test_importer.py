import unittest

from stockroom.importer import ImportFailed, import_csv
from stockroom.store import Store

HEADER = "sku,name,quantity,price\n"


def item(sku, name, quantity, price_cents):
    return {"sku": sku, "name": name, "quantity": quantity, "price_cents": price_cents}


class ImporterTest(unittest.TestCase):
    def setUp(self):
        self.store = Store()

    def errors(self, text):
        with self.assertRaises(ImportFailed) as caught:
            import_csv(self.store, text)
        self.assertEqual(self.store.all(), [])
        return caught.exception.errors

    def test_columns_in_any_order_and_case_with_extras_ignored(self):
        import_csv(self.store, "PRICE,Extra,Quantity,NAME,Sku\n1,x,2,Crate,A1\n")
        self.assertEqual(self.store.all(), [item("A1", "Crate", 2, 100)])

    def test_missing_column_is_named(self):
        for column in ("sku", "name", "quantity", "price"):
            header = ",".join(c for c in ("sku", "name", "quantity", "price") if c != column)
            with self.assertRaisesRegex(ValueError, column) as caught:
                import_csv(self.store, header + "\n")
            self.assertNotIsInstance(caught.exception, ImportFailed)

    def test_empty_text_is_a_missing_column(self):
        with self.assertRaisesRegex(ValueError, "sku"):
            import_csv(self.store, "")

    def test_byte_order_mark(self):
        self.assertEqual(import_csv(self.store, "\ufeff" + HEADER + "A1,Crate,1,1\n"), 1)

    def test_prices_are_exact_cents(self):
        for text, cents in (("12.5", 1250), ("12.50", 1250), ("0.29", 29), (".5", 50), ("7", 700),
                            ("90071992547409.93", 9007199254740993)):
            import_csv(self.store, HEADER + f"A1,Crate,1,{text}\n")
            self.assertEqual(self.store.get("A1")["price_cents"], cents, text)

    def test_bad_prices(self):
        for text in ("1.234", "1.500", "-1", "abc", "", ".", "1e3", "nan", "99999999999999999999"):
            self.assertEqual([line for line, _ in self.errors(HEADER + f"A1,Crate,1,{text}\n")], [2], text)

    def test_bad_quantities(self):
        for text in ("-1", "1.5", "abc", "", "99999999999999999999"):
            self.assertEqual([line for line, _ in self.errors(HEADER + f"A1,Crate,{text},1\n")], [2], text)

    def test_sku_and_name_are_trimmed(self):
        import_csv(self.store, HEADER + "  A1 ,  Big crate  ,1,1\n")
        self.assertEqual(self.store.all(), [item("A1", "Big crate", 1, 100)])

    def test_empty_sku(self):
        self.assertEqual([line for line, _ in self.errors(HEADER + "  ,Crate,1,1\n")], [2])

    def test_short_row(self):
        self.assertEqual([line for line, _ in self.errors(HEADER + "A1,Crate\n")], [2])

    def test_duplicates_add_quantities_and_last_name_and_price_win(self):
        count = import_csv(self.store, HEADER + "A1,Old,2,1\nB2,Box,1,1\n A1 ,New,3,2\n")
        self.assertEqual(count, 2)
        self.assertEqual(self.store.get("A1"), item("A1", "New", 5, 200))

    def test_summed_quantity_too_large(self):
        row = f"A1,Crate,{2**63 - 1},1\n"
        self.assertEqual([line for line, _ in self.errors(HEADER + row + row)], [3])

    def test_any_error_changes_nothing_and_lists_all_in_order(self):
        self.store.put("A1", "Kept", 1, 1)
        with self.assertRaises(ImportFailed) as caught:
            import_csv(self.store, HEADER + "A1,New,9,9\n,x,1,1\nB2,Box,1,1\nC3,Can,1,bad\n")
        self.assertIsInstance(caught.exception, ValueError)
        self.assertEqual([line for line, _ in caught.exception.errors], [3, 5])
        self.assertEqual(self.store.all(), [item("A1", "Kept", 1, 1)])

    def test_line_is_where_the_row_starts(self):
        text = HEADER + 'A1,"two\nlines",1,1\n\nB2,"also\ntwo",x,1\n,z,1,1\n'
        self.assertEqual([line for line, _ in self.errors(text)], [5, 7])

    def test_unterminated_quote(self):
        self.assertEqual([line for line, _ in self.errors(HEADER + 'A1,Crate,1,1\nB2,"open,1,1\n')], [3])

    def test_blank_lines_are_skipped(self):
        self.assertEqual(import_csv(self.store, HEADER + "\n   \r\nA1,Crate,1,1\n\n"), 1)
