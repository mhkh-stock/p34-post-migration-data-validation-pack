-- P34 — 01_rowcount_recon.sql: row-count + revenue reconciliation,
-- by month and overall. The first question after any migration:
-- did every row arrive, and did the money arrive with it?
-- Target rows are counted as stored in the file (duplicate keys
-- count twice here — they are caught separately in
-- sql/02_key_coverage.sql, so this table shows the file as it is).
-- Run: sqlite3 data/processed/beas.db < sql/01_rowcount_recon.sql
-- (or via src/load_data.py, which runs all sql/ files in order).

DROP TABLE IF EXISTS recon_rowcount;

CREATE TABLE recon_rowcount AS
SELECT
    l.month,
    COUNT(DISTINCT l.sale_id) AS legacy_rows,
    (SELECT COUNT(*) FROM target_sales t WHERE t.month = l.month)
        AS target_rows,
    COUNT(DISTINCT l.sale_id)
        - (SELECT COUNT(*) FROM target_sales t WHERE t.month = l.month)
        AS row_diff,
    ROUND(SUM(l.line_amount_pkr), 2) AS legacy_revenue_pkr,
    (SELECT ROUND(SUM(t.line_amount_pkr), 2) FROM target_sales t
     WHERE t.month = l.month) AS target_revenue_pkr,
    ROUND((SELECT SUM(t.line_amount_pkr) FROM target_sales t
           WHERE t.month = l.month) - SUM(l.line_amount_pkr), 2)
        AS revenue_diff_pkr,
    ROUND(100.0 * ((SELECT SUM(t.line_amount_pkr) FROM target_sales t
                    WHERE t.month = l.month) - SUM(l.line_amount_pkr))
          / SUM(l.line_amount_pkr), 2) AS revenue_diff_pct
FROM legacy_sales l
GROUP BY l.month
ORDER BY l.month;

-- Overall row (month = 'TOTAL') for the headline numbers.
INSERT INTO recon_rowcount
SELECT
    'TOTAL',
    (SELECT COUNT(*) FROM legacy_sales),
    (SELECT COUNT(*) FROM target_sales),
    (SELECT COUNT(*) FROM legacy_sales) - (SELECT COUNT(*) FROM target_sales),
    (SELECT ROUND(SUM(line_amount_pkr), 2) FROM legacy_sales),
    (SELECT ROUND(SUM(line_amount_pkr), 2) FROM target_sales),
    (SELECT ROUND(SUM(line_amount_pkr), 2) FROM target_sales)
        - (SELECT ROUND(SUM(line_amount_pkr), 2) FROM legacy_sales),
    ROUND(100.0 * ((SELECT SUM(line_amount_pkr) FROM target_sales)
                   - (SELECT SUM(line_amount_pkr) FROM legacy_sales))
          / (SELECT SUM(line_amount_pkr) FROM legacy_sales), 2);
