# P34 — Lineage: Beas Mart post-migration validation (SAMPLE)

Every number in the sign-off report traces back to one of two
files. Nothing is typed, nothing is guessed.

## Flow

```
data/raw/legacy_sales.csv (900 lines, the source of truth)
        │  src/load_data.py — verbatim into staging_legacy,
        │  typed into legacy_sales (checksum per row)
        ▼
legacy_sales ──┐
               ├─ sql/01_rowcount_recon.sql  → recon_rowcount
data/raw/migrated_sales.csv (890 lines, after the move)  │
        │  src/load_data.py — verbatim into staging_target,
        │  typed into target_sales (checksum + format flags)
        ▼
target_sales ──┤─ sql/02_key_coverage.sql   → recon_keys, recon_duplicates
               ├─ sql/03_value_diff.sql     → recon_value_diff
               ├─ sql/04_checksum.sql       → recon_checksum
               └─ sql/05_monthly_recon.sql  → recon_monthly_category
                        │
                        ▼
               src/reconcile.py → verdict + defect register
                        │
                        ▼
               workbook + sign-off PDF (this pack)
```

## Field mapping — legacy → target

| Legacy column | Target column | Rule / what happened |
|---|---|---|
| `sale_id` | `sale_id` | Key. Copied verbatim; must be unique in target. |
| `sale_date` | `sale_date` | ISO YYYY-MM-DD in legacy. 4 target rows arrived as DD/MM/YYYY text (type drift) — same day, wrong format. |
| `order_id` | `order_id` | Copied verbatim. |
| `customer_id` | `customer_id` | Copied verbatim. |
| `channel` | `channel` | Copied verbatim (Online / Store / WhatsApp). |
| `product` | `product` | Copied verbatim. 6 target rows arrived truncated. |
| `category` | `category` | Copied verbatim. |
| `qty` | `qty` | Copied verbatim; no qty changed in this migration. |
| `unit_price_pkr` | `unit_price_pkr` | Copied verbatim; no price changed. |
| `line_amount_pkr` | `line_amount_pkr` | Copied verbatim in principle. 8 target rows arrived with a different amount — the money defect. |

## What is deliberately NOT carried over

- Nothing is dropped by design: every legacy column has a target column, and every legacy key should have a target row. The 12 dropped keys are defects, not design — they are in the defect register, not in a mapping exclusion.
- The target's duplicate rows are not a mapping choice either: the key `sale_id` must be unique in the target, and the 2 duplicates are defects to delete, not rows to keep.
- Target rows with no legacy key (0 in this run) are invented rows — defects to remove or explain, never kept silently.

## How to trace a number

- Legacy revenue PKR 9,584,680: SUM(line_amount_pkr) over legacy_sales (900 rows).
- Migrated revenue PKR 9,499,935: SUM(line_amount_pkr) over target_sales (890 rows, duplicates included).
- The gap PKR -84,745 decomposes exactly: − dropped PKR 91,724 + amount deltas PKR -1,985 + duplicate copies PKR 8,964 + invented rows PKR 0.
- Every defect in outputs/defects.csv names its sale_id, so any row in the workbook or the PDF can be found again in the raw files.

## Verdict rule (applied in src/reconcile.py)

- **NO-GO** if dropped revenue > 0.5% of legacy revenue, OR any amount or qty differs, OR any key is duplicated, OR the target invented rows, OR any other field changed.
- **CONDITIONAL GO** if defects remain but none blocks sign-off (cosmetic text/date-format defects, or dropped revenue within the limit).
- **GO** if zero defects of any kind.

This dataset's verdict is **NO-GO** — see the reasons in outputs/reconciliation_summary.json.
