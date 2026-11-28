-- P34 — 04_checksum.sql: per-row checksum comparison.
-- Each row's checksum is sha256 of the canonical string
--   sale_id|sale_date|order_id|customer_id|channel|product|
--   category|qty|unit_price|line_amount
-- computed in src/load_data.py and stored on both typed tables.
-- A mismatch means SOMETHING about the row changed in the move —
-- the amount, the product text, or the date format. The defect
-- class (amount / text / date) is assigned in src/reconcile.py by
-- comparing the fields; this table only says match or mismatch.
-- Dropped keys have no target row, so they are not checksum rows —
-- they are already counted in sql/02_key_coverage.sql.
-- Run: sqlite3 data/processed/beas.db < sql/04_checksum.sql
-- (or via src/load_data.py, which runs all sql/ files in order).

DROP TABLE IF EXISTS recon_checksum;

CREATE TABLE recon_checksum AS
SELECT
    l.sale_id,
    l.month,
    l.checksum_hash AS legacy_hash,
    t.checksum_hash AS target_hash,
    CASE WHEN l.checksum_hash = t.checksum_hash THEN 'match'
         ELSE 'mismatch' END AS status
FROM legacy_sales l
JOIN target_sales t ON t.sale_id = l.sale_id
    AND t.row_no = (SELECT MIN(row_no) FROM target_sales
                    WHERE sale_id = l.sale_id)
ORDER BY l.sale_id;
