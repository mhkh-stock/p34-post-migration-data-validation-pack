-- P34 — 05_monthly_recon.sql: monthly reconciliation by month AND
-- category — the table the owner reads line by line. A row-count gap
-- that hides in the monthly total shows up here when one category
-- is short and another is over, and a revenue gap shows exactly
-- which shelf lost the money.
-- Run: sqlite3 data/processed/beas.db < sql/05_monthly_recon.sql
-- (or via src/load_data.py, which runs all sql/ files in order).

DROP TABLE IF EXISTS recon_monthly_category;

CREATE TABLE recon_monthly_category AS
SELECT
    l.month,
    l.category,
    COUNT(*) AS legacy_rows,
    (SELECT COUNT(*) FROM target_sales t
     WHERE t.month = l.month AND t.category = l.category) AS target_rows,
    COUNT(*) - (SELECT COUNT(*) FROM target_sales t
                WHERE t.month = l.month AND t.category = l.category)
        AS row_diff,
    ROUND(SUM(l.line_amount_pkr), 2) AS legacy_revenue_pkr,
    (SELECT ROUND(SUM(t.line_amount_pkr), 2) FROM target_sales t
     WHERE t.month = l.month AND t.category = l.category)
        AS target_revenue_pkr,
    ROUND((SELECT SUM(t.line_amount_pkr) FROM target_sales t
           WHERE t.month = l.month AND t.category = l.category)
          - SUM(l.line_amount_pkr), 2) AS revenue_diff_pkr,
    ROUND(100.0 * ((SELECT SUM(t.line_amount_pkr) FROM target_sales t
                    WHERE t.month = l.month AND t.category = l.category)
                   - SUM(l.line_amount_pkr))
          / SUM(l.line_amount_pkr), 2) AS revenue_diff_pct
FROM legacy_sales l
GROUP BY l.month, l.category
ORDER BY l.month, l.category;
