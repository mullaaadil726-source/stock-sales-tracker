"""Business logic. All money is stored as integer cents to avoid rounding errors."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime

VAT_PERCENT = 15  # South African VAT


class StockError(Exception):
    """Base class for expected, user-facing errors."""


class ProductNotFound(StockError):
    pass


class InsufficientStock(StockError):
    pass


class DuplicateSku(StockError):
    pass


def vat_on(amount_cents: int) -> int:
    """VAT on an amount excluding VAT, rounded half up to the nearest cent."""
    return (amount_cents * VAT_PERCENT + 50) // 100


@dataclass(frozen=True)
class SaleLine:
    sku: str
    name: str
    quantity: int
    unit_price_cents: int

    @property
    def line_total_cents(self) -> int:
        return self.quantity * self.unit_price_cents


@dataclass(frozen=True)
class DailyReport:
    day: date
    lines: list[SaleLine]

    @property
    def subtotal_cents(self) -> int:
        return sum(line.line_total_cents for line in self.lines)

    @property
    def vat_cents(self) -> int:
        return vat_on(self.subtotal_cents)

    @property
    def total_cents(self) -> int:
        return self.subtotal_cents + self.vat_cents


class StockService:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # ---- products -------------------------------------------------------
    def add_product(self, sku: str, name: str, price_cents: int,
                    quantity: int = 0, reorder_level: int = 5) -> None:
        sku, name = sku.strip(), name.strip()
        if not sku or not name:
            raise StockError("SKU and name cannot be blank.")
        if price_cents < 0 or quantity < 0 or reorder_level < 0:
            raise StockError("Price, quantity and reorder level cannot be negative.")
        try:
            with self.conn:
                self.conn.execute(
                    "INSERT INTO products (sku, name, price_cents, quantity, reorder_level) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (sku.upper(), name, price_cents, quantity, reorder_level),
                )
        except sqlite3.IntegrityError:
            raise DuplicateSku(f"A product with SKU {sku.strip().upper()} already exists.") from None

    def get_product(self, sku: str) -> sqlite3.Row:
        row = self.conn.execute(
            "SELECT * FROM products WHERE sku = ?", (sku.strip().upper(),)
        ).fetchone()
        if row is None:
            raise ProductNotFound(f"No product with SKU {sku.strip().upper()}.")
        return row

    def list_products(self) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM products ORDER BY name").fetchall()

    def restock(self, sku: str, quantity: int) -> int:
        """Add stock. Returns the new quantity on hand."""
        if quantity <= 0:
            raise StockError("Restock quantity must be positive.")
        sku = sku.strip().upper()
        with self.conn:
            cur = self.conn.execute(
                "UPDATE products SET quantity = quantity + ? WHERE sku = ?",
                (quantity, sku),
            )
            if cur.rowcount == 0:
                raise ProductNotFound(f"No product with SKU {sku}.")
            # Read back inside the same transaction so the number is what the
            # database really holds, not a value calculated from an earlier read.
            row = self.conn.execute(
                "SELECT quantity FROM products WHERE sku = ?", (sku,)
            ).fetchone()
        return row["quantity"]

    def low_stock(self) -> list[sqlite3.Row]:
        """Products at or below their reorder level, lowest stock first."""
        return self.conn.execute(
            "SELECT * FROM products WHERE quantity <= reorder_level "
            "ORDER BY quantity, name"
        ).fetchall()

    # ---- sales ----------------------------------------------------------
    def sell(self, sku: str, quantity: int, when: datetime | None = None) -> int:
        """Record a sale and reduce stock atomically. Returns the line total in cents.

        The stock check and the stock reduction are a single guarded UPDATE
        (``WHERE quantity >= ?``), so two tills selling the last items at the
        same moment cannot both succeed. The sale row is written in the same
        transaction, using the price read inside that transaction.
        """
        if quantity <= 0:
            raise StockError("Sale quantity must be positive.")
        sku = sku.strip().upper()
        when = when or datetime.now()
        with self.conn:  # one transaction: everything succeeds or nothing does
            cur = self.conn.execute(
                "UPDATE products SET quantity = quantity - ? "
                "WHERE sku = ? AND quantity >= ?",
                (quantity, sku, quantity),
            )
            if cur.rowcount == 0:
                # Nothing was changed. Work out why, to give a useful message.
                product = self.get_product(sku)  # raises ProductNotFound
                raise InsufficientStock(
                    f"Only {product['quantity']} of {product['sku']} in stock, "
                    f"cannot sell {quantity}."
                )
            product = self.get_product(sku)
            self.conn.execute(
                "INSERT INTO sales (product_id, quantity, unit_price_cents, sold_at) "
                "VALUES (?, ?, ?, ?)",
                (product["id"], quantity, product["price_cents"], when.isoformat()),
            )
        return quantity * product["price_cents"]

    def daily_report(self, day: date | None = None) -> DailyReport:
        day = day or date.today()
        rows = self.conn.execute(
            """
            SELECT p.sku, p.name,
                   SUM(s.quantity)          AS quantity,
                   s.unit_price_cents       AS unit_price_cents
            FROM sales s JOIN products p ON p.id = s.product_id
            WHERE date(s.sold_at) = ?
            GROUP BY p.id, s.unit_price_cents
            ORDER BY p.name
            """,
            (day.isoformat(),),
        ).fetchall()
        lines = [SaleLine(r["sku"], r["name"], r["quantity"], r["unit_price_cents"])
                 for r in rows]
        return DailyReport(day, lines)
