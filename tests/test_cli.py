import argparse
import contextlib
import io
import os
import tempfile
import unittest

from stocktracker.cli import main, money, parse_money


def run_cli(db, *args):
    """Run the CLI against a database file. Returns (exit_code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(["--db", db, *args])
    return code, out.getvalue(), err.getvalue()


class ParseMoneyTests(unittest.TestCase):
    def test_valid_amounts(self):
        self.assertEqual(parse_money("12.50"), 1250)
        self.assertEqual(parse_money("10"), 1000)
        self.assertEqual(parse_money("0"), 0)

    def test_rejects_bad_amounts(self):
        for bad in ["abc", "-1", "NaN", "Infinity", "10.005", ""]:
            with self.subTest(bad=bad), self.assertRaises(argparse.ArgumentTypeError):
                parse_money(bad)


class MoneyFormatTests(unittest.TestCase):
    def test_formatting(self):
        self.assertEqual(money(5), "R0.05")
        self.assertEqual(money(21850), "R218.50")
        self.assertEqual(money(123456789), "R1 234 567.89")
        self.assertEqual(money(-150), "-R1.50")


class CliTests(unittest.TestCase):
    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)

    def tearDown(self):
        os.remove(self.db)

    def test_sell_flow_and_report(self):
        run_cli(self.db, "add", "PEN", "Blue pen", "10.00", "--qty", "20", "--reorder", "5")
        code, out, _ = run_cli(self.db, "sell", "PEN", "4")
        self.assertEqual(code, 0)
        self.assertIn("R40.00", out)
        code, out, _ = run_cli(self.db, "report")
        self.assertIn("R46.00", out)   # R40.00 + R6.00 VAT

    def test_low_stock_warning_after_sale(self):
        run_cli(self.db, "add", "PEN", "Blue pen", "10.00", "--qty", "6", "--reorder", "5")
        _, out, _ = run_cli(self.db, "sell", "PEN", "2")
        self.assertIn("low stock", out)

    def test_errors_return_exit_code_1(self):
        code, _, err = run_cli(self.db, "sell", "NOPE", "1")
        self.assertEqual(code, 1)
        self.assertIn("No product", err)

    def test_oversell_returns_exit_code_1(self):
        run_cli(self.db, "add", "PEN", "Blue pen", "10.00", "--qty", "2")
        code, _, err = run_cli(self.db, "sell", "PEN", "3")
        self.assertEqual(code, 1)
        self.assertIn("Only 2", err)


if __name__ == "__main__":
    unittest.main()
