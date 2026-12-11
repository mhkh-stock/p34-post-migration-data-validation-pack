# P34 — Package Note (Fiverr-ready)

**Gig title:** I will validate your data migration — prove nothing broke, with a sign-off report

**What the client gets:** a post-migration validation pack that
proves, row by row and rupee by rupee, whether the move broke
anything: a row-count reconciliation by month and by category, a
key-coverage check (which legacy keys are missing, which appear
more than once, and which target rows were invented), a value-diff on amount and quantity per matched key, a
per-row checksum comparison, null and type checks, a duplicate-key
check, a lineage document (source file → staging → target, with the
field mapping table), and a verdict — GO / CONDITIONAL GO / NO-GO —
computed by a rule written in code, not asserted. Under it: a SQLite
database built from their two files (legacy export + migrated file),
five SQL reconciliation queries they keep, a live-formula Excel
workbook (Verdict + rowcount + month × category + key coverage +
value diffs + checksum + the full defect register + lineage), a
3-page sign-off report PDF they can forward to the manager who
has to approve the new system, and three charts (monthly variance,
defect breakdown, the money bridge). Delivered as a GitHub repo
they can re-run themselves after the next migration.

**Honest note (in the repo, stated plainly):** this is a sample
delivery on synthetic data — a fictional general store in
Faisalabad, 900 legacy sale lines, Jan–Jun 2026, legacy revenue
PKR 9,584,680. The skill and the method are real, the business is
not. The 32 defects in the sample were planted on purpose so the
reconciliation could be proven against them: 12 dropped rows
(2 per month), 8 altered amounts, 6 truncated product names,
2 duplicate keys, 4 dates stored as DD/MM/YYYY text. The pack
re-found exactly those 32 — no more, no fewer — and the verdict
came out NO-GO on two independent grounds: dropped revenue
PKR 91,724 is 0.96% of legacy revenue (above the 0.5% limit) and
8 amounts changed. The money bridge closes to the rupee: legacy
PKR 9,584,680 − dropped PKR 91,724 + amount deltas PKR −1,985 +
duplicate copies PKR 8,964 = migrated PKR 9,499,935.

## Tiers (Hashir's band)

| Tier | Price | Delivery | Includes |
|---|---|---|---|
| Basic | $20 | 2 days | The verdict on one page: row-count + revenue reconciliation by month, the defect register by class, and the GO / CONDITIONAL GO / NO-GO verdict with its reasons, as a live-formula Excel workbook + the 3-page sign-off report PDF |
| Standard | $65 | 4 days | Everything in Basic + the SQLite database built from their legacy export and migrated file, the five SQL reconciliation queries (row counts, key coverage, value diffs, per-row checksum, month × category), the full workbook (Verdict + rowcount + month × category + key coverage + value diffs + checksum + defect register + lineage), the three charts, the lineage document, the data-quality checks as code |
| Premium | $140 | 6 days | Everything in Standard + a re-run after they fix and re-migrate (the pack re-validates the fixed files and confirms the verdict flips to GO), a one-page handover note for their team on how to run the checks themselves after the next migration, 1 revision round |

**What's NOT included:** the client's data itself (this service
validates the legacy export and migrated file they share — a sample
of each is enough to start); fixing their migration (this service
finds and names every defect with its key so their team fixes it —
the re-run in Premium proves the fix); the migration itself (this
service validates after the move — the companion readiness audit,
P29, covers the move before it happens); accounting or tax advice
(this service reports revenue as the files state it — the books
stay with their accountant).

**Delivery time note:** counts from the day the client shares the
legacy export and the migrated file, not from order placement.

**Proof this service works:** this repo's SAMPLE — 900 legacy
rows, 890 migrated rows, legacy revenue PKR 9,584,680, migrated
PKR 9,499,935, gap PKR −84,745 (−0.88%) decomposed to the rupee,
12 dropped keys (2 per month), 8 amount diffs (total absolute
difference PKR 4,145), 18 checksum mismatches of 888 matched keys,
32 defects found and every one named by sale_id, worst month May
−1.25%, April's row count looking complete (150 = 150) while still
losing PKR 15,714 — caught because the pack reconciles money, not
just rows — a verified 3-page sign-off PDF, a workbook whose
formulas were recalculated in LibreOffice with zero error values
(including the MAXIFS/MINIFS/AGGREGATE lookups), and a full
verification suite passing (455 checks).
