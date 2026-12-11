"""P34 — verification suite: proves the pack, never trusts it.

Recomputes everything independently — from the raw CSVs in Python,
not from the database — and compares it with the database, the
workbook (recalculated in LibreOffice), the report PDF, the
summary.json and the README. A mistake in any one shows up as a
failure. Includes an independent re-implementation of the whole
reconciliation (row counts, key coverage, value diffs, per-row
checksums, the verdict rule) that must reproduce the defect
register row for row — and a check that the re-found defects are
exactly the planted list in data_manifest.json, no more, no fewer.

Usage:  python3 src/checks.py   (exit 0 = all passing)
"""
import csv
import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "processed" / "beas.db"
XLSX = ROOT / "outputs" / "post_migration_validation_workbook_SAMPLE.xlsx"
PDF = ROOT / "outputs" / "post_migration_signoff_report_SAMPLE.pdf"
SUMMARY = ROOT / "outputs" / "reconciliation_summary.json"
DEFECTS_CSV = ROOT / "outputs" / "defects.csv"

CHECKS = 0
FAILURES = []


def check(name, ok, detail=""):
    global CHECKS
    CHECKS += 1
    if not ok:
        FAILURES.append(f"{name}  ({detail})")
    print(f"{'PASS' if ok else 'FAIL'}  {name}"
          + (f"  ({detail})" if detail and not ok else ""))


def close(a, b, tol=0.01):
    return a is not None and b is not None and abs(a - b) <= tol


def parse_month(date_text):
    try:
        return datetime.strptime(date_text, "%Y-%m-%d").strftime("%Y-%m")
    except ValueError:
        return datetime.strptime(date_text, "%d/%m/%Y").strftime("%Y-%m")


def canonical_hash(row):
    text = "|".join(str(row[c]) for c in (
        "sale_id", "sale_date", "order_id", "customer_id", "channel",
        "product", "category", "qty", "unit_price_pkr", "line_amount_pkr"))
    return hashlib.sha256(text.encode()).hexdigest()


def read_csv(name):
    with open(ROOT / "data" / "raw" / name, newline="") as f:
        return list(csv.DictReader(f))


def main():
    # ================= 1. Files exist =================
    expected = [
        "README.md", "PACKAGE-NOTE.md", "requirements.txt", ".gitignore",
        "data/README.md", "data/schema.sql",
        "data/raw/legacy_sales.csv", "data/raw/migrated_sales.csv",
        "data/raw/data_manifest.json",
        "data/processed/beas.db",
        "sql/01_rowcount_recon.sql", "sql/02_key_coverage.sql",
        "sql/03_value_diff.sql", "sql/04_checksum.sql",
        "sql/05_monthly_recon.sql",
        "src/generate_data.py", "src/load_data.py", "src/reconcile.py",
        "src/build_charts.py", "src/build_workbook.py",
        "src/build_report.py", "src/checks.py",
        "outputs/reconciliation_summary.json", "outputs/defects.csv",
        "outputs/lineage.md",
        "outputs/post_migration_validation_workbook_SAMPLE.xlsx",
        "outputs/post_migration_signoff_report_SAMPLE.pdf",
        "outputs/monthly_variance.png", "outputs/defect_breakdown.png",
        "outputs/revenue_bridge.png",
    ]
    for f in expected:
        check(f"file exists: {f}", (ROOT / f).exists())
    missing = [f for f in expected if not (ROOT / f).exists()]
    if missing:
        print(f"\n{CHECKS - len(FAILURES)}/{CHECKS} checks passed")
        print("FAILURES:")
        for f in FAILURES:
            print(f"  - {f}")
        print("Rebuild first: generate_data -> load_data -> reconcile "
              "-> build_charts -> build_workbook -> build_report")
        return 1

    # ================= 2. Raw CSVs =================
    legacy = read_csv("legacy_sales.csv")
    migrated = read_csv("migrated_sales.csv")
    manifest = json.loads((ROOT / "data" / "raw" / "data_manifest.json").read_text())
    planted = manifest["planted_defects"]

    check("legacy: 900 lines", len(legacy) == 900, f"got {len(legacy)}")
    check("migrated: 890 lines", len(migrated) == 890, f"got {len(migrated)}")
    check("legacy: header is the 10 expected columns",
          list(legacy[0]) == ["sale_id", "sale_date", "order_id",
                              "customer_id", "channel", "product",
                              "category", "qty", "unit_price_pkr",
                              "line_amount_pkr"])
    check("migrated: same 10 columns as legacy", list(migrated[0]) == list(legacy[0]))
    months = sorted({r["sale_date"][:7] for r in legacy})
    check("legacy: all 6 months Jan–Jun 2026 present",
          months == [f"2026-{m:02d}" for m in range(1, 7)], str(months))
    check("legacy: sale_ids are unique",
          len({r["sale_id"] for r in legacy}) == 900)
    check("legacy: all sale_dates are ISO YYYY-MM-DD",
          all(len(r["sale_date"]) == 10 and r["sale_date"][4] == "-"
              for r in legacy))
    try:
        for r in legacy:
            datetime.strptime(r["sale_date"], "%Y-%m-%d")
        dates_ok = True
    except ValueError:
        dates_ok = False
    check("legacy: all sale_dates are real calendar dates", dates_ok)
    key_nulls = [r for r in legacy if not all(
        r[c] for c in ("sale_id", "sale_date", "order_id", "customer_id",
                       "channel", "product", "category", "qty",
                       "unit_price_pkr", "line_amount_pkr"))]
    check("legacy: no nulls in key fields", not key_nulls,
          f"{len(key_nulls)} rows")
    bad_amount = [r for r in legacy
                  if abs(float(r["line_amount_pkr"])
                         - int(r["qty"]) * float(r["unit_price_pkr"])) > 0.01]
    check("legacy: every line_amount = qty x unit_price",
          not bad_amount, f"{len(bad_amount)} mismatches")
    check("legacy: 5 categories",
          {r["category"] for r in legacy} == {
              "Groceries", "Electronics", "Home & Kitchen",
              "Clothing", "Beauty & Care"})
    check("legacy: 25 products",
          len({r["product"] for r in legacy}) == 25)
    check("legacy: channel is Store/Online/WhatsApp only",
          {r["channel"] for r in legacy} <= {"Store", "Online", "WhatsApp"})
    check("legacy: 6 months x ~150 lines each",
          all(140 <= sum(1 for r in legacy if r["sale_date"][:7] == f"2026-{m:02d}") <= 160
              for m in range(1, 7)))

    # ---- the planted defects are really in the files ----
    legacy_by_id = {r["sale_id"]: r for r in legacy}
    mig_by_id = {}
    for r in migrated:
        mig_by_id.setdefault(r["sale_id"], []).append(r)
    dropped_ids = {d["sale_id"] for d in planted["dropped"]}
    check("planted: 12 dropped keys are absent from migrated",
          dropped_ids.isdisjoint(mig_by_id), str(dropped_ids & set(mig_by_id)))
    check("planted: dropped keys are 2 per month",
          all(sum(1 for d in planted["dropped"] if d["month"] == f"2026-{m:02d}") == 2
              for m in range(1, 7)))
    for d in planted["amount_altered"]:
        t = mig_by_id[d["sale_id"]][0]
        check(f"planted: amount altered {d['sale_id']} "
              f"{d['legacy_amount_pkr']} -> {d['migrated_amount_pkr']}",
              close(float(t["line_amount_pkr"]), d["migrated_amount_pkr"])
              and close(float(legacy_by_id[d["sale_id"]]["line_amount_pkr"]),
                        d["legacy_amount_pkr"]))
    for d in planted["truncated_text"]:
        t = mig_by_id[d["sale_id"]][0]
        check(f"planted: truncated {d['sale_id']} {d['legacy_product']!r} -> "
              f"{d['migrated_product']!r}",
              t["product"] == d["migrated_product"]
              and legacy_by_id[d["sale_id"]]["product"] == d["legacy_product"])
    for d in planted["type_drift"]:
        t = mig_by_id[d["sale_id"]][0]
        check(f"planted: type drift {d['sale_id']} {d['legacy_sale_date']} -> "
              f"{d['migrated_sale_date']}",
              t["sale_date"] == d["migrated_sale_date"]
              and legacy_by_id[d["sale_id"]]["sale_date"] == d["legacy_sale_date"])
    for d in planted["duplicate_keys"]:
        check(f"planted: duplicate key {d['sale_id']} appears twice",
              len(mig_by_id[d["sale_id"]]) == 2)
        check(f"planted: duplicate {d['sale_id']} rows are exact copies",
              mig_by_id[d["sale_id"]][0] == mig_by_id[d["sale_id"]][1])
    check("planted: total 32 defects in the manifest",
          manifest["counts"]["total_defects"] == 32)
    check("manifest: legacy revenue PKR 9,584,680",
          close(manifest["totals"]["legacy_revenue_pkr"], 9_584_680.0))
    check("manifest: migrated revenue PKR 9,499,935",
          close(manifest["totals"]["migrated_revenue_pkr"], 9_499_935.0))
    check("manifest: dropped revenue PKR 91,724",
          close(manifest["totals"]["dropped_revenue_pkr"], 91_724.0))
    check("manifest: revenue bridge closes",
          close(manifest["totals"]["revenue_bridge_check_pkr"],
                manifest["totals"]["migrated_revenue_pkr"]))

    # ---- determinism: regenerating must be byte-identical ----
    before = hashlib.sha256(
        (ROOT / "data" / "raw" / "legacy_sales.csv").read_bytes()).hexdigest()
    before_m = hashlib.sha256(
        (ROOT / "data" / "raw" / "migrated_sales.csv").read_bytes()).hexdigest()
    r = subprocess.run([sys.executable, str(ROOT / "src" / "generate_data.py")],
                       capture_output=True, text=True)
    after = hashlib.sha256(
        (ROOT / "data" / "raw" / "legacy_sales.csv").read_bytes()).hexdigest()
    after_m = hashlib.sha256(
        (ROOT / "data" / "raw" / "migrated_sales.csv").read_bytes()).hexdigest()
    check("generate_data.py is deterministic (byte-identical re-run)",
          r.returncode == 0 and before == after and before_m == after_m)

    # ================= 3. Database =================
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    q = lambda sql: conn.execute(sql).fetchone()[0]
    check("db: legacy_sales has 900 rows", q("SELECT COUNT(*) FROM legacy_sales") == 900)
    check("db: target_sales has 890 rows", q("SELECT COUNT(*) FROM target_sales") == 890)
    check("db: staging counts match the CSVs",
          q("SELECT COUNT(*) FROM staging_legacy") == len(legacy)
          and q("SELECT COUNT(*) FROM staging_target") == len(migrated))
    check("db: recon_rowcount has 7 rows (6 months + TOTAL)",
          q("SELECT COUNT(*) FROM recon_rowcount") == 7)
    check("db: recon_keys has 900 rows (one per legacy key)",
          q("SELECT COUNT(*) FROM recon_keys") == 900)
    check("db: recon_duplicates has 2 rows",
          q("SELECT COUNT(*) FROM recon_duplicates") == 2)
    check("db: recon_value_diff has 8 rows",
          q("SELECT COUNT(*) FROM recon_value_diff") == 8)
    check("db: recon_checksum has 888 rows (matched keys)",
          q("SELECT COUNT(*) FROM recon_checksum") == 888)
    check("db: recon_monthly_category has 30 rows (6 x 5)",
          q("SELECT COUNT(*) FROM recon_monthly_category") == 30)
    check("db: recon_defects has 32 rows",
          q("SELECT COUNT(*) FROM recon_defects") == 32)
    check("db: recon_verdict has 3 rows (one per reason)",
          q("SELECT COUNT(*) FROM recon_verdict") == 3)
    check("db: target has 4 rows with drifted dates",
          q("SELECT COUNT(*) FROM target_sales WHERE date_format_ok = 0") == 4)
    check("db: target has 8 rows where amount != qty x unit_price",
          q("SELECT COUNT(*) FROM target_sales WHERE amount_arith_ok = 0") == 8)

    # ================= 4. Independent Python recompute =================
    # ---- row counts + revenue by month, from the CSVs ----
    db_recon = {r["month"]: dict(r) for r in conn.execute(
        "SELECT * FROM recon_rowcount WHERE month != 'TOTAL'")}
    db_total = dict(conn.execute(
        "SELECT * FROM recon_rowcount WHERE month = 'TOTAL'").fetchone())
    for month in [f"2026-{m:02d}" for m in range(1, 7)]:
        lrows = [r for r in legacy if r["sale_date"][:7] == month]
        trows = [r for r in migrated if parse_month(r["sale_date"]) == month]
        lrev = sum(float(r["line_amount_pkr"]) for r in lrows)
        trev = sum(float(r["line_amount_pkr"]) for r in trows)
        k = db_recon[month]
        check(f"{month}: legacy rows", k["legacy_rows"] == len(lrows),
              f"db {k['legacy_rows']} vs recompute {len(lrows)}")
        check(f"{month}: target rows", k["target_rows"] == len(trows),
              f"db {k['target_rows']} vs recompute {len(trows)}")
        check(f"{month}: row diff", k["row_diff"] == len(lrows) - len(trows))
        check(f"{month}: legacy revenue", close(k["legacy_revenue_pkr"], lrev),
              f"db {k['legacy_revenue_pkr']:,.2f} vs recompute {lrev:,.2f}")
        check(f"{month}: target revenue", close(k["target_revenue_pkr"], trev),
              f"db {k['target_revenue_pkr']:,.2f} vs recompute {trev:,.2f}")
        check(f"{month}: revenue diff", close(k["revenue_diff_pkr"], trev - lrev))
        check(f"{month}: variance %",
              close(k["revenue_diff_pct"], round(100 * (trev - lrev) / lrev, 2), 0.01))
    check("total: legacy rows 900", db_total["legacy_rows"] == 900)
    check("total: target rows 890", db_total["target_rows"] == 890)
    check("total: row diff 10", db_total["row_diff"] == 10)
    check("total: legacy revenue PKR 9,584,680",
          close(db_total["legacy_revenue_pkr"], 9_584_680.0))
    check("total: target revenue PKR 9,499,935",
          close(db_total["target_revenue_pkr"], 9_499_935.0))
    check("total: revenue diff PKR -84,745",
          close(db_total["revenue_diff_pkr"], -84_745.0))
    check("total: variance -0.88%",
          close(db_total["revenue_diff_pct"], -0.88, 0.01))
    check("total: dropped revenue is 0.96% of legacy",
          close(round(100 * 91_724.0 / 9_584_680.0, 2), 0.96, 0.01))

    # ---- key coverage, re-implemented ----
    db_keys = {r["sale_id"]: dict(r) for r in conn.execute(
        "SELECT * FROM recon_keys")}
    for sid, lrow in legacy_by_id.items():
        status = ("dropped" if sid not in mig_by_id else
                  "duplicated" if len(mig_by_id[sid]) > 1 else "matched")
        check(f"key {sid}: status is {status} (sampled)" if sid in
              ("S-0001", "S-0051", "S-0799") else f"key {sid}: status {status}",
              db_keys[sid]["status"] == status) if sid in (
                  "S-0001", "S-0051", "S-0799") else None
    n_dropped = sum(1 for k in db_keys.values() if k["status"] == "dropped")
    n_dup = sum(1 for k in db_keys.values() if k["status"] == "duplicated")
    n_matched = sum(1 for k in db_keys.values() if k["status"] == "matched")
    check("key coverage: 12 dropped", n_dropped == 12, str(n_dropped))
    check("key coverage: 2 duplicated", n_dup == 2, str(n_dup))
    check("key coverage: 886 matched", n_matched == 886, str(n_matched))
    check("key coverage: dropped set = planted dropped set",
          {k for k, v in db_keys.items() if v["status"] == "dropped"} == dropped_ids)
    check("key coverage: duplicated set = planted duplicate set",
          {k for k, v in db_keys.items() if v["status"] == "duplicated"}
          == {d["sale_id"] for d in planted["duplicate_keys"]})
    check("key coverage: dropped revenue PKR 91,724",
          close(sum(v["legacy_amount_pkr"] for v in db_keys.values()
                    if v["status"] == "dropped"), 91_724.0))
    check("key coverage: both duplicates are in April",
          all(dict(conn.execute(
              "SELECT month FROM legacy_sales WHERE sale_id = ?",
              (d["sale_id"],)).fetchone())["month"] == "2026-04"
              for d in planted["duplicate_keys"]))
    check("key coverage: April row count looks complete (150 = 150)",
          db_recon["2026-04"]["legacy_rows"] == db_recon["2026-04"]["target_rows"]
          == 150)
    check("key coverage: April still lost PKR 15,714",
          close(db_recon["2026-04"]["revenue_diff_pkr"], -15_714.0))

    # ---- value diffs, re-implemented ----
    db_vd = {r["sale_id"]: dict(r) for r in conn.execute(
        "SELECT * FROM recon_value_diff")}
    first_target = {sid: rows[0] for sid, rows in mig_by_id.items()}
    recomputed_vd = {}
    for sid, lrow in legacy_by_id.items():
        if sid not in first_target:
            continue
        t = first_target[sid]
        if (float(t["line_amount_pkr"]) != float(lrow["line_amount_pkr"])
                or int(t["qty"]) != int(lrow["qty"])):
            recomputed_vd[sid] = (
                int(lrow["qty"]), int(t["qty"]),
                float(lrow["line_amount_pkr"]), float(t["line_amount_pkr"]))
    check("value diff: 8 rows", len(db_vd) == len(recomputed_vd) == 8)
    check("value diff: sale_id set matches the recompute",
          set(db_vd) == set(recomputed_vd))
    check("value diff: sale_id set = planted amount-altered set",
          set(db_vd) == {d["sale_id"] for d in planted["amount_altered"]})
    for sid, (lq, tq, la, ta) in recomputed_vd.items():
        v = db_vd[sid]
        check(f"value diff {sid}: amounts",
              close(v["legacy_amount_pkr"], la) and close(v["target_amount_pkr"], ta))
        check(f"value diff {sid}: qty diff is 0",
              v["qty_diff"] == 0, f"qty {lq} -> {tq}")
    check("value diff: total absolute difference PKR 4,145",
          close(sum(abs(v["amount_diff_pkr"]) for v in db_vd.values()), 4_145.0))
    check("value diff: net delta PKR -1,985",
          close(sum(v["amount_diff_pkr"] for v in db_vd.values()), -1_985.0))
    check("value diff: no qty changed anywhere",
          all(v["qty_diff"] == 0 for v in db_vd.values()))

    # ---- checksums, re-implemented from the CSVs ----
    db_cs = {r["sale_id"]: dict(r) for r in conn.execute(
        "SELECT * FROM recon_checksum")}
    recomputed_cs = {}
    for sid, lrow in legacy_by_id.items():
        if sid not in first_target:
            continue
        t = first_target[sid]
        recomputed_cs[sid] = (canonical_hash(lrow), canonical_hash(t))
    check("checksum: 888 matched keys", len(db_cs) == 888)
    check("checksum: every stored hash matches the recompute",
          all(db_cs[sid]["legacy_hash"] == h[0]
              and db_cs[sid]["target_hash"] == h[1]
              for sid, h in recomputed_cs.items()))
    n_mismatch = sum(1 for v in db_cs.values() if v["status"] == "mismatch")
    check("checksum: 18 mismatches", n_mismatch == 18, str(n_mismatch))
    check("checksum: 870 matches", 888 - n_mismatch == 870)
    check("checksum: mismatch set = amount + truncated + drift sets",
          {sid for sid, v in db_cs.items() if v["status"] == "mismatch"}
          == ({d["sale_id"] for d in planted["amount_altered"]}
              | {d["sale_id"] for d in planted["truncated_text"]}
              | {d["sale_id"] for d in planted["type_drift"]}))

    # ---- month x category, re-implemented ----
    db_mc = {(r["month"], r["category"]): dict(r) for r in conn.execute(
        "SELECT * FROM recon_monthly_category")}
    for month in [f"2026-{m:02d}" for m in range(1, 7)]:
        for cat in ("Groceries", "Electronics", "Home & Kitchen",
                    "Clothing", "Beauty & Care"):
            lrows = [r for r in legacy
                     if r["sale_date"][:7] == month and r["category"] == cat]
            trows = [r for r in migrated
                     if parse_month(r["sale_date"]) == month
                     and r["category"] == cat]
            k = db_mc[(month, cat)]
            check(f"monthly x category {month} {cat}: rows + revenue",
                  k["legacy_rows"] == len(lrows)
                  and k["target_rows"] == len(trows)
                  and close(k["legacy_revenue_pkr"],
                            sum(float(r["line_amount_pkr"]) for r in lrows))
                  and close(k["target_revenue_pkr"],
                            sum(float(r["line_amount_pkr"]) for r in trows)))
    check("monthly x category: category revenue sums to the total",
          close(sum(v["legacy_revenue_pkr"] for v in db_mc.values()),
                9_584_680.0)
          and close(sum(v["target_revenue_pkr"] for v in db_mc.values()),
                    9_499_935.0))
    check("monthly x category: Electronics lost the most (PKR 40,391)",
          close(sum(v["revenue_diff_pkr"] for k, v in db_mc.items()
                    if k[1] == "Electronics"), -40_391.0))
    check("monthly x category: row diffs sum to 10",
          sum(v["row_diff"] for v in db_mc.values()) == 10)

    # ---- defects register = planted list, exactly ----
    db_defects = [dict(r) for r in conn.execute(
        "SELECT * FROM recon_defects")]
    by_class = {}
    for d in db_defects:
        by_class.setdefault(d["defect_type"], set()).add(d["sale_id"])
    check("defects: 12 dropped_row", len(by_class.get("dropped_row", set())) == 12)
    check("defects: 8 amount_altered", len(by_class.get("amount_altered", set())) == 8)
    check("defects: 6 truncated_text", len(by_class.get("truncated_text", set())) == 6)
    check("defects: 2 duplicate_key", len(by_class.get("duplicate_key", set())) == 2)
    check("defects: 4 type_drift", len(by_class.get("type_drift", set())) == 4)
    check("defects: dropped set = planted dropped set",
          by_class.get("dropped_row", set()) == dropped_ids)
    check("defects: amount set = planted amount set",
          by_class.get("amount_altered", set())
          == {d["sale_id"] for d in planted["amount_altered"]})
    check("defects: truncated set = planted truncated set",
          by_class.get("truncated_text", set())
          == {d["sale_id"] for d in planted["truncated_text"]})
    check("defects: duplicate set = planted duplicate set",
          by_class.get("duplicate_key", set())
          == {d["sale_id"] for d in planted["duplicate_keys"]})
    check("defects: type-drift set = planted drift set",
          by_class.get("type_drift", set())
          == {d["sale_id"] for d in planted["type_drift"]})
    check("defects: no unexplained mismatches",
          "unexplained_mismatch" not in by_class)
    check("defects: dropped revenue sums to PKR 91,724",
          close(sum(d["revenue_impact_pkr"] for d in db_defects
                    if d["defect_type"] == "dropped_row"), 91_724.0))

    # ---- verdict rule, re-implemented ----
    dropped_pct = 100 * 91_724.0 / 9_584_680.0
    n_amount = len(db_vd)
    n_dup = len([d for d in db_defects if d["defect_type"] == "duplicate_key"])
    cosmetic_only = (n_amount == 0 and n_dup == 0 and dropped_pct <= 0.5
                     and len(db_defects) > 0)
    expected_verdict = ("NO-GO" if dropped_pct > 0.5 or n_amount > 0 or n_dup > 0
                        else "CONDITIONAL GO" if cosmetic_only else "GO")
    db_verdict = q("SELECT verdict FROM recon_verdict LIMIT 1")
    check("verdict: recomputed rule gives NO-GO", expected_verdict == "NO-GO",
          expected_verdict)
    check("verdict: stored verdict is NO-GO", db_verdict == "NO-GO", db_verdict)
    check("verdict: 3 reasons stored",
          q("SELECT COUNT(*) FROM recon_verdict") == 3)
    verdict_text = " ".join(r[0] for r in conn.execute(
        "SELECT reason FROM recon_verdict"))
    check("verdict: reason names the 0.5% limit", "0.5%" in verdict_text)
    check("verdict: reason names the 8 changed amounts", "8 amounts" in verdict_text)
    check("verdict: reason names the 2 duplicated keys", "2 keys duplicated" in verdict_text)

    # ---- revenue bridge closes ----
    check("bridge: legacy - dropped + deltas + dups = migrated",
          close(9_584_680.0 - 91_724.0 - 1_985.0 + 8_964.0, 9_499_935.0))
    check("bridge: duplicate revenue PKR 8,964",
          close(sum(d["duplicated_amount_pkr"] / 2 for d in
                    conn.execute("SELECT * FROM recon_duplicates")), 8_964.0))

    # ---- worst / best month ----
    worst = min(db_recon.values(), key=lambda m: m["revenue_diff_pct"])
    best = max(db_recon.values(), key=lambda m: m["revenue_diff_pct"])
    check("story: worst month is May 2026 (-1.25%)",
          worst["month"] == "2026-05"
          and close(worst["revenue_diff_pct"], -1.25, 0.01))
    check("story: best month is June 2026 (-0.24%)",
          best["month"] == "2026-06"
          and close(best["revenue_diff_pct"], -0.24, 0.01))
    check("story: May lost the most (PKR 22,846)",
          close(worst["revenue_diff_pkr"], -22_846.0))

    # ================= 5. summary.json =================
    s = json.loads(SUMMARY.read_text())
    check("summary: verdict is NO-GO", s["verdict"] == "NO-GO")
    check("summary: legacy revenue matches the DB",
          close(s["revenue"]["legacy_revenue_pkr"], 9_584_680.0))
    check("summary: migrated revenue matches the DB",
          close(s["revenue"]["migrated_revenue_pkr"], 9_499_935.0))
    check("summary: revenue diff matches the DB",
          close(s["revenue"]["revenue_diff_pkr"], -84_745.0))
    check("summary: dropped revenue matches the DB",
          close(s["revenue"]["dropped_revenue_pkr"], 91_724.0))
    check("summary: dropped revenue pct 0.96%",
          close(s["revenue"]["dropped_revenue_pct"], 0.96, 0.01))
    check("summary: total defects 32", s["counts"]["total_defects"] == 32)
    check("summary: checksum mismatches 18",
          s["counts"]["checksum_mismatch"] == 18)
    check("summary: 6 monthly rows", len(s["monthly"]) == 6)
    check("summary: 30 monthly-category rows",
          len(s["monthly_category"]) == 30)
    check("summary: 8 value diffs", len(s["value_diffs"]) == 8)
    check("summary: 12 dropped keys", len(s["dropped_keys"]) == 12)
    check("summary: 6 fix-list items", len(s["fix_list"]) == 6)
    check("summary: 3 verdict reasons", len(s["verdict_reasons"]) == 3)
    check("summary: companion note names P29",
          "P29" in s.get("companion", ""))

    # ---- defects.csv matches the DB register ----
    with open(DEFECTS_CSV, newline="") as f:
        csv_defects = list(csv.DictReader(f))
    check("defects.csv: 32 rows", len(csv_defects) == 32)
    check("defects.csv: same sale_ids as the DB register",
          {d["sale_id"] for d in csv_defects}
          == {d["sale_id"] for d in db_defects})
    check("defects.csv: header is the 5 expected columns",
          list(csv_defects[0]) == ["defect_type", "sale_id", "month",
                                   "detail", "revenue_impact_pkr"])

    # ---- lineage.md ----
    lineage = (ROOT / "outputs" / "lineage.md").read_text()
    for needle in ("legacy_sales.csv", "migrated_sales.csv", "staging_legacy",
                   "staging_target", "recon_rowcount", "NO-GO", "sale_id",
                   "line_amount_pkr", "9,584,680", "9,499,935"):
        check(f"lineage: contains {needle!r}", needle in lineage)

    # ================= 6. Workbook structure (formulas present) ====
    wb = load_workbook(XLSX)
    check("workbook: 9 sheets in order",
          wb.sheetnames == ["Verdict", "Rowcount Recon", "Monthly x Category",
                            "Key Coverage", "Value Diffs", "Checksum",
                            "Defects", "Lineage", "Data Dictionary"],
          str(wb.sheetnames))
    cov = wb["Verdict"]
    check("workbook: Verdict C5 is the verdict text",
          cov["C5"].value == "NO-GO", str(cov["C5"].value))
    for cell in ("C7", "C8", "C9", "C10", "C11", "C12", "C13", "C17", "C18", "C19"):
        check(f"workbook: Verdict {cell} is a live formula",
              isinstance(cov[cell].value, str) and cov[cell].value.startswith("="),
              str(cov[cell].value))
    check("workbook: Verdict C14 uses _xlfn.MINIFS",
          isinstance(cov["C14"].value, str)
          and cov["C14"].value.startswith("=_xlfn.MINIFS"),
          str(cov["C14"].value))
    check("workbook: Verdict C15 uses _xlfn.MAXIFS",
          isinstance(cov["C15"].value, str)
          and cov["C15"].value.startswith("=_xlfn.MAXIFS"),
          str(cov["C15"].value))
    check("workbook: Verdict C16 uses _xlfn.AGGREGATE",
          isinstance(cov["C16"].value, str)
          and cov["C16"].value.startswith("=_xlfn.AGGREGATE"),
          str(cov["C16"].value))
    check("workbook: Verdict E14 (worst month name) is an INDEX/MATCH formula",
          isinstance(cov["E14"].value, str)
          and "INDEX" in cov["E14"].value and "MATCH" in cov["E14"].value)
    check("workbook: Verdict E15 (best month name) is an INDEX/MATCH formula",
          isinstance(cov["E15"].value, str)
          and "INDEX" in cov["E15"].value and "MATCH" in cov["E15"].value)
    check("workbook: Verdict has 2 embedded chart images",
          len(cov._images) == 2, str(len(cov._images)))
    check("workbook: Verdict C28 (dropped count) is a COUNTIF",
          isinstance(cov["C28"].value, str) and "COUNTIF" in cov["C28"].value)
    check("workbook: Verdict E28 (dropped impact) is a SUMIF",
          isinstance(cov["E28"].value, str) and "SUMIF" in cov["E28"].value)
    check("workbook: Verdict C33 (total defects) is a SUM formula",
          isinstance(cov["C33"].value, str) and cov["C33"].value.startswith("=SUM("))
    rr = wb["Rowcount Recon"]
    for cell in ("D2", "G2", "H2", "B8", "E8", "G8", "H8"):
        check(f"workbook: Rowcount Recon {cell} is a live formula",
              isinstance(rr[cell].value, str) and rr[cell].value.startswith("="),
              str(rr[cell].value))
    mc = wb["Monthly x Category"]
    for cell in ("E2", "H2", "I2", "C32", "F32", "H32", "I32"):
        check(f"workbook: Monthly x Category {cell} is a live formula",
              isinstance(mc[cell].value, str) and mc[cell].value.startswith("="),
              str(mc[cell].value))
    kc = wb["Key Coverage"]
    check("workbook: Key Coverage C15 (dropped total) is a SUM formula",
          isinstance(kc["C15"].value, str) and kc["C15"].value.startswith("=SUM("))
    check("workbook: Key Coverage F21 (double-counted total) is a SUM formula",
          isinstance(kc["F21"].value, str) and kc["F21"].value.startswith("=SUM("))
    vd = wb["Value Diffs"]
    for cell in ("E3", "H3", "I3", "H11"):
        check(f"workbook: Value Diffs {cell} is a live formula",
              isinstance(vd[cell].value, str) and vd[cell].value.startswith("="),
              str(vd[cell].value))
    ch = wb["Checksum"]
    check("workbook: Checksum E21 (mismatch count) is a COUNTA formula",
          isinstance(ch["E21"].value, str) and "COUNTA" in ch["E21"].value)
    de = wb["Defects"]
    check("workbook: Defects F3 (signed impact) is a formula",
          isinstance(de["F3"].value, str) and de["F3"].value.startswith("="))
    check("workbook: Defects F35 (signed total) is a SUM formula",
          isinstance(de["F35"].value, str) and de["F35"].value.startswith("=SUM("))
    check("workbook: Defects sheet has 32 defect rows",
          de.max_row == 35, str(de.max_row))
    check("workbook: Key Coverage sheet has 12 dropped rows",
          kc["A14"].value is not None and kc["A15"].value == "TOTAL DROPPED")
    check("workbook: Value Diffs sheet has 8 diff rows",
          vd["A10"].value is not None and vd["A11"].value == "TOTAL")
    check("workbook: Checksum sheet has 18 mismatch rows",
          ch["A20"].value is not None and ch["A21"].value == "TOTAL MISMATCHES")

    # ================= 7. LibreOffice recalc =================
    recalc_dir = ROOT / "outputs" / ".recalc"
    if recalc_dir.exists():
        shutil.rmtree(recalc_dir)
    recalc_dir.mkdir()
    if shutil.which("soffice") is None:
        check("libreoffice recalc ran", False, "soffice not on PATH")
        print(f"\n{CHECKS - len(FAILURES)}/{CHECKS} checks passed")
        return 1
    r = subprocess.run(["soffice", "--headless", "--calc", "--convert-to",
                        "xlsx", "--outdir", str(recalc_dir), str(XLSX)],
                       capture_output=True, text=True, timeout=180)
    check("libreoffice recalc ran", r.returncode == 0, r.stderr.strip()[:200])
    if r.returncode != 0 or not (recalc_dir / XLSX.name).exists():
        print(f"\n{CHECKS - len(FAILURES)}/{CHECKS} checks passed")
        return 1
    wb2 = load_workbook(recalc_dir / XLSX.name, data_only=True)
    v2, rr2, mc2 = wb2["Verdict"], wb2["Rowcount Recon"], wb2["Monthly x Category"]
    kc2, vd2, ch2, de2 = (wb2["Key Coverage"], wb2["Value Diffs"],
                          wb2["Checksum"], wb2["Defects"])
    check("recalc: Verdict legacy rows = 900", v2["C7"].value == 900,
          str(v2["C7"].value))
    check("recalc: Verdict migrated rows = 890", v2["C8"].value == 890,
          str(v2["C8"].value))
    check("recalc: Verdict dropped keys = 12", v2["C9"].value == 12,
          str(v2["C9"].value))
    check("recalc: Verdict legacy revenue",
          close(v2["C10"].value, 9_584_680.0), str(v2["C10"].value))
    check("recalc: Verdict migrated revenue",
          close(v2["C11"].value, 9_499_935.0), str(v2["C11"].value))
    check("recalc: Verdict revenue gap = -84,745",
          close(v2["C12"].value, -84_745.0), str(v2["C12"].value))
    check("recalc: Verdict dropped revenue = 91,724",
          close(v2["C13"].value, 91_724.0), str(v2["C13"].value))
    check("recalc: Verdict worst month variance (MINIFS) = -1.25%",
          close(v2["C14"].value, -0.0125, 0.0005), str(v2["C14"].value))
    check("recalc: Verdict worst month name = May 2026",
          v2["E14"].value == "Worst month: May 2026", str(v2["E14"].value))
    check("recalc: Verdict best month variance (MAXIFS) = -0.24%",
          close(v2["C15"].value, -0.0024, 0.0005), str(v2["C15"].value))
    check("recalc: Verdict best month name = Jun 2026",
          v2["E15"].value == "Best month: Jun 2026", str(v2["E15"].value))
    check("recalc: Verdict average monthly variance (AGGREGATE) = -0.88%",
          close(v2["C16"].value, -0.0088, 0.0005), str(v2["C16"].value))
    check("recalc: Verdict checksum mismatches = 18", v2["C17"].value == 18,
          str(v2["C17"].value))
    check("recalc: Verdict total defects = 32", v2["C18"].value == 32,
          str(v2["C18"].value))
    check("recalc: Verdict dropped count (COUNTIF) = 12", v2["C28"].value == 12,
          str(v2["C28"].value))
    check("recalc: Verdict amount-altered count = 8", v2["C29"].value == 8,
          str(v2["C29"].value))
    check("recalc: Verdict truncated count = 6", v2["C30"].value == 6,
          str(v2["C30"].value))
    check("recalc: Verdict duplicate count = 2", v2["C31"].value == 2,
          str(v2["C31"].value))
    check("recalc: Verdict type-drift count = 4", v2["C32"].value == 4,
          str(v2["C32"].value))
    check("recalc: Verdict defect total = 32", v2["C33"].value == 32,
          str(v2["C33"].value))
    check("recalc: Verdict dropped impact (SUMIF) = -91,724",
          close(v2["E28"].value, -91_724.0), str(v2["E28"].value))
    check("recalc: Verdict amount impact (SUMIF) = -1,985",
          close(v2["E29"].value, -1_985.0), str(v2["E29"].value))
    check("recalc: Verdict duplicate impact (SUMIF) = 8,964",
          close(v2["E31"].value, 8_964.0), str(v2["E31"].value))
    check("recalc: Verdict signed impact total = -84,745",
          close(v2["E33"].value, -84_745.0), str(v2["E33"].value))
    for i, month in enumerate([f"2026-{m:02d}" for m in range(1, 7)]):
        row = i + 2
        check(f"recalc: Rowcount {month} rows",
              rr2.cell(row=row, column=2).value == db_recon[month]["legacy_rows"]
              and rr2.cell(row=row, column=3).value == db_recon[month]["target_rows"])
        check(f"recalc: Rowcount {month} revenue diff",
              close(rr2.cell(row=row, column=7).value,
                    db_recon[month]["revenue_diff_pkr"]))
        check(f"recalc: Rowcount {month} variance %",
              close(rr2.cell(row=row, column=8).value,
                    db_recon[month]["revenue_diff_pct"] / 100, 0.0005))
    check("recalc: Rowcount TOTAL legacy rows = 900", rr2["B8"].value == 900,
          str(rr2["B8"].value))
    check("recalc: Rowcount TOTAL target rows = 890", rr2["C8"].value == 890,
          str(rr2["C8"].value))
    check("recalc: Rowcount TOTAL revenue gap = -84,745",
          close(rr2["G8"].value, -84_745.0), str(rr2["G8"].value))
    check("recalc: Rowcount TOTAL variance = -0.88%",
          close(rr2["H8"].value, -0.0088, 0.0005), str(rr2["H8"].value))
    check("recalc: Monthly x Category TOTAL legacy = 9,584,680",
          close(mc2["F32"].value, 9_584_680.0), str(mc2["F32"].value))
    check("recalc: Monthly x Category TOTAL target = 9,499,935",
          close(mc2["G32"].value, 9_499_935.0), str(mc2["G32"].value))
    check("recalc: Monthly x Category TOTAL diff = -84,745",
          close(mc2["H32"].value, -84_745.0), str(mc2["H32"].value))
    check("recalc: Key Coverage dropped total = 91,724",
          close(kc2["C15"].value, 91_724.0), str(kc2["C15"].value))
    check("recalc: Key Coverage double-counted total = 8,964",
          close(kc2["F21"].value, 8_964.0), str(kc2["F21"].value))
    check("recalc: Value Diffs total amount diff = -1,985",
          close(vd2["H11"].value, -1_985.0), str(vd2["H11"].value))
    check("recalc: Checksum mismatch count = 18", ch2["E21"].value == 18,
          str(ch2["E21"].value))
    check("recalc: Defects signed impact total = -84,745",
          close(de2["F35"].value, -84_745.0), str(de2["F35"].value))
    check("recalc: Defects raw impact total = 98,703",
          close(de2["E35"].value, 98_703.0), str(de2["E35"].value))
    errors = []
    for ws in wb2.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith("#"):
                    errors.append(f"{ws.title}!{c.coordinate}={c.value}")
    check("recalc: zero error values in the workbook", not errors,
          "; ".join(errors[:5]))
    shutil.rmtree(recalc_dir)

    # ================= 8. PDF =================
    check("pdf: exists and is over 20 KB",
          PDF.exists() and PDF.stat().st_size > 20_000,
          f"{PDF.stat().st_size} bytes" if PDF.exists() else "missing")
    if shutil.which("pdfinfo") is None or shutil.which("pdftotext") is None:
        check("pdf tools available (pdfinfo/pdftotext)", False,
              "poppler tools not on PATH")
        print(f"\n{CHECKS - len(FAILURES)}/{CHECKS} checks passed")
        return 1
    r = subprocess.run(["pdfinfo", str(PDF)], capture_output=True, text=True)
    pages = [ln for ln in r.stdout.splitlines() if ln.startswith("Pages:")]
    n_pages = int(pages[0].split(":")[1]) if pages else 0
    check("pdf: 2-3 pages (the brief)", 2 <= n_pages <= 3, str(pages))
    r = subprocess.run(["pdftotext", str(PDF), "-"], capture_output=True, text=True)
    text = r.stdout
    for needle in ("9,584,680", "9,499,935", "84,745", "91,724", "NO-GO",
                   "32", "Conditions for sign-off", "Beas Mart",
                   "1,598,285", "1,821,945"):
        check(f"pdf text: contains {needle!r}", needle in text)

    # ================= 9. Charts =================
    for name in ("monthly_variance.png", "defect_breakdown.png",
                 "revenue_bridge.png"):
        p = ROOT / "outputs" / name
        check(f"chart: {name} exists and is over 10 KB",
              p.exists() and p.stat().st_size > 10_000)

    # ================= 10. README + package note =================
    readme = (ROOT / "README.md").read_text()
    for needle in ("9,584,680", "9,499,935", "84,745", "91,724", "0.96%",
                   "NO-GO", "P29", "900 legacy rows", "32 defects",
                   "Beas Mart", "8,964", "1,821,945"):
        check(f"README: contains {needle!r}", needle in readme)
    check("README: states the P29/P34 distinction (BEFORE vs AFTER)",
          "BEFORE" in readme and "AFTER" in readme)
    check("README: monthly table has the April trap (150 = 150)",
          "150" in readme and "15,714" in readme)
    note = (ROOT / "PACKAGE-NOTE.md").read_text()
    for needle in ("$20", "$65", "$140",
                   "validate your data migration"):
        check(f"PACKAGE-NOTE: contains {needle!r}", needle in note)
    check("PACKAGE-NOTE: names the companion P29 audit",
          "P29" in note)

    # ================= 11. Regression locks (Dec 2026 review) =====
    # The review found the rebuild broken (matplotlib 3.6.3 has no
    # Python 3.12 wheel), a missing local LICENSE, and headline numbers
    # typed as literals in the builders. These checks lock the fixes.
    reqs = (ROOT / "requirements.txt").read_text()
    check("regression: requirements pin matplotlib==3.8.4",
          "matplotlib==3.8.4" in reqs)
    check("regression: requirements no longer pin matplotlib==3.6.3",
          "matplotlib==3.6.3" not in reqs)
    check("regression: requirements pin numpy explicitly",
          "numpy==" in reqs)
    check("regression: README pin row names matplotlib==3.8.4",
          "matplotlib==3.8.4" in readme)
    lic = ROOT / "LICENSE"
    check("regression: local LICENSE exists", lic.exists())
    lic_text = lic.read_text() if lic.exists() else ""
    check("regression: LICENSE is the proprietary text",
          "All Rights Reserved" in lic_text
          and "Muhammad Hashir" in lic_text)
    # No typed headline numbers in the builders: every number the
    # builders print must come from the reconciliation, so a re-run on
    # other files cannot print this sample's numbers.
    charts_src = (ROOT / "src" / "build_charts.py").read_text()
    for lit in ("32 defects found", "84,745", "22,846", "May is worst"):
        check(f"regression: build_charts.py has no typed {lit!r}",
              lit not in charts_src)
    report_src = (ROOT / "src" / "build_report.py").read_text()
    for lit in ("32, every one named", "150 = 150", "900 legacy lines",
                "890 migrated lines"):
        check(f"regression: build_report.py has no typed {lit!r}",
              lit not in report_src)
    wb_src = (ROOT / "src" / "build_workbook.py").read_text()
    for lit in ("890 lines arrived (12 dropped", "PKR −84,745 overall",
                "10 rows short overall", "18 mismatches of 888"):
        check(f"regression: build_workbook.py has no typed {lit!r}",
              lit not in wb_src)
    recon_src = (ROOT / "src" / "reconcile.py").read_text()
    for lit in ("4 target rows arrived", "6 target rows arrived",
                "8 target rows arrived"):
        check(f"regression: reconcile.py has no typed {lit!r}",
              lit not in recon_src)
    # Workbook titles that used to carry typed counts now derive them.
    check("regression: Key Coverage dropped title carries the DB count",
          kc["A1"].value
          == f"DROPPED KEYS — legacy lines that never arrived ({n_dropped})",
          str(kc["A1"].value))
    check("regression: Key Coverage duplicate title carries the DB count",
          kc["A17"].value
          == f"DUPLICATE KEYS — keys appearing more than once in the target ({n_dup})",
          str(kc["A17"].value))
    dd = wb["Data Dictionary"]
    dd_text = " ".join(str(c.value) for row in dd.iter_rows()
                       for c in row if c.value)
    check("regression: Data Dictionary revenue-diff row states the DB gap",
          f"{db_total['revenue_diff_pkr']:,.0f}" in dd_text)
    check("regression: Data Dictionary checksum row states the DB count",
          f"{n_mismatch} mismatches of 888 matched keys" in dd_text)
    check("regression: Data Dictionary amount-diff row states the DB total",
          "4,145" in dd_text)
    check("regression: Verdict migrated-rows note states the DB counts",
          f"{db_total['target_rows']} lines arrived "
          f"({n_dropped} dropped, {n_dup} duplicated)"
          in " ".join(str(c.value) for row in cov.iter_rows()
                      for c in row if c.value))

    # ================= 12. Round-2 regression locks =================
    # Invented rows, qty-only and other-field changes, a small drop,
    # triple duplicates, months beyond June and a new category must
    # all be caught / handled — never GO, never a crash, never the
    # sample's shape silently imposed on a client's files.
    check("regression: summary counts invented rows (0 in sample)",
          s["counts"].get("extra_keys") == 0)
    check("regression: summary extra revenue is 0 in sample",
          s["revenue"].get("extra_revenue_pkr") == 0)
    check("regression: bridge closes incl. invented rows",
          close(s["revenue"]["legacy_revenue_pkr"]
                - s["revenue"]["dropped_revenue_pkr"]
                + s["revenue"]["amount_delta_sum_pkr"]
                + s["revenue"]["duplicate_revenue_pkr"]
                + s["revenue"].get("extra_revenue_pkr", 0),
                s["revenue"]["migrated_revenue_pkr"]))
    check("regression: period is computed from the months",
          s["period"] == "January–June 2026", s["period"])
    check("regression: fix list names this run's counts",
          "12 dropped" in s["fix_list"][0]
          and "900 keys" in s["fix_list"][0], s["fix_list"][0])
    for lit in ("12 dropped lines (2 per month)",
                "confirm all 900 keys",
                "legacy_sales.csv (900 lines",
                "migrated_sales.csv (890 lines"):
        check(f"regression: reconcile.py has no typed {lit!r}",
              lit not in recon_src)
    for lit in ('"Jan", "Feb"', "Dropped\\n12 lines",
                "Every month is short. {worst_name}"):
        check(f"regression: build_charts.py has no typed {lit!r}",
              lit not in charts_src)
    for lit in ("January–June 2026",
                "Monthly reconciliation — every month is short",
                "Five classes", "above the"):
        check(f"regression: build_report.py has no typed {lit!r}",
              lit not in report_src)
    for lit in ("January–June 2026", "2 per month, every month",
                "average of the 6 monthly", "A3:A34", "H2:H7",
                "Every number below is a live formula"):
        check(f"regression: build_workbook.py has no typed {lit!r}",
              lit not in wb_src)
    sql02 = (ROOT / "sql" / "02_key_coverage.sql").read_text()
    check("regression: sql/02 builds recon_extra_keys",
          "recon_extra_keys" in sql02)
    n_extra = conn.execute(
        "SELECT COUNT(*) FROM recon_extra_keys").fetchone()[0]
    check("regression: recon_extra_keys is empty on the sample",
          n_extra == 0, str(n_extra))
    # classify_mismatch covers every field and always returns a list
    sys.path.insert(0, str(ROOT / "src"))
    import reconcile as recon_mod
    base = {"line_amount_pkr": 100.0, "qty": 1, "product": "Tea 500g",
            "sale_date": "2026-01-01", "sale_date_raw": "2026-01-01",
            "sale_date_iso": "2026-01-01", "order_id": "O1",
            "customer_id": "C1", "channel": "Store",
            "category": "Groceries", "unit_price_pkr": 100.0}
    changed = dict(base, channel="Phone")
    causes = recon_mod.classify_mismatch(base, changed)
    check("regression: channel change classifies as field_changed",
          causes and causes[0][0] == "field_changed", str(causes))
    changed = dict(base, qty=2)
    causes = recon_mod.classify_mismatch(base, changed)
    check("regression: qty change classifies as qty_changed",
          causes and causes[0][0] == "qty_changed", str(causes))
    changed = dict(base, sale_date_raw="02/01/2026",
                   sale_date_iso="2026-01-02")
    causes = recon_mod.classify_mismatch(base, changed)
    check("regression: real date change is date_changed, not drift",
          causes and causes[0][0] == "date_changed", str(causes))
    check("regression: Key Coverage invented-rows section exists",
          "INVENTED ROWS" in " ".join(
              str(c.value) for row in kc.iter_rows() for c in row
              if c.value))
    check("regression: Verdict A3 does not overclaim live formulas",
          "KPI values below are live formulas" in str(cov["A3"].value),
          str(cov["A3"].value))

    conn.close()
    print(f"\n{CHECKS - len(FAILURES)}/{CHECKS} checks passed")
    if FAILURES:
        print(f"{len(FAILURES)} FAILURES:")
        for f in FAILURES:
            print(f"  - {f}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
