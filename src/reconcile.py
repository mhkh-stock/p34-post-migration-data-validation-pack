"""P34 — reconcile: the verdict, the defect register and the lineage doc.

Reads the recon tables built by src/load_data.py and:
  * classifies every checksum mismatch by comparing the fields
    (amount / product text / date format) — so each mismatch gets
    the defect class that actually caused it;
  * builds the defect register (recon_defects) and writes
    outputs/defects.csv — one row per defect, with its key and detail;
  * applies the VERDICT RULE (in code, not asserted):
        NO-GO           if dropped revenue > 0.5% of legacy revenue,
                        OR any amount or qty differs, OR any key is
                        duplicated, OR the target invented rows, OR
                        any other field changed in the move
        CONDITIONAL GO  elif defects remain but none blocks sign-off
                        (cosmetic text/date-format defects, or dropped
                        revenue within the 0.5% limit)
        GO              otherwise (zero defects of any kind)
  * writes outputs/reconciliation_summary.json — the single source
    the workbook, the PDF and the README quote;
  * writes outputs/lineage.md — source file -> staging -> target,
    with the field mapping table.

Nothing here is typed: every number comes from the recon tables.
Usage:  python3 src/reconcile.py
"""
import calendar
import csv
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "processed" / "beas.db"
OUT = ROOT / "outputs"

# ---- the verdict rule, stated once and applied in code ----
DROPPED_REVENUE_PCT_LIMIT = 0.5   # NO-GO above this


def money(n):
    return f"PKR {n:,.0f}"


def classify_mismatch(legacy, target):
    """Which fields changed? Returns a list of (defect_class, detail),
    one per changed field — every field in the checksum is compared,
    so a changed channel/category/customer can never crash the
    classifier or slip through as "unexplained"."""
    causes = []
    if abs(legacy["line_amount_pkr"] - target["line_amount_pkr"]) > 0.01:
        causes.append(("amount_altered",
                       f"amount {money(legacy['line_amount_pkr'])} -> "
                       f"{money(target['line_amount_pkr'])}"))
    if legacy["qty"] != target["qty"]:
        causes.append(("qty_changed",
                       f"qty {legacy['qty']} -> {target['qty']}"))
    if legacy["product"] != target["product"]:
        if (len(target["product"]) < len(legacy["product"])
                and legacy["product"].startswith(target["product"])):
            causes.append(("truncated_text",
                           f"product {legacy['product']!r} -> "
                           f"{target['product']!r}"))
        else:
            causes.append(("text_changed",
                           f"product {legacy['product']!r} -> "
                           f"{target['product']!r}"))
    if legacy["sale_date"] != target["sale_date_raw"]:
        if legacy["sale_date"] == target["sale_date_iso"]:
            causes.append(("type_drift",
                           f"date {legacy['sale_date']!r} -> "
                           f"{target['sale_date_raw']!r}"))
        else:
            causes.append(("date_changed",
                           f"date {legacy['sale_date']!r} -> "
                           f"{target['sale_date_raw']!r}"))
    for field in ("order_id", "customer_id", "channel", "category"):
        if legacy[field] != target[field]:
            causes.append(("field_changed",
                           f"{field} {legacy[field]!r} -> "
                           f"{target[field]!r}"))
    if abs(legacy["unit_price_pkr"] - target["unit_price_pkr"]) > 0.01:
        causes.append(("field_changed",
                       f"unit_price_pkr {legacy['unit_price_pkr']} -> "
                       f"{target['unit_price_pkr']}"))
    if not causes:
        causes.append(("unexplained_mismatch",
                       "checksum differs but no field differs"))
    return causes


def field_mapping(facts):
    """Legacy → target column mapping. Every count and value list in
    the rules comes from the reconciliation just run, so a re-run on
    other files maps its own numbers — never typed."""
    trunc = facts["truncated_lengths"]
    trunc_note = (f"truncated to {trunc[0]} characters"
                  if len(trunc) == 1 else "truncated")
    return [
        ("sale_id", "sale_id", "Key. Copied verbatim; must be unique in target."),
        ("sale_date", "sale_date",
         f"ISO YYYY-MM-DD in legacy. {facts['type_drift']} target rows "
         f"arrived as DD/MM/YYYY text (type drift) — same day, wrong format."),
        ("order_id", "order_id", "Copied verbatim."),
        ("customer_id", "customer_id", "Copied verbatim."),
        ("channel", "channel",
         f"Copied verbatim ({' / '.join(facts['channels'])})."),
        ("product", "product",
         f"Copied verbatim. {facts['truncated']} target rows arrived "
         f"{trunc_note}."),
        ("category", "category", "Copied verbatim."),
        ("qty", "qty",
         "Copied verbatim; no qty changed in this migration."
         if facts["qty_diffs"] == 0 else
         f"Copied verbatim in principle. {facts['qty_diffs']} target "
         f"rows arrived with a different qty."),
        ("unit_price_pkr", "unit_price_pkr",
         "Copied verbatim; no price changed."
         if facts["price_diffs"] == 0 else
         f"Copied verbatim in principle. {facts['price_diffs']} target "
         f"rows arrived with a different unit price."),
        ("line_amount_pkr", "line_amount_pkr",
         f"Copied verbatim in principle. {facts['amount_diffs']} target "
         f"rows arrived with a different amount — the money defect."),
    ]


def period_label(monthly):
    """'January–June 2026' from the months actually in the data."""
    if not monthly:
        return "no months in file"
    first, last = monthly[0]["month"], monthly[-1]["month"]
    def name(m):
        return f"{calendar.month_name[int(m[5:])]} {m[:4]}"
    if first == last:
        return name(first)
    if first[:4] == last[:4]:
        return (f"{calendar.month_name[int(first[5:])]}–"
                f"{calendar.month_name[int(last[5:])]} {first[:4]}")
    return f"{name(first)} – {name(last)}"


def main():
    if not DB.exists():
        print(f"FAIL: {DB} not found — run src/load_data.py first")
        return 1
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    q = lambda sql: conn.execute(sql).fetchone()[0]

    total = dict(conn.execute(
        "SELECT * FROM recon_rowcount WHERE month = 'TOTAL'").fetchone())
    monthly = [dict(r) for r in conn.execute(
        "SELECT * FROM recon_rowcount WHERE month != 'TOTAL' ORDER BY month")]
    monthly_cat = [dict(r) for r in conn.execute(
        "SELECT * FROM recon_monthly_category ORDER BY month, category")]
    dropped = [dict(r) for r in conn.execute(
        "SELECT * FROM recon_keys WHERE status = 'dropped' ORDER BY sale_id")]
    dups = [dict(r) for r in conn.execute(
        "SELECT * FROM recon_duplicates ORDER BY sale_id")]
    extra = [dict(r) for r in conn.execute(
        "SELECT * FROM recon_extra_keys ORDER BY sale_id")]
    value_diffs = [dict(r) for r in conn.execute(
        "SELECT * FROM recon_value_diff ORDER BY sale_id")]
    mismatches = [dict(r) for r in conn.execute(
        "SELECT * FROM recon_checksum WHERE status = 'mismatch' ORDER BY sale_id")]
    n_matched = q("SELECT COUNT(*) FROM recon_checksum")
    n_match_ok = q("SELECT COUNT(*) FROM recon_checksum WHERE status = 'match'")
    n_type_drift = q("SELECT COUNT(*) FROM target_sales WHERE date_format_ok = 0")
    n_arith_bad = q("SELECT COUNT(*) FROM target_sales WHERE amount_arith_ok = 0")
    legacy_rows = q("SELECT COUNT(*) FROM legacy_sales")
    target_rows = q("SELECT COUNT(*) FROM target_sales")

    # ---- classify every checksum mismatch by its changed field ----
    defects = []
    for d in dropped:
        defects.append({
            "defect_type": "dropped_row", "sale_id": d["sale_id"],
            "month": d["month"],
            "detail": f"legacy line {d['legacy_product']!r} "
                      f"({money(d['legacy_amount_pkr'])}) never arrived",
            "revenue_impact_pkr": round(d["legacy_amount_pkr"], 2)})
    amount_diffs = [v for v in value_diffs
                    if abs(v["amount_diff_pkr"]) > 0.01]
    qty_diffs = [v for v in value_diffs if v["qty_diff"] != 0]
    for v in amount_diffs:
        defects.append({
            "defect_type": "amount_altered", "sale_id": v["sale_id"],
            "month": v["month"],
            "detail": f"amount {money(v['legacy_amount_pkr'])} -> "
                      f"{money(v['target_amount_pkr'])} "
                      f"(delta {v['amount_diff_pkr']:+,.0f})",
            "revenue_impact_pkr": round(v["amount_diff_pkr"], 2)})
    for v in qty_diffs:
        defects.append({
            "defect_type": "qty_changed", "sale_id": v["sale_id"],
            "month": v["month"],
            "detail": f"qty {v['legacy_qty']} -> {v['target_qty']}",
            "revenue_impact_pkr": 0.0})
    for dup in dups:
        extra_rev = round(dup["duplicated_amount_pkr"]
                          - dup["first_amount_pkr"], 2)
        defects.append({
            "defect_type": "duplicate_key", "sale_id": dup["sale_id"],
            "month": next(d["month"] for d in
                          conn.execute("SELECT month FROM legacy_sales "
                                       "WHERE sale_id = ?", (dup["sale_id"],))),
            "detail": f"key appears {dup['occurrences']} times in target "
                      f"(first at row {dup['first_row_no']}, last at row "
                      f"{dup['last_row_no']}); extra revenue counted: "
                      f"{money(extra_rev)}",
            "revenue_impact_pkr": extra_rev})
    for e in extra:
        defects.append({
            "defect_type": "extra_row", "sale_id": e["sale_id"],
            "month": e["month"],
            "detail": f"target line {e['target_product']!r} "
                      f"({money(e['target_amount_pkr'])}) was never in "
                      f"the legacy file",
            "revenue_impact_pkr": round(e["target_amount_pkr"], 2)})
    # checksum mismatches: classify every changed field; amount/qty
    # causes are already registered above, the rest are added here —
    # a row with BOTH an altered amount and a truncated name gets
    # both defect rows.
    for m in mismatches:
        legacy = dict(conn.execute(
            "SELECT * FROM legacy_sales WHERE sale_id = ?",
            (m["sale_id"],)).fetchone())
        target = dict(conn.execute(
            "SELECT * FROM target_sales WHERE sale_id = ? "
            "ORDER BY row_no LIMIT 1", (m["sale_id"],)).fetchone())
        for defect_type, detail in classify_mismatch(legacy, target):
            if defect_type in ("amount_altered", "qty_changed"):
                continue
            defects.append({
                "defect_type": defect_type, "sale_id": m["sale_id"],
                "month": m["month"], "detail": detail,
                "revenue_impact_pkr": 0.0})
    defects.sort(key=lambda d: (d["month"], d["defect_type"], d["sale_id"]))

    # ---- store the defect register + verdict in the DB ----
    conn.execute("DROP TABLE IF EXISTS recon_defects")
    conn.execute("""CREATE TABLE recon_defects (
        defect_type TEXT, sale_id TEXT, month TEXT,
        detail TEXT, revenue_impact_pkr REAL)""")
    conn.executemany(
        "INSERT INTO recon_defects VALUES (?, ?, ?, ?, ?)",
        [(d["defect_type"], d["sale_id"], d["month"], d["detail"],
          d["revenue_impact_pkr"]) for d in defects])

    by_class = {}
    for d in defects:
        by_class[d["defect_type"]] = by_class.get(d["defect_type"], 0) + 1
    dropped_rev = round(sum(d["legacy_amount_pkr"] for d in dropped), 2)
    dropped_pct = round(100 * dropped_rev / total["legacy_revenue_pkr"], 2)
    amount_delta_sum = round(sum(v["amount_diff_pkr"] for v in value_diffs), 2)
    dup_rev = round(sum(dup["duplicated_amount_pkr"]
                        - dup["first_amount_pkr"] for dup in dups), 2)
    extra_rev = round(sum(e["target_amount_pkr"] for e in extra), 2)
    total_abs_amount_diff = round(
        sum(abs(v["amount_diff_pkr"]) for v in value_diffs), 2)

    # ---- the verdict, computed from the numbers ----
    blocking = []
    if dropped_pct > DROPPED_REVENUE_PCT_LIMIT:
        blocking.append(
            f"dropped revenue {money(dropped_rev)} is {dropped_pct}% of "
            f"legacy revenue — above the {DROPPED_REVENUE_PCT_LIMIT}% limit")
    if amount_diffs:
        blocking.append(
            f"{len(amount_diffs)} amounts changed in the move "
            f"(total absolute difference {money(total_abs_amount_diff)})")
    if qty_diffs:
        blocking.append(f"{len(qty_diffs)} quantities changed in the move")
    if dups:
        blocking.append(
            f"{len(dups)} keys duplicated in the target — revenue counted "
            f"more than once")
    if extra:
        blocking.append(
            f"{len(extra)} target rows were never in the legacy file — "
            f"invented revenue {money(extra_rev)}")
    for cls in ("field_changed", "text_changed", "date_changed",
                "unexplained_mismatch"):
        if by_class.get(cls):
            blocking.append(
                f"{by_class[cls]} rows changed in the move "
                f"({cls.replace('_', ' ')})")
    cosmetic = [c for c in ("truncated_text", "type_drift")
                if by_class.get(c)]
    if blocking:
        verdict, reasons = "NO-GO", blocking
    elif defects:
        verdict = "CONDITIONAL GO"
        reasons = []
        if dropped:
            reasons.append(
                f"{len(dropped)} lines dropped, but dropped revenue "
                f"{money(dropped_rev)} is {dropped_pct}% of legacy "
                f"revenue — within the {DROPPED_REVENUE_PCT_LIMIT}% limit")
        if cosmetic:
            reasons.append("only cosmetic defects remain: "
                           + ", ".join(f"{by_class[c]} "
                                       f"{c.replace('_', ' ')}"
                                       for c in cosmetic))
    else:
        verdict = "GO"
        reasons = ["zero defects of any kind"]
    conn.execute("DROP TABLE IF EXISTS recon_verdict")
    conn.execute("CREATE TABLE recon_verdict (verdict TEXT, reason TEXT)")
    for r in reasons:
        conn.execute("INSERT INTO recon_verdict VALUES (?, ?)", (verdict, r))
    conn.commit()

    # ---- conditions for sign-off, computed from this run's defects ----
    fix_list = []
    if dropped:
        per_month = {}
        for d in dropped:
            per_month[d["month"]] = per_month.get(d["month"], 0) + 1
        uniform = (len(set(per_month.values())) == 1
                   and len(per_month) == len(monthly))
        note = (f" ({next(iter(per_month.values()))} per month)"
                if uniform else "")
        fix_list.append(
            f"Re-run the migration for the {len(dropped)} dropped "
            f"lines{note} and confirm all {legacy_rows} keys are "
            f"present before sign-off.")
    if amount_diffs:
        fix_list.append(
            f"Correct the {len(amount_diffs)} altered amounts to the "
            f"legacy values (or prove the legacy file wrong, line by "
            f"line, with the paper bills) — the target's amounts must "
            f"equal qty x unit_price again.")
    if qty_diffs:
        fix_list.append(
            f"Correct the {len(qty_diffs)} altered quantities to the "
            f"legacy values.")
    if dups:
        extra_copies = sum(d["occurrences"] - 1 for d in dups)
        fix_list.append(
            f"Delete the {extra_copies} duplicate target rows (keep "
            f"the first occurrence of each key) so no revenue is "
            f"counted more than once.")
    if extra:
        fix_list.append(
            f"Remove or explain the {len(extra)} target rows that "
            f"were never in the legacy file.")
    if by_class.get("type_drift"):
        fix_list.append(
            f"Re-store the {by_class['type_drift']} drifted dates as "
            f"ISO YYYY-MM-DD and re-run the type check until it "
            f"reports 0.")
    if by_class.get("truncated_text"):
        fix_list.append(
            f"Restore the {by_class['truncated_text']} truncated "
            f"product names to their full legacy text and re-run the "
            f"checksum until it reports 0 mismatches.")
    other = sum(by_class.get(c, 0) for c in
                ("field_changed", "text_changed", "date_changed",
                 "unexplained_mismatch"))
    if other:
        fix_list.append(
            f"Investigate the {other} rows whose other fields "
            f"changed in the move and restore the legacy values.")
    fix_list.append(
        "Re-run this whole pack (generate -> load -> reconcile -> "
        "checks) after the fixes and confirm the verdict reads GO.")

    facts = {
        "type_drift": n_type_drift,
        "truncated": by_class.get("truncated_text", 0),
        "amount_diffs": len(amount_diffs),
        "qty_diffs": len(qty_diffs),
        "channels": [r[0] for r in conn.execute(
            "SELECT DISTINCT channel FROM legacy_sales ORDER BY channel")],
        "price_diffs": q(
            "SELECT COUNT(*) FROM legacy_sales l JOIN target_sales t "
            "ON t.sale_id = l.sale_id AND t.row_no = (SELECT MIN(row_no) "
            "FROM target_sales WHERE sale_id = l.sale_id) "
            "WHERE ABS(t.unit_price_pkr - l.unit_price_pkr) > 0.01"),
        "truncated_lengths": sorted({
            len(dict(conn.execute(
                "SELECT product FROM target_sales WHERE sale_id = ? "
                "ORDER BY row_no LIMIT 1", (d["sale_id"],)).fetchone())
                ["product"])
            for d in defects if d["defect_type"] == "truncated_text"}),
    }

    summary = {
        "project": "P34 — Post-Migration Data Validation Pack",
        "client_sample": "Beas Mart — fictional general store, Faisalabad (SAMPLE data)",
        "period": period_label(monthly),
        "generated_from": "data/processed/beas.db (seed 34, deterministic)",
        "companion": "P29 audited this move BEFORE it happened (readiness). "
                     "P34 validates AFTER it happened (did anything break?).",
        "verdict": verdict,
        "verdict_rule": {
            "no_go_if": "dropped revenue > 0.5% of legacy revenue, OR any "
                        "amount or qty differs, OR any key is duplicated, "
                        "OR the target invented rows, OR any other field "
                        "changed",
            "conditional_go_if": "defects remain but none blocks sign-off "
                                "(cosmetic text/date-format defects, or "
                                "dropped revenue within the 0.5% limit)",
            "go_if": "zero defects of any kind",
            "dropped_revenue_pct_limit": DROPPED_REVENUE_PCT_LIMIT,
        },
        "verdict_reasons": reasons,
        "counts": {
            "legacy_rows": legacy_rows,
            "migrated_rows": target_rows,
            "matched_keys": n_matched,
            "checksum_match": n_match_ok,
            "checksum_mismatch": len(mismatches),
            "dropped_keys": len(dropped),
            "duplicate_keys": len(dups),
            "extra_keys": len(extra),
            "amount_diffs": len(amount_diffs),
            "qty_diffs": len(qty_diffs),
            "type_drift_rows": n_type_drift,
            "amount_arith_failures": n_arith_bad,
            "total_defects": len(defects),
        },
        "defects_by_class": by_class,
        "revenue": {
            "legacy_revenue_pkr": total["legacy_revenue_pkr"],
            "migrated_revenue_pkr": total["target_revenue_pkr"],
            "revenue_diff_pkr": total["revenue_diff_pkr"],
            "revenue_diff_pct": total["revenue_diff_pct"],
            "dropped_revenue_pkr": dropped_rev,
            "dropped_revenue_pct": dropped_pct,
            "amount_delta_sum_pkr": amount_delta_sum,
            "total_abs_amount_diff_pkr": total_abs_amount_diff,
            "duplicate_revenue_pkr": dup_rev,
            "extra_revenue_pkr": extra_rev,
        },
        "monthly": monthly,
        "monthly_category": monthly_cat,
        "dropped_keys": dropped,
        "duplicate_keys": dups,
        "extra_keys": extra,
        "value_diffs": value_diffs,
        "checksum_mismatches": [
            {"sale_id": m["sale_id"], "month": m["month"],
             "legacy_hash": m["legacy_hash"][:12],
             "target_hash": m["target_hash"][:12]}
            for m in mismatches],
        "defects": defects,
        "fix_list": fix_list,
    }

    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "reconciliation_summary.json", "w") as f:
        json.dump(summary, f, indent=2)
    with open(OUT / "defects.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["defect_type", "sale_id", "month",
                                          "detail", "revenue_impact_pkr"])
        w.writeheader()
        w.writerows(defects)

    # ---- lineage doc ----
    lines = [
        "# P34 — Lineage: Beas Mart post-migration validation (SAMPLE)",
        "",
        "Every number in the sign-off report traces back to one of two",
        "files. Nothing is typed, nothing is guessed.",
        "",
        "## Flow",
        "",
        "```",
        f"data/raw/legacy_sales.csv ({legacy_rows} lines, the source of truth)",
        "        │  src/load_data.py — verbatim into staging_legacy,",
        "        │  typed into legacy_sales (checksum per row)",
        "        ▼",
        "legacy_sales ──┐",
        "               ├─ sql/01_rowcount_recon.sql  → recon_rowcount",
        f"data/raw/migrated_sales.csv ({target_rows} lines, after the move)  │",
        "        │  src/load_data.py — verbatim into staging_target,",
        "        │  typed into target_sales (checksum + format flags)",
        "        ▼",
        "target_sales ──┤─ sql/02_key_coverage.sql   → recon_keys, "
        "recon_duplicates",
        "               ├─ sql/03_value_diff.sql     → recon_value_diff",
        "               ├─ sql/04_checksum.sql       → recon_checksum",
        "               └─ sql/05_monthly_recon.sql  → recon_monthly_category",
        "                        │",
        "                        ▼",
        "               src/reconcile.py → verdict + defect register",
        "                        │",
        "                        ▼",
        "               workbook + sign-off PDF (this pack)",
        "```",
        "",
        "## Field mapping — legacy → target",
        "",
        "| Legacy column | Target column | Rule / what happened |",
        "|---|---|---|",
    ]
    for src_col, tgt_col, rule in field_mapping(facts):
        lines.append(f"| `{src_col}` | `{tgt_col}` | {rule} |")
    lines += [
        "",
        "## What is deliberately NOT carried over",
        "",
        "- Nothing is dropped by design: every legacy column has a target "
        "column, and every legacy key should have a target row. The "
        f"{len(dropped)} dropped keys are defects, not design — they are "
        "in the defect register, not in a mapping exclusion.",
        "- The target's duplicate rows are not a mapping choice either: "
        "the key `sale_id` must be unique in the target, and the "
        f"{len(dups)} duplicates are defects to delete, not rows to keep.",
        f"- Target rows with no legacy key ({len(extra)} in this run) are "
        "invented rows — defects to remove or explain, never kept "
        "silently.",
        "",
        "## How to trace a number",
        "",
        f"- Legacy revenue {money(total['legacy_revenue_pkr'])}: "
        f"SUM(line_amount_pkr) over legacy_sales ({legacy_rows} rows).",
        f"- Migrated revenue {money(total['target_revenue_pkr'])}: "
        f"SUM(line_amount_pkr) over target_sales ({target_rows} rows, "
        "duplicates included).",
        f"- The gap {money(total['revenue_diff_pkr'])} decomposes exactly: "
        f"− dropped {money(dropped_rev)} + amount deltas "
        f"{money(amount_delta_sum)} + duplicate copies "
        f"{money(dup_rev)} + invented rows {money(extra_rev)}.",
        "- Every defect in outputs/defects.csv names its sale_id, so any "
        "row in the workbook or the PDF can be found again in the raw files.",
        "",
        "## Verdict rule (applied in src/reconcile.py)",
        "",
        f"- **NO-GO** if dropped revenue > {DROPPED_REVENUE_PCT_LIMIT}% of "
        "legacy revenue, OR any amount or qty differs, OR any key is "
        "duplicated, OR the target invented rows, OR any other field "
        "changed.",
        "- **CONDITIONAL GO** if defects remain but none blocks sign-off "
        "(cosmetic text/date-format defects, or dropped revenue within "
        "the limit).",
        "- **GO** if zero defects of any kind.",
        "",
        f"This dataset's verdict is **{verdict}** — see the reasons in "
        "outputs/reconciliation_summary.json.",
    ]
    (OUT / "lineage.md").write_text("\n".join(lines) + "\n")
    conn.close()

    print(f"verdict: {verdict}")
    for r in reasons:
        print(f"  - {r}")
    print(f"legacy {legacy_rows} rows {money(total['legacy_revenue_pkr'])} | "
          f"target {target_rows} rows {money(total['target_revenue_pkr'])} | "
          f"diff {money(total['revenue_diff_pkr'])}")
    print(f"defects: {len(defects)} total — {by_class}")
    print("wrote outputs/reconciliation_summary.json, outputs/defects.csv, "
          "outputs/lineage.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
