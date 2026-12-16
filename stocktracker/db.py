"""Database connection and schema."""

import sqlite3
from pathlib import Path

DEFAULT_DB = Path("stock.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    sku           TEXT    NOT NULL UNIQUE,
    name          TEXT    NOT NULL,
    price_cents   INTEGER NOT NULL CHECK (price_cents >= 0),   -- price excluding VAT
    quantity      INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    reorder_level INTEGER NOT NULL DEFAULT 5 CHECK (reorder_level >= 0)
);

CREATE TABLE IF NOT EXISTS sales (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id       INTEGER NOT NULL REFERENCES products(id),
    quantity         INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_cents INTEGER NOT NULL,   -- price at the time of sale
    sold_at          TEXT    NOT NULL    -- ISO 8601 timestamp
);

CREATE INDEX IF NOT EXISTS idx_sales_sold_at ON sales(sold_at);
"""


def connect(path=DEFAULT_DB) -> sqlite3.Connection:
    """Open (and if needed create) the database."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn
