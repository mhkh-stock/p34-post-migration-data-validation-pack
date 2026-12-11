-- P34 — 02_key_coverage.sql: which legacy keys are missing in the
-- target, which keys appear more than once there, and which target
-- keys were never in the legacy file at all (invented rows).
-- A key is "dropped" when it exists in legacy_sales but not in
-- target_sales; "duplicated" when it appears 2+ times in the target.
-- Run: sqlite3 data/processed/beas.db < sql/02_key_coverage.sql
-- (or via src/load_data.py, which runs all sql/ files in order).

DROP TABLE IF EXISTS recon_keys;
DROP TABLE IF EXISTS recon_duplicates;

-- One row per legacy key, with its status in the target.
CREATE TABLE recon_keys AS
SELECT
    l.sale_id,
    l.month,
    l.line_amount_pkr AS legacy_amount_pkr,
    l.product AS legacy_product,
    COUNT(t.sale_id) AS target_occurrences,
    CASE WHEN COUNT(t.sale_id) = 0 THEN 'dropped'
         WHEN COUNT(t.sale_id) = 1 THEN 'matched'
         ELSE 'duplicated' END AS status
FROM legacy_sales l
LEFT JOIN target_sales t ON t.sale_id = l.sale_id
GROUP BY l.sale_id, l.month, l.line_amount_pkr, l.product
ORDER BY l.sale_id;

-- The duplicated keys, with both occurrences' file positions.
CREATE TABLE recon_duplicates AS
SELECT
    sale_id,
    COUNT(*) AS occurrences,
    MIN(row_no) AS first_row_no,
    MAX(row_no) AS last_row_no,
    ROUND(SUM(line_amount_pkr), 2) AS duplicated_amount_pkr,
    (SELECT t2.line_amount_pkr FROM target_sales t2
     WHERE t2.sale_id = target_sales.sale_id
     ORDER BY t2.row_no LIMIT 1) AS first_amount_pkr
FROM target_sales
GROUP BY sale_id
HAVING COUNT(*) > 1
ORDER BY sale_id;

-- Keys that exist ONLY in the target: rows the migration invented.
-- They have no legacy row to compare against, so without this table
-- an invented sale would pass the whole validation unnoticed.
DROP TABLE IF EXISTS recon_extra_keys;

CREATE TABLE recon_extra_keys AS
SELECT
    t.sale_id,
    t.month,
    t.row_no,
    t.product AS target_product,
    t.line_amount_pkr AS target_amount_pkr
FROM target_sales t
LEFT JOIN legacy_sales l ON l.sale_id = t.sale_id
WHERE l.sale_id IS NULL
ORDER BY t.sale_id;
