-- P34 — 01_rowcount_recon.sql: row-count + revenue reconciliation,
-- by month and overall. The first question after any migration:
-- did every row arrive, and did the money arrive with it?
-- Target rows are counted as stored in the file (duplicate keys
-- count twice here — they are caught separately in
-- sql/02_key_coverage.sql, so this table shows the file as it is).
-- Months that exist ONLY in the target (invented rows) are included
-- too, with legacy 0 — a month the legacy file never had must not
-- be invisible in the reconciliation.
-- Run: sqlite3 data/processed/beas.db < sql/01_rowcount_recon.sql
-- (or via src/load_data.py, which runs all sql/ files in order).

DROP TABLE IF EXISTS recon_rowcount;

CREATE TABLE recon_rowcount AS
SELECT
    m.month,
    (SELECT COUNT(*) FROM legacy_sales l WHERE l.month = m.month)
        AS legacy_rows,
    (SELECT COUNT(*) FROM target_sales t WHERE t.month = m.month)
        AS target_rows,
    (SELECT COUNT(*) FROM legacy_sales l WHERE l.month = m.month)
        - (SELECT COUNT(*) FROM target_sales t WHERE t.month = m.month)
        AS row_diff,
    COALESCE((SELECT ROUND(SUM(l.line_amount_pkr), 2)
              FROM legacy_sales l WHERE l.month = m.month), 0)
        AS legacy_revenue_pkr,
    COALESCE((SELECT ROUND(SUM(t.line_amount_pkr), 2)
              FROM target_sales t WHERE t.month = m.month), 0)
        AS target_revenue_pkr,
    COALESCE((SELECT SUM(t.line_amount_pkr) FROM target_sales t
              WHERE t.month = m.month), 0)
        - COALESCE((SELECT SUM(l.line_amount_pkr) FROM legacy_sales l
                    WHERE l.month = m.month), 0)
        AS revenue_diff_pkr,
    CASE WHEN COALESCE((SELECT SUM(l.line_amount_pkr)
                        FROM legacy_sales l WHERE l.month = m.month), 0) = 0
         THEN NULL
         ELSE ROUND(100.0 * (COALESCE((SELECT SUM(t.line_amount_pkr)
                                        FROM target_sales t
                                        WHERE t.month = m.month), 0)
                             - (SELECT SUM(l.line_amount_pkr)
                                FROM legacy_sales l
                                WHERE l.month = m.month))
                    / (SELECT SUM(l.line_amount_pkr) FROM legacy_sales l
                       WHERE l.month = m.month), 2)
    END AS revenue_diff_pct
FROM (SELECT month FROM legacy_sales
      UNION SELECT month FROM target_sales) m
ORDER BY m.month;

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
