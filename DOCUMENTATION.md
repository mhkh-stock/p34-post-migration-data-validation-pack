# P34 — Post-Migration Data Validation Pack: Full Documentation

I am Muhammad Hashir. I built this project as a sample delivery for a service I offer shops and small businesses: after they move their sales data to a new system, I prove whether anything broke in the move.

This document explains the whole project in order. It covers the problem, the data, the database, the reconciliation logic, the outputs, the checks, and the limits. Every number in this document comes from the code or the data in this repo. I checked each number before writing it.

One warning first, because it matters. Beas Mart is not a real shop. The customers, the products, and the 900 sale lines are synthetic SAMPLE data. I generated them in this repo with a fixed seed. What is real is the method. The same two-file reconciliation, the same per-row checksum, and the same verdict rule run on a client's real legacy export and migrated file. The 32 defects in the sample were planted on purpose. That way the reconciliation could be proven against a known list. It re-found exactly those 32. No more, no fewer.

## 1. Overview

This project validates a data migration after it has happened. It takes two files. The first is the legacy export, the source of truth. The second is the migrated file, what arrived in the new system. It compares them row by row and rupee by rupee. Then it gives a verdict: GO, CONDITIONAL GO, or NO-GO.

The outputs are:

- A 3-page sign-off report PDF with the verdict, the headline numbers, the monthly reconciliation, the defect classes, the money bridge, and the conditions for sign-off.
- An Excel workbook with 9 sheets. The headline numbers on the Verdict sheet are live formulas over the detail sheets.
- A defect register, `outputs/defects.csv`, with one row per defect. Every defect is named by its `sale_id`.
- A machine-readable summary, `outputs/reconciliation_summary.json`, with the verdict and every headline number.
- A lineage document, `outputs/lineage.md`, with the flow and the field mapping table.
- Three charts: monthly variance, defect breakdown, and the revenue bridge.
- A SQLite database with staging tables, typed tables, and reconciliation tables. The database file itself is not in the repo. It rebuilds from the scripts.
- Five SQL reconciliation queries the client keeps for the next migration.

The sample result is plain. The legacy file has 900 rows. The migrated file has 890 rows. Twelve lines never arrived. Two keys arrived twice. Eight amounts changed. The verdict is NO-GO.

This project has a companion, P29. P29 audited the move before it happened: readiness, column mapping, quarantine. Its question was "Will anything break when we move systems?" P34 starts where P29 ends. Its question is "Did anything break when we moved systems?" A shop that ran P29 before the move runs P34 after it. A shop that skipped P29 starts here.

The key design choice is that the verdict comes out of code. The rule is written once in `src/reconcile.py`. It reads the reconciliation tables and applies the rule. Nobody types the verdict. Nobody types the reasons either. Both are computed from the defects found.

The second design choice is that the headline numbers exist four ways, and the four must agree. The two CSVs, the SQL database, the workbook's formulas, and the report PDF all carry the same totals. `src/checks.py` recomputes the numbers from the raw CSVs on its own and compares all four. Section 9 explains the checks.

The tools are plain on purpose:

- Python 3.12. `openpyxl` for the workbook, `reportlab` for the PDF, and `matplotlib` plus `numpy` for the charts. All four are pinned in `requirements.txt`.
- SQL on SQLite through Python's built-in `sqlite3` module. No database server.
- No pandas. The loading, reconciliation, and verdict are SQL plus the Python standard library.

There is no server, no paid service, and no network step in this project.

## 2. Business problem

A shop that has just changed its sales system does not want a dashboard. It wants to know one thing. Does the new system open on Monday with the right sales, the right amounts, and the right dates?

The fear is specific. A migration can lose rows quietly. It can change an amount. It can count a sale twice. It can cut a product name short or store a date in the wrong format. None of this shows on the new system's home screen. The totals can even look close. In this sample the migrated revenue is only 0.88% below the legacy revenue. That looks like rounding. It is not. It is 12 missing lines, 8 changed amounts, and 2 double-counted lines, partly cancelling each other out.

Row counts alone do not catch this either. April in this sample has 150 legacy rows and 150 target rows. The count looks complete. April still lost PKR 15,714, because both duplicate keys sit in April and mask the 2 dropped lines. That is why this pack reconciles money, not just rows.

The business question behind this project is:

> "Did anything break when we moved systems?"

That gave me five requirements for the build:

1. **Every row accounted for.** Which legacy keys are missing, which appear more than once, and which target rows were invented.
2. **Every rupee accounted for.** The revenue gap must decompose exactly into dropped lines, amount changes, duplicates, and invented rows. Explained, not just measured.
3. **Every defect named by its key.** A count is not enough. The client needs the `sale_id` of each broken row so their team can fix it.
4. **A verdict with a rule behind it.** GO, CONDITIONAL GO, or NO-GO, computed by a rule written in code, with the reasons stated.
5. **Proof the numbers agree.** The same totals in the CSVs, the database, the workbook formulas, and the PDF, checked by an independent recompute.

One more requirement sits under all five. The client must be able to re-run it. They fix the migration, re-export, and run the pack again. The verdict should flip to GO only when the defects are really gone. Section 10 gives the steps. Section 12 states honestly where that re-run story still has rough edges.

## 3. What it delivers

The deliverables are a 3-page sign-off PDF and a 9-sheet Excel workbook, backed by a defect register, a JSON summary, a lineage document, three charts, a SQLite database, and five SQL queries.

An honest note on where the files live. The workbook, the PDF, the charts, the raw data, and every script are in this GitHub repo. The one file that stays out of the repo is the database, `data/processed/beas.db`. The `.gitignore` excludes `*.db`, because the database rebuilds from the scripts. Section 13 lists exactly what is in the repo and what is local-only.

**The sign-off report** (`outputs/post_migration_signoff_report_SAMPLE.pdf`, 3 pages, A4) carries, in order: the verdict banner, a headline table, the reasons for the verdict, the monthly reconciliation table and chart, the money bridge and its chart, the defects by class with the breakdown chart, the conditions for sign-off, and a method note. Every number in it comes from `outputs/reconciliation_summary.json`. The narrative sentences are built from the computed values, so a re-run on other files names its own worst month and its own trap month.

**The Excel workbook** (`outputs/post_migration_validation_workbook_SAMPLE.xlsx`, 9 sheets) carries:

- **Verdict.** The sign-off page. The verdict, 13 KPI values as live formulas, the verdict reasons, the defects by class with live COUNTIF and SUMIF counts, the fix list, and two embedded charts. Worst and best month variance use MINIFS and MAXIFS. The average monthly variance uses AGGREGATE. All three are written with the `_xlfn.` prefix so LibreOffice recalculates them.
- **Rowcount Recon.** Rows and revenue by month, 6 months plus a TOTAL row. The diff and variance columns are live formulas.
- **Monthly x Category.** The same reconciliation by month and category, 30 rows plus a TOTAL row, with formula diff columns.
- **Key Coverage.** The 12 dropped keys, the 2 duplicate keys, and the invented rows section, which is empty in this sample. Each section has a SUM total.
- **Value Diffs.** The 8 matched keys whose amount changed, with formula diff columns and a TOTAL row.
- **Checksum.** The 18 checksum mismatches, with the first 12 characters of each hash and the defect class.
- **Defects.** The full defect register, 32 rows. A signed impact column flips the sign on dropped rows, so the column sums to the revenue gap, PKR −84,745.
- **Lineage.** The flow in one line and the field mapping table, with counts from this run.
- **Data Dictionary.** Every column, every KPI, and the verdict rule, in plain words inside the file.

**The defect register** (`outputs/defects.csv`) has 32 rows and 5 columns: defect type, sale ID, month, detail, and revenue impact. It is sorted by month, then defect type, then sale ID. This is the fix list the client's team works from.

**The JSON summary** (`outputs/reconciliation_summary.json`) holds the verdict, the verdict rule, the reasons, all counts, the revenue bridge figures, the monthly and month-by-category tables, the dropped, duplicate, and invented keys, the value diffs, the checksum mismatches, the full defect list, and the fix list.

**The lineage document** (`outputs/lineage.md`) shows the flow from the two files to the verdict, the field mapping table, what is deliberately not carried over, how to trace a number, and the verdict rule.

**The three charts** are `monthly_variance.png` (legacy against migrated revenue by month, variance labelled), `defect_breakdown.png` (the 32 defects by class, red for sign-off blockers and amber for cosmetic), and `revenue_bridge.png` (legacy revenue, dropped, amount deltas, duplicates, migrated revenue).

**The database and SQL.** `data/schema.sql` defines the staging and typed tables. The five queries in `sql/` build the reconciliation tables. The client keeps these queries. They are the method in a form the client's own team can read and re-run.

**Checks.** `src/checks.py` runs 455 checks over the raw files, the planted-defect list, the database, an independent recompute, the summary, the workbook formulas recalculated in LibreOffice, the PDF, the charts, and the README. All 455 pass. Section 9 lists what they cover.

**Package note.** `PACKAGE-NOTE.md` describes how I sell this as a service, with three tiers. That file is about the offer, not the build, so I only mention it here and in the file list.

What this project does not deliver is just as clear. It does not fix the migration. It finds and names every defect so the client's team can fix it. It does not do the migration itself. And it is not accounting advice. It reports revenue as the files state it. Section 12 covers these limits in full.

## 4. Data

The data is two SAMPLE files in `data/raw/`, plus a manifest. `src/generate_data.py` creates all three with seed 34. Re-running it regenerates byte-identical files. Nothing here is a real shop's books.

| File | Rows | What it is |
|---|---|---|
| `data/raw/legacy_sales.csv` | 900 | The source of truth. One row per sale line, January to June 2026. |
| `data/raw/migrated_sales.csv` | 890 | The target after the move. Same 10 columns, same keys, with defects. |
| `data/raw/data_manifest.json` | — | The counts and the planted-defect list the checks verify against. |

Both files have the same 10 columns in the same order:

| Column | Meaning |
|---|---|
| `sale_id` | The sale-line key, `S-0001` to `S-0900`. Unique in the legacy file. |
| `sale_date` | Date of the sale. ISO `YYYY-MM-DD` in the legacy file. |
| `order_id` | Order number, for example `ORD-202601-0045`. One order holds 1 to 3 lines. |
| `customer_id` | Customer code, `CUST-001` to `CUST-400` in the generator's pool. |
| `channel` | Store, Online, or WhatsApp. |
| `product` | Product name. 25 products in the catalogue. |
| `category` | Groceries, Electronics, Home & Kitchen, Clothing, or Beauty & Care. |
| `qty` | Quantity on the line, 1 to 4. |
| `unit_price_pkr` | Selling price per unit, in PKR. |
| `line_amount_pkr` | The line's value. In the legacy file it always equals qty × unit price. |

The grain is one row per sale line. The period is 1 January to 30 June 2026. The 900 legacy lines sit in 536 orders. They name 282 distinct customers from the generator's pool of 400. By channel: Store 483 lines, Online 294, WhatsApp 123. By category: Groceries 220 lines, Clothing 194, Electronics 187, Home & Kitchen 155, Beauty & Care 144.

The generator builds the legacy file first. Each month gets a fixed number of lines: January 148, February 152, and 150 each for March to June. Product prices start from a base price per product and move within a band around it. The sale IDs are renumbered in date order, so the key reads chronologically.

Then the generator plants the defects and writes the migrated file. The defect mix is the contract the checks verify:

| Class | Count | What was planted |
|---|---|---|
| Dropped rows | 12 | 2 per month. Legacy lines that never arrived. |
| Amount altered | 8 | `line_amount_pkr` changed by PKR 100 to 900. Unit price untouched, so amount no longer equals qty × price. |
| Truncated text | 6 | Product names cut to at most 12 characters. |
| Duplicate keys | 2 | Both in April. The same `sale_id` twice, exact copies appended at the end of the file. |
| Type drift | 4 | `sale_date` stored as DD/MM/YYYY text instead of ISO. |

That is 32 planted defects. The manifest records each one by `sale_id`, with the legacy and migrated values. The manifest also records the totals: legacy revenue PKR 9,584,680, migrated revenue PKR 9,499,935, dropped revenue PKR 91,724.

Two data details matter downstream. First, the drifted dates still parse to the same month as the legacy date. So the reconciliation attributes the row to its true month and flags the format separately. A format defect never moves a sale into the wrong month. Second, the truncated names are cut to 12 characters and then right-stripped. So the stored names are 11 or 12 characters long, not always exactly 12.

`data/README.md` in the repo carries the same dictionary and the planted defects by design. I left it untouched when adding this document.

## 5. Architecture / pipeline

The pipeline has six stages. Each stage is one script or one set of SQL files. Each stage reads only what the stage before it wrote.

```
data/raw/legacy_sales.csv (900) ──▶ staging_legacy ──▶ legacy_sales (900)
data/raw/migrated_sales.csv (890) ──▶ staging_target ──▶ target_sales (890)
        (src/load_data.py: validate -> stage -> type -> checksum)
                                  │
                                  ▼
               sql/01_rowcount_recon.sql ──▶ recon_rowcount (6 months + TOTAL)
               sql/02_key_coverage.sql   ──▶ recon_keys (900) + recon_duplicates (2)
                                             + recon_extra_keys (0)
               sql/03_value_diff.sql     ──▶ recon_value_diff (8)
               sql/04_checksum.sql       ──▶ recon_checksum (888 matched)
               sql/05_monthly_recon.sql  ──▶ recon_monthly_category (30)
                                  │
                                  ▼
               src/reconcile.py ──▶ verdict (NO-GO) + defect register (32)
                                  │   + reconciliation_summary.json
                                  │   + defects.csv + lineage.md
                                  ▼
               src/build_charts.py   ──▶ 3 charts
               src/build_workbook.py ──▶ validation workbook (9 sheets)
               src/build_report.py   ──▶ sign-off report PDF (3 pages)
                                  ▲ src/checks.py verifies all of it
```

**Stage 1, generate.** `src/generate_data.py` writes the two SAMPLE files and the manifest. This stage exists only for the sample. On a real job the client's two files take its place.

**Stage 2, load.** `src/load_data.py` validates both files before it touches the database. The header must match the 10 expected columns exactly. No field may be empty. Qty, price, and amount must be numeric. Every date must parse as ISO or DD/MM/YYYY. The legacy file must be all ISO dates with unique sale IDs. A file that fails validation stops the load with a clear message, and the previous good database stays untouched. The load then stages both files verbatim, types them into `legacy_sales` and `target_sales`, computes a checksum per row, and runs the five SQL files in order. The database is built as a temporary file and moved into place only on success.

**Stage 3, reconcile in SQL.** The five queries in `sql/` build the reconciliation tables. Each query file is the source of truth for its own reconciliation. Section 6 describes the tables. Section 7 describes the logic.

**Stage 4, classify and judge.** `src/reconcile.py` reads the reconciliation tables. It classifies every checksum mismatch by comparing the fields, so each mismatch gets the defect class that actually caused it. It builds the defect register. It applies the verdict rule. It writes the summary JSON, the defects CSV, and the lineage document. The fix list is also computed here, from this run's defects.

**Stage 5, present.** `src/build_charts.py` draws the three charts from the summary JSON. `src/build_workbook.py` builds the workbook from the database and the summary, embedding two of the charts. `src/build_report.py` builds the PDF from the summary, embedding all three charts. No number is typed in any of the three builders. Each one fails cleanly if its inputs are missing.

**Stage 6, verify.** `src/checks.py` recomputes everything from the raw CSVs and compares it against the database, the summary, the workbook recalculated in LibreOffice, the PDF text, and the README. Section 9 covers it.

## 6. Database design

The database is one SQLite file, `data/processed/beas.db`. It holds 11 tables in three layers. There is no star schema here, because this is not an analysis warehouse. It is a reconciliation store. The design goal is traceability: every number traces back to one of the two files.

**Staging layer.** `staging_legacy` and `staging_target` hold the two CSVs verbatim. Every column is TEXT, exactly as exported, plus a `row_no` primary key that records the line's position in its file. Nothing is parsed or cleaned at this layer. If a question comes up later, the staging tables show what the file actually said.

**Typed layer.** `legacy_sales` holds the parsed legacy rows. `sale_id` is the primary key. Dates are ISO text with a derived `month` column. Qty is INTEGER. Price and amount are REAL. Each row carries a `checksum_hash`. `target_sales` holds the parsed target rows. Its primary key is `row_no`, not `sale_id`, because duplicate keys are one of the defects being hunted. A primary key on `sale_id` would refuse to load the very rows the pack must report. The target table keeps both the raw date text and the parsed ISO date, a `date_format_ok` flag, an `amount_arith_ok` flag for the qty × price test, and the checksum hash.

**Reconciliation layer.** Seven tables, each built by one query or by `src/reconcile.py`:

| Table | Rows in sample | Built by | What it holds |
|---|---|---|---|
| `recon_rowcount` | 7 | `sql/01_rowcount_recon.sql` | Rows and revenue by month, plus a TOTAL row. |
| `recon_keys` | 900 | `sql/02_key_coverage.sql` | One row per legacy key: dropped, matched, or duplicated. |
| `recon_duplicates` | 2 | `sql/02_key_coverage.sql` | Duplicated keys with occurrences and file positions. |
| `recon_extra_keys` | 0 | `sql/02_key_coverage.sql` | Target keys that were never in the legacy file. |
| `recon_value_diff` | 8 | `sql/03_value_diff.sql` | Amount and qty differences per matched key. |
| `recon_checksum` | 888 | `sql/04_checksum.sql` | Hash match or mismatch per matched key. |
| `recon_monthly_category` | 30 | `sql/05_monthly_recon.sql` | Rows and revenue by month and category. |
| `recon_defects` | 32 | `src/reconcile.py` | The defect register. |
| `recon_verdict` | 3 | `src/reconcile.py` | The verdict, one row per reason. |

The key relationship is `sale_id` between `legacy_sales` and `target_sales`. It is a logical join key, not a declared foreign key. The reconciliation tables are built with CREATE TABLE AS, so they carry no primary keys or foreign keys of their own. Section 12 notes this honestly.

Two design choices are worth stating. First, months and month-category combinations that exist only in the target are included in the reconciliation, with legacy values of zero. A month the legacy file never had must not be invisible. Second, the checksum is computed in Python and stored, because SQLite has no hash function. The SQL then compares the stored hashes. The hash input is the canonical field string with the date as stored in each file. So a drifted date changes the hash on purpose, and the checksum query catches it.

## 7. Transformation & analysis logic

There is no modelling in this project. The logic is comparison, classification, and one verdict rule. I describe each piece as the code does it.

**Typing.** `src/load_data.py` parses each staged row. Qty becomes an integer. Price and amount become numbers. The month is derived from the date. A target date in DD/MM/YYYY form still yields its true month, and the row is flagged `date_format_ok = 0`. Each target row is also tested against qty × unit price, with a tolerance of PKR 0.01. Eight rows fail that test in the sample. They are exactly the 8 altered amounts.

**Checksum.** Each row's checksum is the sha256 of the canonical string: sale ID, date, order, customer, channel, product, category, qty, unit price, and line amount, joined with `|`. The date goes in as stored. So any field change, including a date format change, changes the hash. `sql/04_checksum.sql` compares the legacy and target hash for every matched key. For a duplicated key it compares the first occurrence. The extra copies are caught by the key coverage query instead.

**Key coverage.** `sql/02_key_coverage.sql` left-joins every legacy key to the target. Zero occurrences means dropped. One means matched. More than one means duplicated. A second query lists target keys with no legacy row. Those are invented rows. In the sample: 886 keys matched once, 2 duplicated, 12 dropped, 0 invented. That gives 888 matched keys for the checksum and value comparisons.

**Value diffs.** `sql/03_value_diff.sql` compares qty and amount per matched key, again using the first target occurrence. A row appears when either differs. In the sample all 8 rows are amount differences. No quantity changed anywhere. The total absolute difference is PKR 4,145. The net delta is PKR −1,985.

**Monthly reconciliation.** `sql/01_rowcount_recon.sql` compares rows and revenue by month. `sql/05_monthly_recon.sql` does the same by month and category, 30 rows. The category view shows which shelf lost the money. Electronics lost the most revenue, PKR 40,391. Home & Kitchen lost PKR 27,625. Clothing lost PKR 10,310. Beauty & Care lost PKR 5,444. Groceries lost PKR 975.

**Classification.** A checksum mismatch only says something changed. `src/reconcile.py` compares the fields of each mismatch and assigns the class that caused it. An amount difference is `amount_altered`. A product name that is a shortened prefix of the legacy name is `truncated_text`. A different product name is `text_changed`. A date that is the same day in DD/MM/YYYY form is `type_drift`. A different day is `date_changed`. A changed order, customer, channel, category, or unit price is `field_changed`. A row can earn more than one defect row if more than one field changed. Amount and qty causes come from the value diff table, so they are not registered twice.

**The money bridge.** The revenue gap must decompose exactly:

```
migrated revenue = legacy revenue
                 − dropped revenue
                 + amount deltas (net)
                 + duplicate copies
                 + invented rows
```

In the sample: PKR 9,584,680 − 91,724 − 1,985 + 8,964 + 0 = PKR 9,499,935. The bridge closes to the rupee. Duplicate revenue counts only the extra copies, not the first occurrence. Invented revenue counts the full amount of invented rows.

**The verdict rule.** The rule is stated once in `src/reconcile.py`, with the dropped-revenue limit as a named constant, 0.5%:

- **NO-GO** if dropped revenue exceeds 0.5% of legacy revenue, or any amount or qty differs, or any key is duplicated, or the target invented rows, or any other field changed.
- **CONDITIONAL GO** if defects remain but none blocks sign-off. That means cosmetic text or date-format defects, or dropped revenue within the limit.
- **GO** only on zero defects of any kind.

This dataset hits three NO-GO grounds at once. Dropped revenue is 0.96% of legacy revenue, above the limit. Eight amounts changed. Two keys are duplicated. So the verdict is NO-GO, with three reasons stored in `recon_verdict`. The truncated names and drifted dates are cosmetic. On their own they would give CONDITIONAL GO. They still have to be fixed, because a system that truncates names and drifts dates will do it again on the next load.

**The fix list.** The conditions for sign-off are computed from this run's defects, one item per defect class found, plus a final re-run item. In the sample the list has 6 items. Re-run the migration for the 12 dropped lines. Correct the 8 altered amounts. Delete the 2 duplicate rows. Re-store the 4 drifted dates as ISO. Restore the 6 truncated names. Then re-run the whole pack and confirm the verdict reads GO.

**Workbook formulas.** The workbook's base values come from the database. Every derived column is a live formula: diffs, variances, totals, the signed impact column, and the Verdict sheet KPIs. The Verdict sheet counts defects by class with COUNTIF and sums their signed impact with SUMIF over the Defects sheet. Worst month variance is a MINIFS over the monthly variance column. Best month is MAXIFS. The average is AGGREGATE with the ignore-errors option. The worst and best month names come from INDEX and MATCH formulas. The `_xlfn.` prefix on MINIFS, MAXIFS, and AGGREGATE is deliberate. Openpyxl writes the prefix verbatim, Excel reads the same form, and LibreOffice recalculates them. Without the prefix, LibreOffice shows errors on these post-2007 functions.

## 8. Outputs

Every output file, and what it shows:

| File | What it shows |
|---|---|
| `outputs/post_migration_signoff_report_SAMPLE.pdf` | The deliverable. 3-page sign-off report: verdict, headlines, monthly recon, defect classes, money bridge, conditions for sign-off. |
| `outputs/post_migration_validation_workbook_SAMPLE.xlsx` | The deliverable. 9 sheets: Verdict, Rowcount Recon, Monthly x Category, Key Coverage, Value Diffs, Checksum, Defects, Lineage, Data Dictionary. |
| `outputs/reconciliation_summary.json` | The verdict, rule, reasons, counts, bridge figures, monthly tables, key lists, value diffs, mismatches, defects, and fix list, machine-readable. |
| `outputs/defects.csv` | The defect register. 32 rows: type, sale ID, month, detail, revenue impact. |
| `outputs/lineage.md` | Flow, field mapping table, what is not carried over, how to trace a number, verdict rule. |
| `outputs/monthly_variance.png` | Legacy against migrated revenue by month, variance % labelled. May worst at −1.25%. |
| `outputs/defect_breakdown.png` | The 32 defects by class. Red blocks sign-off, amber is cosmetic. |
| `outputs/revenue_bridge.png` | The money bridge: legacy, dropped, amount deltas, duplicates, migrated. |
| `data/processed/beas.db` | The built database. Local only, never committed. Rebuilds from the scripts. |

The PDF is the file the owner forwards to whoever must approve the new system. The workbook is the file the team works in. The defects CSV is the fix list. The JSON is for any system that needs the verdict without reading a document. The lineage file answers "where did this number come from" without opening the code.

## 9. Data-quality checks

`src/checks.py` is the verification suite. It recomputes everything independently, from the raw CSVs in Python, not from the database. Then it compares the recompute against the database, the summary, the workbook, the PDF, and the README. A mistake in any one shows up as a failure. It runs 455 checks. All 455 pass.

The groups, with their counts:

- **Files exist (30).** Every expected file is present, including the built database, workbook, PDF, and charts. If any file is missing, the suite stops early and prints the rebuild order.
- **Raw files and planted defects (44).** Row counts, headers, months, unique keys, ISO dates, no empty key fields, every legacy amount equals qty × price, 5 categories, 25 products, 3 channels. Then each planted defect is confirmed in the files, the manifest totals are confirmed, and `generate_data.py` is re-run to prove it is deterministic and byte-identical.
- **Database shape (13).** Row counts for the staging, typed, and reconciliation tables, the 4 drifted dates, and the 8 arithmetic failures.
- **Independent recompute (145).** The whole reconciliation re-implemented in Python: monthly rows and revenue, key coverage, value diffs, per-row checksums, month-by-category, the defect register against the planted list set by set, the verdict rule, the money bridge, and the worst and best months. The re-found defects must be exactly the planted 32, no more, no fewer.
- **Summary, register, and lineage (28).** The JSON verdict, revenues, counts, and fix list. The defects CSV against the database register. The lineage document contains the flow, the verdict, and the headline revenues.
- **Workbook structure (48).** Nine sheets in order. The verdict cell. Live formulas in the KPI cells, including the `_xlfn.` MINIFS, MAXIFS, and AGGREGATE cells. Formula totals on every detail sheet. Two embedded chart images.
- **LibreOffice recalc (57).** The workbook is recalculated headlessly in LibreOffice and the computed values are read back. Every KPI, every monthly row, the class counts and impacts, and the signed impact total must match the recompute. Zero error values anywhere in the workbook.
- **PDF (12).** The file exists, is over 20 KB, and has 2 to 3 pages. The extracted text contains the headline revenues, the gap, the verdict, and the conditions heading.
- **Charts (3).** Each chart exists and is over 10 KB.
- **README and package note (19).** The headline numbers, the P29 distinction, the April trap, and the three price tiers are present in the text.
- **Regression locks (56).** Locks from two review rounds. The pinned versions. The proprietary LICENSE. No typed headline numbers in the builders, so a re-run on other files cannot print this sample's numbers. Invented rows, qty changes, and other-field changes are counted and classified. The classifier is unit-tested directly for channel, qty, and date changes.

I ran the suite two ways while writing this document. First as-is, on the delivered files: 455 of 455 passed. Then on a clean copy with the database, workbook, PDF, and charts removed, rebuilt from the committed inputs through the full pipeline: 455 of 455 passed again. The rebuilt text outputs are byte-identical to the delivered ones. The rebuilt charts are byte-identical too.

The suite needs LibreOffice and the poppler tools (`pdfinfo`, `pdftotext`) on the machine. Without them it fails those checks rather than skipping them. That is deliberate. A skipped recalc would hide exactly the formula errors the suite exists to catch.

## 10. How to run / reproduce

From a fresh clone, five steps:

1. Install the pinned packages: `pip install -r requirements.txt` (Python 3.12).
2. Generate the SAMPLE files: `python3 src/generate_data.py`.
3. Load and reconcile: `python3 src/load_data.py`, then `python3 src/reconcile.py`. This builds the database and prints the verdict.
4. Build the deliverables: `python3 src/build_charts.py`, then `python3 src/build_workbook.py`, then `python3 src/build_report.py`.
5. Verify: `python3 src/checks.py`. Expect 455 of 455 checks passed. This step also needs LibreOffice and poppler installed.

To reuse the pack for a real client, put their legacy export and migrated file in place of the two demo files in `data/raw/`, with the same 10 column names. Then run steps 3 and 4. Do not run step 2 on client files. It regenerates the sample and overwrites whatever is in `data/raw/`. The defect register, verdict, workbook, and PDF rebuild themselves from the new rows. The five SQL queries in `sql/` stay with the client for the next migration.

Two honest warnings about reuse. First, `src/checks.py` is written against this sample. It pins the sample counts, the planted list, and the headline numbers. On client files it will fail until its expected values are updated. It proves the sample. It is not yet a general client-side test. Second, the report, workbook, and charts still carry the Beas Mart name and the SAMPLE label in their titles. Those need editing for a real client delivery. Section 12 lists both points again with the other limits.

## 11. Results

All results are SAMPLE results, for the fictional Beas Mart, January to June 2026. Every figure below is recomputed from the two files. I verified each one against the code and the data while writing this document.

**The verdict is NO-GO.** Three grounds, each enough on its own:

1. Dropped revenue PKR 91,724 is 0.96% of legacy revenue, above the 0.5% limit.
2. Eight amounts changed in the move, total absolute difference PKR 4,145.
3. Two keys are duplicated in the target, so revenue is counted more than once.

**Headline numbers:**

- 900 legacy rows, 890 migrated rows. 12 dropped, 2 duplicated, 0 invented.
- Legacy revenue PKR 9,584,680. Migrated revenue PKR 9,499,935. Gap PKR −84,745, which is −0.88%.
- 888 matched keys. 870 pass the checksum. 18 fail it: 8 amount, 6 truncated text, 4 type drift.
- 32 defects in total. Every one named by `sale_id` in `outputs/defects.csv`.
- No quantity changed anywhere. No unit price changed. The quantity and price columns survived the move intact.

**The money bridge:**

| Step | PKR | Running total |
|---|---|---|
| Legacy revenue | 9,584,680 | 9,584,680 |
| Dropped, 12 lines never arrived | −91,724 | 9,492,956 |
| Amount deltas, 8 lines changed (net) | −1,985 | 9,490,971 |
| Duplicate copies, 2 extra copies | +8,964 | 9,499,935 |
| **Migrated revenue** | | **9,499,935** |

The duplicate copies are S-0467, PKR 5,262 counted twice, and S-0584, PKR 3,702 counted twice. The 8 amount deltas run from PKR −854 to PKR +735. Five amounts went down and three went up, which is why the net delta is small while the total absolute difference is PKR 4,145.

**Monthly reconciliation:**

| Month | Legacy rows | Target rows | Legacy revenue (PKR) | Target revenue (PKR) | Variance |
|---|---|---|---|---|---|
| January | 148 | 146 | 1,598,285 | 1,578,832 | −1.22% |
| February | 152 | 150 | 1,622,915 | 1,608,381 | −0.90% |
| March | 150 | 148 | 1,414,303 | 1,405,936 | −0.59% |
| April | 150 | 150 | 1,511,148 | 1,495,434 | −1.04% |
| May | 150 | 148 | 1,821,945 | 1,799,099 | −1.25% |
| June | 150 | 148 | 1,616,084 | 1,612,253 | −0.24% |
| **Total** | **900** | **890** | **9,584,680** | **9,499,935** | **−0.88%** |

Every month is short. May is worst, −1.25% and PKR 22,846 lost. June is best, −0.24%. The average monthly variance is −0.87%. April is the trap month. Its row count looks complete at 150 against 150, and it still lost PKR 15,714. Both duplicate keys sit in April and mask its 2 dropped lines.

**Defects by class:**

| Class | Count | Signed revenue impact (PKR) | What it means |
|---|---|---|---|
| Dropped rows | 12 | −91,724 | Legacy lines that never arrived. The money is missing. |
| Amount altered | 8 | −1,985 | Migrated amount differs from legacy. The money is wrong. |
| Truncated text | 6 | 0 | Product names cut to at most 12 characters. Cosmetic. |
| Duplicate keys | 2 | +8,964 | Key appears twice. Revenue counted twice. |
| Type drift | 4 | 0 | Dates stored as DD/MM/YYYY text. Cosmetic. |
| **Total** | **32** | **−84,745** | The signed total is the revenue gap. |

**By category,** Electronics lost the most revenue, PKR 40,391, then Home & Kitchen at PKR 27,625, Clothing at PKR 10,310, Beauty & Care at PKR 5,444, and Groceries at PKR 975. In percentage terms Home & Kitchen is worst at −1.55%. Groceries is least affected at −0.14%.

**Conditions for sign-off,** as computed by the pack:

1. Re-run the migration for the 12 dropped lines, 2 per month, and confirm all 900 keys are present.
2. Correct the 8 altered amounts to the legacy values, or prove the legacy file wrong line by line with the paper bills.
3. Delete the 2 duplicate target rows, keeping the first occurrence of each key.
4. Re-store the 4 drifted dates as ISO YYYY-MM-DD and re-run the type check until it reports 0.
5. Restore the 6 truncated product names to their full legacy text and re-run the checksum until it reports 0 mismatches.
6. Re-run the whole pack after the fixes and confirm the verdict reads GO.

The strongest result is not any single number. It is that the pack re-found exactly the 32 planted defects, by key and by class, with the money bridge closing to the rupee. That is the proof the method works. On a real migration there is no planted list. The same comparisons run, and whatever they find is the answer.

## 12. Limitations & honest notes

I state these plainly, because a validation pack that hides its own limits is worth nothing.

**The data is a sample.** Beas Mart is fictional. The 900 lines are generated, the defect mix is the set this sample was built to show, and the period is January to June 2026 only. A real move has its own tables, its own columns, and its own defect mix. The method transfers. The numbers do not.

**One table, one key, ten columns.** The pack validates one sales table keyed by `sale_id`, with the exact 10 column names in the exact order. A client whose export has different names, extra columns, blank fields, or decimal quantities will fail the loader's validation until the schema and loader are adapted. The loader rejects empty fields outright. It does not report them as defects. A real export with genuine blanks needs that handling added first.

**Dates are strict.** The legacy file must be ISO dates. The target may be ISO or DD/MM/YYYY. Any other format stops the load with an error. That is honest, but it means a target storing dates as text in a third format gets a load failure, not a defect register.

**The checksum compares text, not values.** The hash is built from the field strings as stored. So a target that stores an amount as `100.0` where the legacy stored `100` fails the checksum, even though the values are equal. The classifier then finds no field difference and reports an unexplained mismatch, which blocks sign-off. A formatting-only difference should be cosmetic. Today it is not.

**Duplicates are compared on the first copy only.** The value diff and checksum queries use the first occurrence of each key. If a second copy arrived with a changed amount, the pack reports the duplicate key but not the changed amount on the extra copy. The duplicate revenue figure still counts the extra copy's full amount, so the bridge stays correct.

**The 0.5% limit is my rule, not a standard.** I chose it and wrote it in code. A client may want a tighter or looser limit, and it should be agreed with them before the verdict is quoted. Relatedly, dropped lines within the limit give CONDITIONAL GO no matter how many lines dropped. A small-revenue shop could lose many small lines and still pass conditionally. The defect register names them either way.

**The arithmetic flag assumes no discounts or tax.** The `amount_arith_ok` test expects amount to equal qty × unit price. A business that applies line discounts would see false flags. The flag is a count only. It does not create defects and does not affect the verdict.

**Money is stored as REAL.** Amounts are floating point in the database, rounded to 2 decimals in the queries. The sample amounts are whole rupees, so nothing drifts. A client file with paisa-level amounts could show small rounding differences in the bridge.

**The reconciliation tables have no keys.** They are built with CREATE TABLE AS, so they carry no primary keys, foreign keys, or indexes. At this size that costs nothing. On a client file with millions of rows, the correlated subqueries in the monthly reconciliation would need indexes and a rewrite.

**The workbook is a snapshot with live derived columns.** The base values on the detail sheets are values from the database. The diff, total, and KPI cells are formulas over those values. Editing a base value updates the derived cells. Adding rows does not extend the formula ranges, because the ranges are fixed at build time. The verdict text, reasons, and fix list on the Verdict sheet are text from the summary, not formulas. The two embedded charts are images.

**The report and titles still say Beas Mart.** The PDF, workbook, and chart titles carry the sample shop name, the SAMPLE label, and the seed. The numbers rebuild from any files. The names do not. A client delivery needs those strings edited. The verdict banner in the PDF is also always red, even if a re-run earns GO. The text would say GO in a red box. That needs fixing before a clean client re-run is delivered.

**The checks prove the sample, not any file.** `src/checks.py` pins the sample counts, the planted list, the headline numbers, and even workbook cell addresses. On client files it fails until the expected values are updated. Worse, one check re-runs `generate_data.py` to prove determinism. On a folder holding client files, that would overwrite them with the sample. The same warning applies to the fix list's final item and the README reuse steps: never run the generator over client data. I note this here rather than hiding it, and it is first on my fix list for this pack.

**The README understates the verdict grounds.** The README and package note say the verdict is NO-GO on two grounds. The code applies three, and the stored verdict has three reasons. The duplicate keys are the third ground. The documents should say three.

**What the pack never does.** It never invents a sale, an amount, or a date. A missing line is reported as dropped, not filled in. It does not fix the migration, judge whether the legacy file itself was correct, or give accounting advice. If the legacy export was wrong, the pack faithfully validates against a wrong truth. That question belongs to the readiness audit before the move, and to the client's own books.

## 13. File structure

The repo holds 31 files including this document. One more file, the database, is local only. Every file and folder, one line each:

```
p34-post-migration-data-validation-pack/
├── DOCUMENTATION.md                  This document.
├── README.md                         Project overview, headline numbers, reproduce steps.
├── PACKAGE-NOTE.md                   The service offer: gig title, three tiers, exclusions.
├── LICENSE                           Proprietary licence. Public for viewing only.
├── .gitignore                        Excludes *.db, the recalc scratch folder, __pycache__.
├── requirements.txt                  Pinned: openpyxl, reportlab, matplotlib, numpy.
├── data/
│   ├── README.md                     Data dictionary and the planted defects, by design.
│   ├── schema.sql                    Staging and typed table definitions.
│   ├── raw/
│   │   ├── legacy_sales.csv          SAMPLE source of truth, 900 lines.
│   │   ├── migrated_sales.csv        SAMPLE target after the move, 890 lines.
│   │   └── data_manifest.json        Counts and the planted-defect list.
│   └── processed/
│       └── beas.db                   Built database. Local only, never committed.
├── sql/
│   ├── 01_rowcount_recon.sql         Rows and revenue by month, plus TOTAL.
│   ├── 02_key_coverage.sql           Dropped, duplicated, and invented keys.
│   ├── 03_value_diff.sql             Amount and qty diffs per matched key.
│   ├── 04_checksum.sql               Per-row checksum comparison.
│   └── 05_monthly_recon.sql          Rows and revenue by month and category.
├── src/
│   ├── generate_data.py              Generates the SAMPLE files, seed 34.
│   ├── load_data.py                  Validates, stages, types, checksums, runs the SQL.
│   ├── reconcile.py                  Classifies defects, applies the verdict rule.
│   ├── build_charts.py               The three charts.
│   ├── build_workbook.py             The 9-sheet workbook with live formulas.
│   ├── build_report.py               The 3-page sign-off PDF.
│   └── checks.py                     Verification suite, 455 checks.
└── outputs/
    ├── post_migration_signoff_report_SAMPLE.pdf       Sign-off report, 3 pages.
    ├── post_migration_validation_workbook_SAMPLE.xlsx Validation workbook, 9 sheets.
    ├── reconciliation_summary.json   Verdict and headline numbers, machine-readable.
    ├── defects.csv                   Defect register, 32 rows.
    ├── lineage.md                    Flow, field mapping, verdict rule.
    ├── monthly_variance.png          Legacy against migrated revenue by month.
    ├── defect_breakdown.png          The 32 defects by class.
    └── revenue_bridge.png            The money bridge chart.
```

That is the whole pack. Two files in, one verdict out, and every defect named by its key.
