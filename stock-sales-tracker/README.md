# Stock & Sales Tracker

![tests](https://github.com/mullaaadil726-source/stock-sales-tracker/actions/workflows/tests.yml/badge.svg)

A command-line stock control and sales reporting tool for a small retail shop. It records products and sales, keeps stock levels correct, warns when stock is low, and prints a daily sales report with 15% South African VAT.

Built with Python 3.10+ and SQLite, using only the standard library. Made as part of my QCTO Software Developer (NQF 5) qualification with CTU Training Solutions.

## Quick start

```bash
git clone https://github.com/mullaaadil726-source/stock-sales-tracker.git
cd stock-sales-tracker

python -m stocktracker add PEN "Blue pen" 10.00 --qty 20 --reorder 5
python -m stocktracker add BOOK "A5 notebook" 25.00 --qty 8 --reorder 3
python -m stocktracker sell PEN 4
python -m stocktracker sell BOOK 6
python -m stocktracker report
```

```
Sales report for 2026-03-02
SKU       Name                          Qty      Unit       Total
BOOK      A5 notebook                     6    R25.00     R150.00
PEN       Blue pen                        4    R10.00      R40.00
-----------------------------------------------------------------
                                 Subtotal (excl. VAT)     R190.00
                                            VAT (15%)      R28.50
                                    Total (incl. VAT)     R218.50
```

## Commands

| Command | What it does |
|---|---|
| `add SKU NAME PRICE [--qty N] [--reorder N]` | Create a product (price excludes VAT) |
| `restock SKU QTY` | Add stock |
| `sell SKU QTY` | Record a sale; warns if stock is low afterwards |
| `list` | Show all products |
| `low-stock` | Products at or below their reorder level |
| `report [--date YYYY-MM-DD]` | Daily sales with VAT (default: today) |

Add `--db other.db` before the command to use a different database file (default: `stock.db`).

## How it works

- **No overselling.** A sale checks and reduces stock in one guarded `UPDATE ... WHERE quantity >= ?`, and the sale record is written in the same transaction. Two tills cannot sell the same last item.
- **Money is integer cents.** No floating-point errors. VAT is rounded half-up to the nearest cent.
- **Past reports never change.** Each sale stores the price it was sold at, so later price changes don't rewrite history.
- **Business rules live in `service.py`,** which knows nothing about the command line, so the logic is tested directly.

Database schema:

```
products (id, sku UNIQUE, name, price_cents, quantity, reorder_level)
sales    (id, product_id -> products.id, quantity, unit_price_cents, sold_at)
```

## Project structure

```
stocktracker/
  db.py        connection and schema (constraints, foreign key, index)
  service.py   stock, sales, VAT and report logic
  cli.py       argparse command-line interface
tests/         25 unit tests, run against in-memory or temporary databases
```

Run the tests with `python -m unittest -v`.

## Limitations

- Single shop, no network or sync
- Stock is a running quantity, not a log of every movement
- VAT is worked out on the daily total, not per invoice, at the standard 15% rate only
- No numbered tax invoices or credit notes

## Roadmap

- [ ] Append-only `stock_movements` table (sales, deliveries, returns, stock-takes)
- [ ] Numbered tax invoices with per-invoice VAT, plus credit notes
- [ ] Zero-rated and exempt items
- [ ] CSV export of reports
