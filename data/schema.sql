-- P34 — Post-Migration Data Validation Pack: schema (Beas Mart).
-- Staging tables hold the SAMPLE CSVs verbatim (all text, as exported).
-- Typed tables carry the parsed values + a per-row checksum hash
-- (sha256 of the canonical field string, computed by src/load_data.py
-- — SQLite has no hash function, so the hash is made in Python and
-- stored, and sql/04_checksum.sql compares the stored hashes).
-- The recon tables are built by the sql/ files, not here, so each
-- sql/ file stays the source of truth for its reconciliation.
-- The .db rebuilds from the scripts and is never committed.
-- Run: sqlite3 data/processed/beas.db < data/schema.sql
-- (or via src/load_data.py, which runs the schema + all sql/ files).

DROP TABLE IF EXISTS staging_legacy;
DROP TABLE IF EXISTS staging_target;
DROP TABLE IF EXISTS legacy_sales;
DROP TABLE IF EXISTS target_sales;
DROP TABLE IF EXISTS recon_rowcount;
DROP TABLE IF EXISTS recon_keys;
DROP TABLE IF EXISTS recon_duplicates;
DROP TABLE IF EXISTS recon_extra_keys;
DROP TABLE IF EXISTS recon_value_diff;
DROP TABLE IF EXISTS recon_checksum;
DROP TABLE IF EXISTS recon_monthly_category;
DROP TABLE IF EXISTS recon_defects;
DROP TABLE IF EXISTS recon_verdict;

-- ---------- staging: SAMPLE files, verbatim ----------
CREATE TABLE staging_legacy (
    row_no          INTEGER PRIMARY KEY,   -- 1-based line in the source file
    sale_id         TEXT,
    sale_date       TEXT,
    order_id        TEXT,
    customer_id     TEXT,
    channel         TEXT,
    product         TEXT,
    category        TEXT,
    qty             TEXT,
    unit_price_pkr  TEXT,
    line_amount_pkr TEXT
);

CREATE TABLE staging_target (
    row_no          INTEGER PRIMARY KEY,
    sale_id         TEXT,
    sale_date       TEXT,
    order_id        TEXT,
    customer_id     TEXT,
    channel         TEXT,
    product         TEXT,
    category        TEXT,
    qty             TEXT,
    unit_price_pkr  TEXT,
    line_amount_pkr TEXT
);

-- ---------- typed: parsed values + checksum + format flags ----------
CREATE TABLE legacy_sales (
    sale_id         TEXT PRIMARY KEY,
    sale_date       TEXT NOT NULL,         -- ISO YYYY-MM-DD
    month           TEXT NOT NULL,         -- YYYY-MM
    order_id        TEXT NOT NULL,
    customer_id     TEXT NOT NULL,
    channel         TEXT NOT NULL,
    product         TEXT NOT NULL,
    category        TEXT NOT NULL,
    qty             INTEGER NOT NULL,
    unit_price_pkr  REAL NOT NULL,
    line_amount_pkr REAL NOT NULL,         -- qty x unit_price
    checksum_hash   TEXT NOT NULL          -- sha256 of the canonical row string
);

CREATE TABLE target_sales (
    row_no          INTEGER PRIMARY KEY,   -- 1-based line in the target file
    sale_id         TEXT NOT NULL,
    sale_date_raw   TEXT NOT NULL,         -- as stored in the target file
    sale_date_iso   TEXT,                  -- ISO date when parseable, else NULL
    month           TEXT NOT NULL,         -- YYYY-MM, parsed from either format
    date_format_ok  INTEGER NOT NULL,      -- 1 = ISO YYYY-MM-DD, 0 = drifted
    order_id        TEXT NOT NULL,
    customer_id     TEXT NOT NULL,
    channel         TEXT NOT NULL,
    product         TEXT NOT NULL,
    category        TEXT NOT NULL,
    qty             INTEGER NOT NULL,
    unit_price_pkr  REAL NOT NULL,
    line_amount_pkr REAL NOT NULL,
    amount_arith_ok INTEGER NOT NULL,      -- 1 = line_amount = qty x unit_price
    checksum_hash   TEXT NOT NULL
);

-- recon_rowcount, recon_keys, recon_duplicates, recon_value_diff,
-- recon_checksum and recon_monthly_category are built by
-- sql/01_rowcount_recon.sql … sql/05_monthly_recon.sql (CREATE TABLE
-- AS). recon_defects and recon_verdict are built by src/reconcile.py
-- from those tables.
