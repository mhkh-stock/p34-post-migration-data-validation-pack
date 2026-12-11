-- P34 — 05_monthly_recon.sql: monthly reconciliation by month AND
-- category — the table the owner reads line by line. A row-count gap
-- that hides in the monthly total shows up here when one category
-- is short and another is over, and a revenue gap shows exactly
-- which shelf lost the money. Month x category combinations that
-- exist ONLY in the target are included with legacy 0, so a new
-- category invented by the migration cannot hide.
-- Run: sqlite3 data/processed/beas.db < sql/05_monthly_recon.sql
-- (or via src/load_data.py, which runs all sql/ files in order).

DROP TABLE IF EXISTS recon_monthly_category;

CREATE TABLE recon_monthly_category AS
SELECT
    k.month,
    k.category,
    (SELECT COUNT(*) FROM legacy_sales l
     WHERE l.month = k.month AND l.category = k.category) AS legacy_rows,
    (SELECT COUNT(*) FROM target_sales t
     WHERE t.month = k.month AND t.category = k.category) AS target_rows,
    (SELECT COUNT(*) FROM legacy_sales l
     WHERE l.month = k.month AND l.category = k.category)
        - (SELECT COUNT(*) FROM target_sales t
           WHERE t.month = k.month AND t.category = k.category)
        AS row_diff,
    COALESCE((SELECT ROUND(SUM(l.line_amount_pkr), 2)
              FROM legacy_sales l
              WHERE l.month = k.month AND l.category = k.category), 0)
        AS legacy_revenue_pkr,
    COALESCE((SELECT ROUND(SUM(t.line_amount_pkr), 2)
              FROM target_sales t
              WHERE t.month = k.month AND t.category = k.category), 0)
        AS target_revenue_pkr,
    COALESCE((SELECT SUM(t.line_amount_pkr) FROM target_sales t
              WHERE t.month = k.month AND t.category = k.category), 0)
        - COALESCE((SELECT SUM(l.line_amount_pkr) FROM legacy_sales l
                    WHERE l.month = k.month AND l.category = k.category), 0)
        AS revenue_diff_pkr,
    CASE WHEN COALESCE((SELECT SUM(l.line_amount_pkr) FROM legacy_sales l
                        WHERE l.month = k.month
                          AND l.category = k.category), 0) = 0
         THEN NULL
         ELSE ROUND(100.0 * (COALESCE((SELECT SUM(t.line_amount_pkr)
                                        FROM target_sales t
                                        WHERE t.month = k.month
                                          AND t.category = k.category), 0)
                             - (SELECT SUM(l.line_amount_pkr)
                                FROM legacy_sales l
                                WHERE l.month = k.month
                                  AND l.category = k.category))
                    / (SELECT SUM(l.line_amount_pkr) FROM legacy_sales l
                       WHERE l.month = k.month
                         AND l.category = k.category), 2)
    END AS revenue_diff_pct
FROM (SELECT month, category FROM legacy_sales
      UNION SELECT month, category FROM target_sales) k
ORDER BY k.month, k.category;
