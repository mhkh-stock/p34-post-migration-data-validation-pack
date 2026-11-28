-- P34 — 03_value_diff.sql: value differences on amount and qty,
-- per matched key. The target's FIRST occurrence of a key is
-- compared (duplicate keys are caught in sql/02_key_coverage.sql,
-- so they cannot hide a difference here). A row appears when the
-- migrated amount or quantity is not the legacy one — the money
-- question, row by row.
-- Run: sqlite3 data/processed/beas.db < sql/03_value_diff.sql
-- (or via src/load_data.py, which runs all sql/ files in order).

DROP TABLE IF EXISTS recon_value_diff;

CREATE TABLE recon_value_diff AS
SELECT
    l.sale_id,
    l.month,
    l.qty AS legacy_qty,
    t.qty AS target_qty,
    t.qty - l.qty AS qty_diff,
    l.line_amount_pkr AS legacy_amount_pkr,
    t.line_amount_pkr AS target_amount_pkr,
    ROUND(t.line_amount_pkr - l.line_amount_pkr, 2) AS amount_diff_pkr,
    ROUND(100.0 * (t.line_amount_pkr - l.line_amount_pkr)
          / l.line_amount_pkr, 2) AS amount_diff_pct
FROM legacy_sales l
JOIN target_sales t ON t.sale_id = l.sale_id
    AND t.row_no = (SELECT MIN(row_no) FROM target_sales
                    WHERE sale_id = l.sale_id)
WHERE t.line_amount_pkr != l.line_amount_pkr
   OR t.qty != l.qty
ORDER BY l.sale_id;
