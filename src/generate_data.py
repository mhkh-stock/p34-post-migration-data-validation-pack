"""P34 — generate the SAMPLE data for Beas Mart, a fictional general
store in Faisalabad that has JUST migrated its sales system.

P29 (the companion project) audited the move BEFORE it happened:
readiness, mapping, quarantine. P34 starts where P29 ends — the
migration has already run, and the client pays to prove nothing
broke. Two files, one truth:

  legacy_sales.csv    — the source of truth: ~900 sale lines,
                        Jan–Jun 2026, as the old system exported them
  migrated_sales.csv  — the target after the move, with PLANTED,
                        documented defects the reconciliation must find

Planted defects (written into data_manifest.json; the reconciliation
in src/reconcile.py + sql/ must re-find exactly these, no more,
no fewer — src/checks.py proves it):
  * dropped rows      — 12 legacy lines (2 per month) never arrived
  * amount altered    — 8 lines where line_amount changed in the move
                        (unit_price untouched, so amount != qty x price)
  * truncated text    — 6 product names cut short in the move
  * duplicate keys    — 2 sale_ids appear twice in the target
                        (exact copies, appended at the end of the file)
  * type drift        — 4 sale_dates stored as DD/MM/YYYY text
                        instead of ISO YYYY-MM-DD

Seed 34, deterministic: re-running regenerates byte-identical files.
Usage:  python3 src/generate_data.py
"""
import csv
import json
import random
from calendar import monthrange
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
SEED = 34

# sale lines per month, Jan–Jun 2026 (900 lines total)
MONTH_LINES = {1: 148, 2: 152, 3: 150, 4: 150, 5: 150, 6: 150}

CHANNELS = ["Store", "Online", "WhatsApp"]
CHANNEL_WEIGHTS = {"Store": 0.52, "Online": 0.33, "WhatsApp": 0.15}

PRODUCTS = [
    # (product, category, base price PKR, qty range)
    ("Basmati Rice 5kg", "Groceries", 1500, (1, 3)),
    ("Atta 10kg", "Groceries", 1150, (1, 3)),
    ("Ghee 5kg", "Groceries", 3400, (1, 2)),
    ("Sugar 5kg", "Groceries", 640, (1, 4)),
    ("Tea 500g", "Groceries", 680, (1, 3)),
    ("Cooking Oil 5L", "Groceries", 2950, (1, 2)),
    ("Smartphone 5G", "Electronics", 52000, (1, 1)),
    ("LED TV 43in", "Electronics", 46000, (1, 1)),
    ("Microwave Oven", "Electronics", 24000, (1, 1)),
    ("Air Cooler", "Electronics", 18500, (1, 1)),
    ("Ceiling Fan", "Electronics", 9200, (1, 2)),
    ("Dinner Set 32pc", "Home & Kitchen", 12500, (1, 2)),
    ("Pressure Cooker", "Home & Kitchen", 6800, (1, 2)),
    ("Non-stick Cookware Set", "Home & Kitchen", 8900, (1, 2)),
    ("Sofa Cover Set", "Home & Kitchen", 4600, (1, 2)),
    ("Curtain Set", "Home & Kitchen", 5200, (1, 2)),
    ("Kurti 2pc", "Clothing", 3800, (1, 2)),
    ("Men Kurta", "Clothing", 3400, (1, 2)),
    ("Winter Shawl", "Clothing", 2600, (1, 2)),
    ("Kids Suit", "Clothing", 2100, (1, 2)),
    ("Formal Shirt", "Clothing", 2800, (1, 2)),
    ("Perfume 100ml", "Beauty & Care", 4200, (1, 2)),
    ("Face Cream", "Beauty & Care", 1800, (1, 3)),
    ("Shampoo 1L", "Beauty & Care", 1150, (1, 3)),
    ("Hair Oil", "Beauty & Care", 950, (1, 3)),
]

# ---- planted defects (counts are the contract the checks verify) ----
N_DROPPED = 12          # 2 per month, positions 9 and 59 within the month
N_AMOUNT_ALTERED = 8
N_TRUNCATED = 6
N_DUPLICATED = 2
N_TYPE_DRIFT = 4
TRUNCATE_TO = 12        # product names cut to at most 12 chars (rstripped)


def main():
    rng = random.Random(SEED)
    RAW.mkdir(parents=True, exist_ok=True)

    customers = [f"CUST-{i:03d}" for i in range(1, 401)]
    lines = []
    order_seq = 0
    for month in range(1, 7):
        days = monthrange(2026, month)[1]
        made = 0
        while made < MONTH_LINES[month]:
            n_lines = 1 if rng.random() < 0.45 else (2 if rng.random() < 0.75 else 3)
            n_lines = min(n_lines, MONTH_LINES[month] - made)
            order_seq += 1
            order_id = f"ORD-2026{month:02d}-{order_seq:04d}"
            cust = rng.choice(customers)
            channel = rng.choices(CHANNELS,
                                  weights=[CHANNEL_WEIGHTS[c] for c in CHANNELS])[0]
            for _ in range(n_lines):
                name, cat, price, (qlo, qhi) = rng.choice(PRODUCTS)
                qty = rng.randint(qlo, qhi)
                unit_price = round(price * rng.uniform(0.92, 1.10))
                amount = round(qty * unit_price, 2)
                lines.append({
                    "sale_id": f"S-{len(lines) + 1:04d}",
                    "sale_date": date(2026, month, rng.randint(1, days)).isoformat(),
                    "order_id": order_id,
                    "customer_id": cust,
                    "channel": channel,
                    "product": name,
                    "category": cat,
                    "qty": qty,
                    "unit_price_pkr": unit_price,
                    "line_amount_pkr": amount,
                })
                made += 1
    lines.sort(key=lambda l: (l["sale_date"], l["sale_id"]))

    # re-number sale_ids in date order so the key reads chronologically
    for i, ln in enumerate(lines):
        ln["sale_id"] = f"S-{i + 1:04d}"

    # ---- plant the defects (indices chosen deterministically) ----
    by_month = {}
    for i, ln in enumerate(lines):
        by_month.setdefault(ln["sale_date"][:7], []).append(i)

    # 1. dropped rows: positions 9 and 59 inside each month's list
    dropped_idx = set()
    for month_list in by_month.values():
        dropped_idx.add(month_list[9])
        dropped_idx.add(month_list[59])
    assert len(dropped_idx) == N_DROPPED

    remaining = [i for i in range(len(lines)) if i not in dropped_idx]
    # 2. amount altered: 8 rows, deterministic sample of the remainder
    amount_idx = rng.sample(remaining, N_AMOUNT_ALTERED)
    remaining2 = [i for i in remaining if i not in amount_idx]
    # 3. truncated text: 6 rows whose product name is long enough to cut
    long_candidates = [i for i in remaining2 if len(lines[i]["product"]) > TRUNCATE_TO]
    trunc_idx = rng.sample(long_candidates, N_TRUNCATED)
    remaining3 = [i for i in remaining2 if i not in trunc_idx]
    # 4. type drift: 4 rows, date rewritten as DD/MM/YYYY
    drift_idx = rng.sample(remaining3, N_TYPE_DRIFT)
    remaining4 = [i for i in remaining3 if i not in drift_idx]
    # 5. duplicate keys: 2 rows copied exactly at the end of the target
    dup_idx = rng.sample(remaining4, N_DUPLICATED)

    migrated = []
    defects = {"dropped": [], "amount_altered": [], "truncated_text": [],
               "duplicate_keys": [], "type_drift": []}
    for i, ln in enumerate(lines):
        if i in dropped_idx:
            defects["dropped"].append({
                "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
                "line_amount_pkr": ln["line_amount_pkr"],
                "product": ln["product"]})
            continue
        row = dict(ln)
        if i in amount_idx:
            delta = rng.choice([-1, 1]) * rng.randint(100, 900)
            new_amount = round(ln["line_amount_pkr"] + delta, 2)
            defects["amount_altered"].append({
                "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
                "legacy_amount_pkr": ln["line_amount_pkr"],
                "migrated_amount_pkr": new_amount,
                "delta_pkr": delta})
            row["line_amount_pkr"] = new_amount
        if i in trunc_idx:
            new_name = ln["product"][:TRUNCATE_TO].rstrip()
            defects["truncated_text"].append({
                "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
                "legacy_product": ln["product"],
                "migrated_product": new_name})
            row["product"] = new_name
        if i in drift_idx:
            d = date.fromisoformat(ln["sale_date"])
            new_date = d.strftime("%d/%m/%Y")
            defects["type_drift"].append({
                "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
                "legacy_sale_date": ln["sale_date"],
                "migrated_sale_date": new_date})
            row["sale_date"] = new_date
        migrated.append(row)
    for i in dup_idx:
        ln = lines[i]
        defects["duplicate_keys"].append({
            "sale_id": ln["sale_id"], "month": ln["sale_date"][:7],
            "line_amount_pkr": ln["line_amount_pkr"],
            "occurrences_in_target": 2})
        migrated.append(dict(ln))

    fields = ["sale_id", "sale_date", "order_id", "customer_id", "channel",
              "product", "category", "qty", "unit_price_pkr", "line_amount_pkr"]
    with open(RAW / "legacy_sales.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(lines)
    with open(RAW / "migrated_sales.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(migrated)

    legacy_rev = round(sum(l["line_amount_pkr"] for l in lines), 2)
    migrated_rev = round(sum(r["line_amount_pkr"] for r in migrated), 2)
    dropped_rev = round(sum(d["line_amount_pkr"] for d in defects["dropped"]), 2)
    dup_rev = round(sum(d["line_amount_pkr"] for d in defects["duplicate_keys"]), 2)
    delta_sum = round(sum(d["delta_pkr"] for d in defects["amount_altered"]), 2)
    manifest = {
        "seed": SEED,
        "scenario": "Beas Mart — fictional general store, Faisalabad (SAMPLE)",
        "companion": "P29 audited the move BEFORE it happened (readiness). "
                     "P34 validates AFTER it happened (did anything break?).",
        "planted_defects": defects,
        "counts": {
            "legacy_rows": len(lines),
            "migrated_rows": len(migrated),
            "dropped": len(defects["dropped"]),
            "amount_altered": len(defects["amount_altered"]),
            "truncated_text": len(defects["truncated_text"]),
            "duplicate_keys": len(defects["duplicate_keys"]),
            "type_drift": len(defects["type_drift"]),
            "total_defects": sum(len(v) for v in defects.values()),
        },
        "totals": {
            "legacy_revenue_pkr": legacy_rev,
            "migrated_revenue_pkr": migrated_rev,
            "dropped_revenue_pkr": dropped_rev,
            "duplicate_revenue_pkr": dup_rev,
            "amount_delta_sum_pkr": delta_sum,
            "revenue_bridge_check_pkr": round(
                legacy_rev - dropped_rev + delta_sum + dup_rev, 2),
        },
    }
    with open(RAW / "data_manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)

    print(f"legacy rows: {len(lines)}, migrated rows: {len(migrated)}")
    print(f"legacy revenue PKR {legacy_rev:,.2f} | migrated PKR {migrated_rev:,.2f}")
    print(f"dropped {len(defects['dropped'])} rows (PKR {dropped_rev:,.2f}) | "
          f"amount altered {len(defects['amount_altered'])} "
          f"(net delta PKR {delta_sum:,.2f}) | "
          f"truncated {len(defects['truncated_text'])} | "
          f"duplicates {len(defects['duplicate_keys'])} | "
          f"type drift {len(defects['type_drift'])}")


if __name__ == "__main__":
    main()
