# P34 — Post-Migration Data Validation Pack: did anything break when we moved systems?

**Client (SAMPLE):** Beas Mart, Faisalabad — general store that
has JUST moved its sales system from the legacy export to a new
platform · **Validation date:** 28 Nov 2026 · **Status: SAMPLE delivery on synthetic data**
**Tools:** SQL (SQLite) · Python (reconciliation + verdict) · Excel (live formulas, MAXIFS/MINIFS/AGGREGATE)
**Deliverable:** `outputs/post_migration_signoff_report_SAMPLE.pdf` (3 pages) +
`outputs/post_migration_validation_workbook_SAMPLE.xlsx` +
`outputs/lineage.md` — a GO / CONDITIONAL GO / NO-GO verdict with
every defect named by its key

> ⚠️ **What this is and is not.** Beas Mart, the customers, the
> products and the 900 sale lines are synthetic SAMPLE data,
> generated in this repo with a fixed seed — not a real shop's
> books. What is real is the method: the same two-file
> reconciliation, the same per-row checksum, the same verdict rule
> run unchanged on the client's real legacy export and migrated
> file, and every number in the pack is recomputed from the loaded
> data, never typed. The 32 defects in the sample were planted on
> purpose so the reconciliation could be proven against them — the
> pack re-found exactly those 32, no more, no fewer.

## P29 vs P34 — the companion, not a repeat

P29 audited the move **BEFORE** it happened: readiness, column
mapping, quarantine — "Will anything break when we move systems?"
P34 starts where P29 ends. It validates **AFTER** the move has
happened, and the client pays to prove nothing broke: "Did anything
break when we moved systems?" P29's question is about the future; P34's is
about the past, and it is answered with evidence, not a plan —
two files, compared row by row and rupee by rupee, with a verdict
that comes out of code. A shop that ran P29 before the move runs
P34 after it; a shop that skipped P29 starts here.

## Business question it answers

> "Will anything break — did anything break — when we moved systems?"

A shop that has just changed its sales system does not want a
dashboard — it wants to know whether the new system opens on
Monday with the right sales, the right amounts and the right
dates. This delivery answers it with a reconciliation of every
row and every rupee, a defect register that names each broken row
by its key, and a verdict: **NO-GO** — the move lost 12 lines,
changed 8 amounts and counted 2 lines twice. Fix, re-run,
re-validate.

## The method (plainly stated)

**Ingest:** 2 SAMPLE files — `legacy_sales.csv` (900 lines, the
source of truth) and `migrated_sales.csv` (890 lines, after the
move) — loaded verbatim into staging, then typed into
`legacy_sales` and `target_sales`. A per-row checksum (sha256 of
the canonical field string) is stored on both tables, so a row
that changed in any field fails the comparison in
`sql/04_checksum.sql`.

**Reconcile:** five SQL queries the client keeps —
`01_rowcount_recon.sql` (rows + revenue by month),
`02_key_coverage.sql` (which keys are missing, which are doubled, which were invented),
`03_value_diff.sql` (amount/qty per matched key),
`04_checksum.sql` (per-row hash comparison),
`05_monthly_recon.sql` (month × category, so a gap that hides in
a monthly total shows up on the shelf that lost it).

**Classify:** `src/reconcile.py` compares the fields of every
checksum mismatch and assigns the defect class that actually
caused it (amount / text / date) — so the register says what
broke, not just that something broke.

**Verdict (the rule, written in code):** NO-GO if dropped revenue
exceeds 0.5% of legacy revenue, OR any amount or quantity differs,
OR any key is duplicated, OR the target invented rows that were
never in the legacy file, OR any other field changed;
CONDITIONAL GO if defects remain but none blocks sign-off
(cosmetic text/date-format defects, or dropped revenue within
the limit); GO only on zero defects.
This dataset hits two NO-GO grounds at once, so the verdict is
NO-GO — computed, not asserted.

**Limits, stated upfront:** this is SAMPLE data — a fictional
store, Jan–Jun 2026 sales only, and the defect mix here is the set
this sample was built to show (12 dropped, 8 amounts, 6 truncated,
2 duplicates, 4 date drifts). A real move has its own tables and
its own defect mix; the scripts take the client's two files as
inputs. The pack never invents a sale, an amount or a date — a
missing line is reported as dropped, not filled in.

## What is inside

| File | What it does |
|---|---|
| `outputs/post_migration_signoff_report_SAMPLE.pdf` | The deliverable: 3-page sign-off report — verdict, headline numbers, monthly recon, defect classes, the money bridge, conditions for sign-off |
| `outputs/post_migration_validation_workbook_SAMPLE.xlsx` | The deliverable: Verdict (live KPIs, MAXIFS/MINIFS/AGGREGATE) + Rowcount Recon + Monthly x Category + Key Coverage + Value Diffs + Checksum + Defects (32 rows) + Lineage + Data Dictionary |
| `outputs/reconciliation_summary.json` | Machine-readable verdict + all headline numbers |
| `outputs/defects.csv` | One row per defect: type, sale_id, month, detail, revenue impact |
| `outputs/lineage.md` | Lineage doc: flow + field mapping table + what is deliberately not carried over |
| `outputs/monthly_variance.png` | Legacy vs migrated revenue by month, variance % labelled |
| `outputs/defect_breakdown.png` | The 32 defects by class |
| `outputs/revenue_bridge.png` | The money bridge: legacy − dropped + deltas + duplicates = migrated |
| `data/raw/legacy_sales.csv` (900 lines) | The source of truth, Jan–Jun 2026 |
| `data/raw/migrated_sales.csv` (890 lines) | The target after the move, with the planted defects |
| `data/raw/data_manifest.json` | Counts + the planted-defect list the checks verify against |
| `data/processed/beas.db` | The built database: staging + typed + recon tables (NOT committed; rebuilds from the scripts) |
| `data/README.md` | Data dictionary + the planted defects, by design |
| `data/schema.sql` | Staging + typed tables (staging_legacy, staging_target, legacy_sales, target_sales) |
| `sql/01_rowcount_recon.sql` | Row-count + revenue reconciliation by month |
| `sql/02_key_coverage.sql` | Dropped keys + duplicate keys + invented rows |
| `sql/03_value_diff.sql` | Amount/qty diffs per matched key |
| `sql/04_checksum.sql` | Per-row checksum comparison |
| `sql/05_monthly_recon.sql` | Monthly reconciliation by month × category |
| `src/generate_data.py` | Generates the 2 SAMPLE files (seed 34, deterministic) |
| `src/load_data.py` | Loads the files into SQLite, builds the recon tables |
| `src/reconcile.py` | Classifies defects, applies the verdict rule, writes the summary + lineage |
| `src/build_charts.py` | The 3 charts |
| `src/build_workbook.py` | Builds the workbook: 9 sheets, live formulas incl. _xlfn. MAXIFS/MINIFS/AGGREGATE |
| `src/build_report.py` | Builds the 3-page sign-off PDF |
| `src/checks.py` | Verification suite — 455 automated checks, all passing (incl. LibreOffice recalc) |
| `requirements.txt` | Pinned: `openpyxl==3.1.2`, `reportlab==5.0.1`, `matplotlib==3.8.4`, `numpy==1.26.4` (Python 3.12) |

## How it fits together

```
data/raw/legacy_sales.csv (900) ──▶ staging_legacy ──▶ legacy_sales (900)
data/raw/migrated_sales.csv (890) ──▶ staging_target ──▶ target_sales (890)
        (src/load_data.py: load -> type -> checksum, data/schema.sql)
                                  │
                                  ▼
               sql/01_rowcount_recon.sql ──▶ recon_rowcount (6 months + TOTAL)
               sql/02_key_coverage.sql   ──▶ recon_keys (900) + recon_duplicates (2) + recon_extra_keys (0)
               sql/03_value_diff.sql     ──▶ recon_value_diff (8)
               sql/04_checksum.sql       ──▶ recon_checksum (888 matched)
               sql/05_monthly_recon.sql  ──▶ recon_monthly_category (30)
                                  │
                                  ▼
               src/reconcile.py ──▶ verdict (NO-GO) + defects (32)
                                  │   + reconciliation_summary.json + lineage.md
                                  ▼
               src/build_charts.py ──▶ 3 charts -> outputs/
               src/build_workbook.py ──▶ post_migration_validation_workbook_SAMPLE.xlsx
               src/build_report.py   ──▶ post_migration_signoff_report_SAMPLE.pdf (3 pages)
                                  ▲ src/checks.py verifies all of it (incl. LibreOffice recalc)
```

## Headline numbers (SAMPLE — Beas Mart, Jan–Jun 2026)

- **900 legacy rows → 890 migrated rows · 12 dropped · 2 duplicated · verdict NO-GO**
- **Legacy revenue PKR 9,584,680 → migrated PKR 9,499,935 — gap PKR −84,745 (−0.88%)**
- **Dropped revenue PKR 91,724 = 0.96% of legacy revenue — above the 0.5% limit**
- **8 amounts changed — total absolute difference PKR 4,145 (net delta PKR −1,985)**
- **18 of 888 matched keys fail the checksum (870 match)**
- **32 defects found — 12 dropped, 8 amount, 6 truncated, 4 type drift, 2 duplicate**

## The money bridge — where the PKR 84,745 went

| Step | PKR | Running total |
|---|---|---|
| Legacy revenue | 9,584,680 | 9,584,680 |
| Dropped — 12 lines never arrived | −91,724 | 9,492,956 |
| Amount deltas — 8 lines changed (net) | −1,985 | 9,490,971 |
| Duplicate copies — 2 extra copies | +8,964 | 9,499,935 |
| **Migrated revenue** | | **9,499,935** |

The bridge closes to the rupee: every rupee of the gap is
explained, not just measured.

## Monthly reconciliation

| Month | Legacy rows | Target rows | Legacy revenue (PKR) | Target revenue (PKR) | Variance |
|---|---|---|---|---|---|
| January | 148 | 146 | 1,598,285 | 1,578,832 | −1.22% |
| February | 152 | 150 | 1,622,915 | 1,608,381 | −0.90% |
| March | 150 | 148 | 1,414,303 | 1,405,936 | −0.59% |
| April | 150 | 150 | 1,511,148 | 1,495,434 | −1.04% |
| May | 150 | 148 | 1,821,945 | 1,799,099 | −1.25% |
| June | 150 | 148 | 1,616,084 | 1,612,253 | −0.24% |
| **Total** | **900** | **890** | **9,584,680** | **9,499,935** | **−0.88%** |

Every month is short. May is worst (−1.25%, PKR 22,846); June is
best (−0.24%). April is the trap: its row count looks complete
(150 = 150) and it still lost PKR 15,714 — both duplicate keys
sit in April and mask the 2 dropped lines. Row counts alone
would have passed April; money would not.

## Defects by class

| Class | Count | What it means |
|---|---|---|
| Dropped rows | 12 | Legacy lines that never arrived — the money is missing (2 per month) |
| Amount altered | 8 | Migrated amount differs from legacy — the money is wrong |
| Truncated text | 6 | Product names cut to at most 12 characters — cosmetic, fix and re-run |
| Duplicate keys | 2 | Key appears twice — revenue counted twice (both in April) |
| Type drift | 4 | Dates stored as DD/MM/YYYY text — cosmetic, fix and re-run |
| **Total** | **32** | Every one named by sale_id in `outputs/defects.csv` |

Electronics lost the most revenue (PKR 40,391), then Home &
Kitchen (PKR 27,625). No quantity changed anywhere — the
quantity column survived the move intact; only amounts, names
and date formats did not.

## Conditions for sign-off

1. **Re-run the migration for the 12 dropped lines** (2 per month) and confirm all 900 keys are present before sign-off.
2. **Correct the 8 altered amounts to the legacy values** (or prove the legacy file wrong, line by line, with the paper bills) — the target's amounts must equal qty × unit_price again.
3. **Delete the 2 duplicate target rows** (keep the first occurrence of each key) so no revenue is counted more than once.
4. **Re-store the 4 drifted dates as ISO YYYY-MM-DD** and re-run the type check until it reports 0.
5. **Restore the 6 truncated product names to their full legacy text** and re-run the checksum until it reports 0 mismatches.
6. **Re-run this whole pack** (generate → load → reconcile → checks) after the fixes and confirm the verdict reads GO.

## Same logic, four ways — and they must agree

The headline numbers exist in four forms: the two CSVs, the SQL
database, the workbook's formulas, and the report PDF.
`src/checks.py` recomputes all of them from the raw files
independently and compares them — a mistake in any one shows up
as a failure — including an independent re-implementation of the
whole reconciliation (row counts, key coverage, value diffs,
checksums, the verdict rule) that must reproduce the defect
register row for row, and a check that the re-found defects are
exactly the planted list in `data_manifest.json`. The workbook's
formulas were also recalculated in LibreOffice: every total
matches the recompute exactly, including the `_xlfn.`-prefixed
MAXIFS/MINIFS/AGGREGATE lookups, with zero error values.

## Reproduce it (2 minutes)

```bash
pip install -r requirements.txt
python3 src/generate_data.py   # 2 SAMPLE files -> data/raw/
python3 src/load_data.py       # staging -> typed -> recon tables -> data/processed/beas.db
python3 src/reconcile.py       # verdict + defect register -> outputs/
python3 src/build_charts.py    # 3 charts -> outputs/
python3 src/build_workbook.py  # outputs/post_migration_validation_workbook_SAMPLE.xlsx
python3 src/build_report.py    # outputs/post_migration_signoff_report_SAMPLE.pdf (3 pages)
python3 src/checks.py          # verification suite — expect all passing
```

To reuse it for a real client: put their legacy export and migrated
file in place of the demo files (same column names, or update
`data/schema.sql` to their names) and re-run steps 2–7 — the
defect register, the verdict, the workbook and the PDF rebuild
themselves from the new rows, and the five SQL queries in `sql/`
stay with the client for the next migration. The `.db` file is
never committed; it rebuilds from the scripts.
