"""P34 — load the two SAMPLE files into SQLite and build the recon tables.

  data/raw/legacy_sales.csv   -> staging_legacy   -> legacy_sales (typed)
  data/raw/migrated_sales.csv -> staging_target   -> target_sales (typed)
  sql/01_rowcount_recon.sql   -> recon_rowcount
  sql/02_key_coverage.sql     -> recon_keys + recon_duplicates
  sql/03_value_diff.sql       -> recon_value_diff
  sql/04_checksum.sql         -> recon_checksum
  sql/05_monthly_recon.sql    -> recon_monthly_category

Typing rules (the migration's own traps, handled honestly):
  * sale_date in the target may be ISO (YYYY-MM-DD) or drifted
    (DD/MM/YYYY text). Both parse to the same month; the format is
    flagged in date_format_ok, never silently normalised away.
  * line_amount is checked against qty x unit_price on every target
    row (amount_arith_ok) — an altered amount fails this check.
  * checksum_hash is sha256 of the canonical row string
    sale_id|sale_date|order_id|customer_id|channel|product|
    category|qty|unit_price|line_amount, using the date AS STORED
    in each file — so a drifted date changes the hash on purpose,
    and sql/04_checksum.sql catches it.

The .db rebuilds from the scripts and is never committed.
Usage:  python3 src/load_data.py
"""
import csv
import hashlib
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "processed" / "beas.db"


def run_sql_file(conn, path):
    with open(path) as f:
        conn.executescript(f.read())


COLUMNS = ["sale_id", "sale_date", "order_id", "customer_id", "channel",
           "product", "category", "qty", "unit_price_pkr",
           "line_amount_pkr"]


def read_input(csv_path, label):
    """Read + validate one input file BEFORE the database is touched,
    so a missing or malformed client file fails cleanly and never
    destroys the previous good database."""
    if not csv_path.exists():
        print(f"FAIL: {label} file not found: {csv_path}")
        return None
    with open(csv_path, newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != COLUMNS:
            print(f"FAIL: {label} header is {reader.fieldnames}, "
                  f"expected {COLUMNS}")
            return None
        rows = list(reader)
    if not rows:
        print(f"FAIL: {label} file has no data rows: {csv_path}")
        return None
    for i, r in enumerate(rows, start=2):
        if any(r[c] is None or str(r[c]).strip() == "" for c in COLUMNS):
            print(f"FAIL: {label} line {i} has an empty field")
            return None
        try:
            int(r["qty"]); float(r["unit_price_pkr"])
            float(r["line_amount_pkr"])
        except ValueError:
            print(f"FAIL: {label} line {i} has a non-numeric "
                  f"qty/price/amount")
            return None
        iso, month, _fmt = parse_month(r["sale_date"])
        if iso is None:
            print(f"FAIL: {label} line {i} sale_date {r['sale_date']!r} "
                  f"is neither ISO YYYY-MM-DD nor DD/MM/YYYY")
            return None
        if label == "legacy" and r["sale_date"] != iso:
            print(f"FAIL: legacy line {i} sale_date {r['sale_date']!r} "
                  f"is not ISO YYYY-MM-DD (the source of truth must be)")
            return None
    if label == "legacy":
        ids = [r["sale_id"] for r in rows]
        if len(set(ids)) != len(ids):
            print("FAIL: legacy file has duplicate sale_id keys")
            return None
    return rows


def load_staging(conn, table, rows):
    cols = COLUMNS
    placeholders = ", ".join("?" * (len(cols) + 1))
    conn.executemany(
        f"INSERT INTO {table} (row_no, {', '.join(cols)}) "
        f"VALUES ({placeholders})",
        [(i + 1, *[r[c] for c in cols]) for i, r in enumerate(rows)],
    )
    return rows


def canonical_hash(row):
    text = "|".join(str(row[c]) for c in (
        "sale_id", "sale_date", "order_id", "customer_id", "channel",
        "product", "category", "qty", "unit_price_pkr", "line_amount_pkr"))
    return hashlib.sha256(text.encode()).hexdigest()


def parse_month(date_text):
    """Return (iso_date_or_None, month, format_ok). Accepts ISO and
    DD/MM/YYYY; anything else is unparseable (month None)."""
    try:
        d = datetime.strptime(date_text, "%Y-%m-%d").date()
        return d.isoformat(), d.strftime("%Y-%m"), 1
    except ValueError:
        pass
    try:
        d = datetime.strptime(date_text, "%d/%m/%Y").date()
        return d.isoformat(), d.strftime("%Y-%m"), 0
    except ValueError:
        return None, None, 0


def main():
    legacy_rows = read_input(ROOT / "data" / "raw" / "legacy_sales.csv",
                             "legacy")
    target_rows = read_input(ROOT / "data" / "raw" / "migrated_sales.csv",
                             "migrated")
    if legacy_rows is None or target_rows is None:
        return 1
    DB.parent.mkdir(parents=True, exist_ok=True)
    tmp_db = DB.with_suffix(".db.tmp")
    if tmp_db.exists():
        tmp_db.unlink()
    conn = sqlite3.connect(tmp_db)
    try:
        run_sql_file(conn, ROOT / "data" / "schema.sql")
        load_staging(conn, "staging_legacy", legacy_rows)
        load_staging(conn, "staging_target", target_rows)

        for r in legacy_rows:
            conn.execute(
                """INSERT INTO legacy_sales
                   (sale_id, sale_date, month, order_id, customer_id,
                    channel, product, category, qty, unit_price_pkr,
                    line_amount_pkr, checksum_hash)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (r["sale_id"], r["sale_date"], r["sale_date"][:7],
                 r["order_id"], r["customer_id"], r["channel"], r["product"],
                 r["category"], int(r["qty"]), float(r["unit_price_pkr"]),
                 float(r["line_amount_pkr"]), canonical_hash(r)))
        n_drift = 0
        n_arith_bad = 0
        for i, r in enumerate(target_rows, start=1):
            iso, month, fmt_ok = parse_month(r["sale_date"])
            if not fmt_ok:
                n_drift += 1
            qty = int(r["qty"])
            price = float(r["unit_price_pkr"])
            amount = float(r["line_amount_pkr"])
            arith_ok = 1 if abs(amount - qty * price) <= 0.01 else 0
            if not arith_ok:
                n_arith_bad += 1
            conn.execute(
                """INSERT INTO target_sales
                   (row_no, sale_id, sale_date_raw, sale_date_iso, month,
                    date_format_ok, order_id, customer_id, channel,
                    product, category, qty, unit_price_pkr,
                    line_amount_pkr, amount_arith_ok, checksum_hash)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (i, r["sale_id"], r["sale_date"], iso, month, fmt_ok,
                 r["order_id"], r["customer_id"], r["channel"], r["product"],
                 r["category"], qty, price, amount, arith_ok,
                 canonical_hash(r)))

        for sql_file in ("01_rowcount_recon.sql", "02_key_coverage.sql",
                         "03_value_diff.sql", "04_checksum.sql",
                         "05_monthly_recon.sql"):
            run_sql_file(conn, ROOT / "sql" / sql_file)
        conn.commit()
    except Exception as exc:
        conn.rollback()
        conn.close()
        tmp_db.unlink(missing_ok=True)
        print(f"FAIL: could not build {DB.name}: {exc}")
        return 1
    conn.close()
    tmp_db.replace(DB)

    print(f"loaded: {len(legacy_rows)} legacy rows, "
          f"{len(target_rows)} target rows -> {DB.name}")
    print(f"target: {n_drift} rows with drifted (non-ISO) dates, "
          f"{n_arith_bad} rows where amount != qty x unit_price")


if __name__ == "__main__":
    sys.exit(main())
