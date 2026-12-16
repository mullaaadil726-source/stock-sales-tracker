"""Command-line interface."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import __version__
from .db import DEFAULT_DB, connect
from .service import StockError, StockService, VAT_PERCENT


def parse_money(text: str) -> int:
    """'12.50' -> 1250 (cents). Rejects negatives, junk and more than 2 decimals."""
    try:
        value = Decimal(text.strip())
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"'{text}' is not a valid amount") from None
    if not value.is_finite():
        raise argparse.ArgumentTypeError(f"'{text}' is not a valid amount")
    if value < 0:
        raise argparse.ArgumentTypeError("amount cannot be negative")
    cents = value * 100
    if cents != cents.to_integral_value():
        raise argparse.ArgumentTypeError("use at most two decimal places")
    return int(cents)


def money(cents: int) -> str:
    """1234567 -> 'R12 345.67' (integer maths only, no floats)."""
    sign = "-" if cents < 0 else ""
    rand, c = divmod(abs(cents), 100)
    return f"{sign}R{rand:,}".replace(",", " ") + f".{c:02d}"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="stocktracker",
                                description="Track stock and daily sales.")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--db", type=Path, default=DEFAULT_DB, help="database file (default: stock.db)")
    sub = p.add_subparsers(dest="command", required=True)

    a = sub.add_parser("add", help="add a new product")
    a.add_argument("sku")
    a.add_argument("name")
    a.add_argument("price", type=parse_money, help="price excluding VAT, e.g. 12.50")
    a.add_argument("--qty", type=int, default=0, help="opening stock")
    a.add_argument("--reorder", type=int, default=5, help="low-stock warning level")

    r = sub.add_parser("restock", help="add stock to a product")
    r.add_argument("sku")
    r.add_argument("quantity", type=int)

    s = sub.add_parser("sell", help="record a sale")
    s.add_argument("sku")
    s.add_argument("quantity", type=int)

    sub.add_parser("list", help="list all products")
    sub.add_parser("low-stock", help="show products that need reordering")

    rep = sub.add_parser("report", help="daily sales report with VAT")
    rep.add_argument("--date", type=date.fromisoformat, default=None,
                     help="YYYY-MM-DD (default: today)")
    return p


def run(args: argparse.Namespace, service: StockService) -> None:

    if args.command == "add":
        service.add_product(args.sku, args.name, args.price, args.qty, args.reorder)
        print(f"Added {args.sku.upper()} - {args.name} at {money(args.price)} (excl. VAT).")

    elif args.command == "restock":
        new_qty = service.restock(args.sku, args.quantity)
        print(f"{args.sku.upper()} now has {new_qty} in stock.")

    elif args.command == "sell":
        total = service.sell(args.sku, args.quantity)
        print(f"Sold {args.quantity} x {args.sku.upper()} for {money(total)} (excl. VAT).")
        product = service.get_product(args.sku)
        if product["quantity"] <= product["reorder_level"]:
            print(f"Warning: low stock - only {product['quantity']} left.")

    elif args.command == "list":
        products = service.list_products()
        if not products:
            print("No products yet. Add one with: stocktracker add SKU NAME PRICE")
            return
        print(f"{'SKU':<10}{'Name':<28}{'Price':>10}{'Stock':>8}")
        for p in products:
            print(f"{p['sku']:<10}{p['name']:<28}{money(p['price_cents']):>10}{p['quantity']:>8}")

    elif args.command == "low-stock":
        items = service.low_stock()
        if not items:
            print("All products are above their reorder level.")
            return
        print(f"{'SKU':<10}{'Name':<28}{'Stock':>8}{'Reorder at':>12}")
        for p in items:
            print(f"{p['sku']:<10}{p['name']:<28}{p['quantity']:>8}{p['reorder_level']:>12}")

    elif args.command == "report":
        report = service.daily_report(args.date)
        print(f"Sales report for {report.day.isoformat()}")
        if not report.lines:
            print("No sales recorded.")
            return
        print(f"{'SKU':<10}{'Name':<28}{'Qty':>5}{'Unit':>10}{'Total':>12}")
        for line in report.lines:
            print(f"{line.sku:<10}{line.name:<28}{line.quantity:>5}"
                  f"{money(line.unit_price_cents):>10}{money(line.line_total_cents):>12}")
        print("-" * 65)
        print(f"{'Subtotal (excl. VAT)':>53}{money(report.subtotal_cents):>12}")
        print(f"{f'VAT ({VAT_PERCENT}%)':>53}{money(report.vat_cents):>12}")
        print(f"{'Total (incl. VAT)':>53}{money(report.total_cents):>12}")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    conn = connect(args.db)
    try:
        run(args, StockService(conn))
    except StockError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1
    finally:
        conn.close()
    return 0
