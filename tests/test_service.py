import os
import tempfile
import unittest
from datetime import date, datetime

from stocktracker.db import connect
from stocktracker.service import (DuplicateSku, InsufficientStock, ProductNotFound,
                                  StockError, StockService, vat_on)


class StockServiceTests(unittest.TestCase):
    def setUp(self):
        self.service = StockService(connect(":memory:"))
        self.service.add_product("pen", "Blue pen", 1000, quantity=10, reorder_level=3)

    def test_sku_is_normalised_to_uppercase(self):
        self.assertEqual(self.service.get_product("PEN")["name"], "Blue pen")

    def test_duplicate_sku_rejected(self):
        with self.assertRaises(DuplicateSku):
            self.service.add_product("PEN", "Another pen", 500)

    def test_blank_sku_or_name_rejected(self):
        with self.assertRaises(StockError):
            self.service.add_product("  ", "No sku", 100)
        with self.assertRaises(StockError):
            self.service.add_product("X1", "   ", 100)

    def test_unknown_product(self):
        with self.assertRaises(ProductNotFound):
            self.service.get_product("NOPE")

    def test_sale_reduces_stock(self):
        total = self.service.sell("PEN", 4)
        self.assertEqual(total, 4000)
        self.assertEqual(self.service.get_product("PEN")["quantity"], 6)

    def test_cannot_oversell_and_stock_unchanged(self):
        with self.assertRaises(InsufficientStock):
            self.service.sell("PEN", 11)
        self.assertEqual(self.service.get_product("PEN")["quantity"], 10)

    def test_non_positive_quantities_rejected(self):
        with self.assertRaises(StockError):
            self.service.sell("PEN", 0)
        with self.assertRaises(StockError):
            self.service.restock("PEN", -2)

    def test_restock(self):
        self.assertEqual(self.service.restock("PEN", 5), 15)

    def test_failed_sale_writes_no_sale_row(self):
        with self.assertRaises(InsufficientStock):
            self.service.sell("PEN", 11)
        count = self.service.conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0]
        self.assertEqual(count, 0)

    def test_sell_unknown_product(self):
        with self.assertRaises(ProductNotFound):
            self.service.sell("NOPE", 1)

    def test_restock_unknown_product(self):
        with self.assertRaises(ProductNotFound):
            self.service.restock("NOPE", 1)

    def test_selling_exactly_all_stock_is_allowed(self):
        self.service.sell("PEN", 10)
        self.assertEqual(self.service.get_product("PEN")["quantity"], 0)

    def test_low_stock_warning_list(self):
        self.assertEqual(self.service.low_stock(), [])
        self.service.sell("PEN", 7)  # 3 left, at reorder level
        self.assertEqual([p["sku"] for p in self.service.low_stock()], ["PEN"])

    def test_vat_rounding(self):
        self.assertEqual(vat_on(1000), 150)
        self.assertEqual(vat_on(0), 0)
        self.assertEqual(vat_on(333), 50)   # 49.95 rounds up to 50

    def test_daily_report_totals_with_vat(self):
        self.service.add_product("BOOK", "Notebook", 2500, quantity=10)
        day = datetime(2026, 3, 2, 10, 30)
        self.service.sell("PEN", 2, when=day)       # 2 x R10 = R20
        self.service.sell("BOOK", 1, when=day)      # 1 x R25 = R25
        self.service.sell("PEN", 1, when=datetime(2026, 3, 3, 9, 0))  # other day

        report = self.service.daily_report(date(2026, 3, 2))
        self.assertEqual(report.subtotal_cents, 4500)
        self.assertEqual(report.vat_cents, 675)
        self.assertEqual(report.total_cents, 5175)
        self.assertEqual(len(report.lines), 2)

    def test_price_change_does_not_alter_past_sales(self):
        day = datetime(2026, 3, 2, 12, 0)
        self.service.sell("PEN", 1, when=day)
        self.service.conn.execute("UPDATE products SET price_cents = 9999")
        self.assertEqual(self.service.daily_report(date(2026, 3, 2)).subtotal_cents, 1000)


class TwoTillsTests(unittest.TestCase):
    """Two separate connections to one database file, like two tills."""

    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.till_a = StockService(connect(self.path))
        self.till_b = StockService(connect(self.path))
        self.till_a.add_product("PEN", "Blue pen", 1000, quantity=10)

    def tearDown(self):
        self.till_a.conn.close()
        self.till_b.conn.close()
        os.remove(self.path)

    def test_second_till_cannot_oversell_what_the_first_sold(self):
        self.till_a.sell("PEN", 7)
        with self.assertRaises(InsufficientStock):
            self.till_b.sell("PEN", 4)
        self.assertEqual(self.till_b.get_product("PEN")["quantity"], 3)
        sales = self.till_a.conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0]
        self.assertEqual(sales, 1)

    def test_restock_returns_what_the_database_holds(self):
        self.till_b.sell("PEN", 4)               # stock is now 6
        self.assertEqual(self.till_a.restock("PEN", 5), 11)


if __name__ == "__main__":
    unittest.main()
