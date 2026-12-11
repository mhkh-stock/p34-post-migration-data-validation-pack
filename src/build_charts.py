"""P34 — the three validation charts (matplotlib renders, not screenshots).

  monthly_variance.png   — legacy vs migrated revenue by month,
                           with the variance % on each month
  defect_breakdown.png   — the defects by class (dropped, amount,
                           truncated, duplicate, type drift, and any
                           other class the reconciliation found)
  revenue_bridge.png     — the money bridge: legacy revenue minus
                           dropped, plus amount deltas, plus duplicates
                           counted twice, equals migrated revenue

Every number comes from outputs/reconciliation_summary.json (which
comes from the DB) — nothing is typed here.
Usage:  python3 src/build_charts.py
"""
import calendar
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"

RED = "#B3261E"
GREEN = "#1F7A3A"
NAVY = "#1F3864"
TEAL = "#2E7D6F"
AMBER = "#C77D00"
GREY = "#6B7280"
LIGHT = "#E8EDF3"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.edgecolor": "#CBD5E1",
    "axes.labelcolor": "#1F2937",
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.titlecolor": NAVY,
    "figure.facecolor": "white",
})


def pkr_m(x, _pos=None):
    if x >= 1_000_000:
        return f"PKR {x / 1_000_000:.1f}M"
    return f"PKR {x / 1_000:.0f}k"


def month_label(month):
    return calendar.month_abbr[int(month[5:])]


def main():
    summary_path = ROOT / "outputs" / "reconciliation_summary.json"
    if not summary_path.exists():
        print("FAIL: outputs/reconciliation_summary.json not found — "
              "run src/load_data.py and src/reconcile.py first")
        return 1
    s = json.loads(summary_path.read_text())
    monthly = s["monthly"]
    rev = s["revenue"]
    if not monthly:
        print("FAIL: summary has no monthly rows to chart")
        return 1
    labels = [month_label(m["month"]) for m in monthly]
    short = [m["month"][5:] + "/" + m["month"][2:4] for m in monthly]
    period = s.get("period", "")

    # ---- 1. monthly variance: legacy vs migrated revenue ----
    import numpy as np
    leg = [m["legacy_revenue_pkr"] for m in monthly]
    mig = [m["target_revenue_pkr"] for m in monthly]
    var = [m["revenue_diff_pct"] for m in monthly]
    x = np.arange(len(labels))
    w = 0.38
    fig, ax = plt.subplots(figsize=(10, 4.4))
    ax.bar(x - w / 2, leg, w, color=NAVY, label="Legacy (source of truth)")
    ax.bar(x + w / 2, mig, w, color=TEAL, label="Migrated (target)")
    ax.set_xticks(x)
    ax.set_xticklabels([f"{a}\n{b}" for a, b in zip(labels, short)])
    ax.yaxis.set_major_formatter(FuncFormatter(pkr_m))
    ax.set_ylabel("Revenue")
    ax.set_ylim(0, max(leg) * 1.18)
    ax.set_title(f"Beas Mart — legacy vs migrated revenue by month (SAMPLE, {period})")
    ax.grid(axis="y", color=LIGHT, lw=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for i, v in enumerate(var):
        ax.text(i, max(leg[i], mig[i]) + 55_000, f"{v:+.2f}%",
                ha="center", fontsize=9, color=RED, fontweight="bold")
    # Worst month, from the data — never typed: a re-run on other files
    # must label its own worst month.
    worst = min(monthly, key=lambda m: m["revenue_diff_pct"])
    worst_name = month_label(worst["month"])
    # U+2212 minus, as the shipped chart used — the per-month labels
    # above keep the plain hyphen from the format string.
    worst_pct = f"{worst['revenue_diff_pct']:+.2f}%".replace("-", "−")
    short_months = sum(1 for m in monthly if m["revenue_diff_pkr"] < 0)
    lead = ("Every month is short. " if short_months == len(monthly)
            else f"{short_months} of {len(monthly)} months are short. ")
    ax.text(0.01, 0.94,
            f"{lead}{worst_name} is worst: "
            f"{worst_pct} "
            f"(PKR {abs(worst['revenue_diff_pkr']):,.0f}).",
            transform=ax.transAxes, fontsize=9, color=RED, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.4", fc="#F4CCCC", ec="none"))
    ax.legend(frameon=False, loc="upper center",
              bbox_to_anchor=(0.5, -0.12), ncol=2)
    fig.tight_layout()
    fig.savefig(OUT / "monthly_variance.png", dpi=150)
    plt.close(fig)

    # ---- 2. defect breakdown ----
    class_style = {
        "dropped_row": ("Dropped rows", RED),
        "amount_altered": ("Amount altered", RED),
        "qty_changed": ("Qty changed", RED),
        "extra_row": ("Invented rows", RED),
        "field_changed": ("Other field changed", RED),
        "text_changed": ("Text changed", RED),
        "date_changed": ("Date changed", RED),
        "unexplained_mismatch": ("Unexplained mismatch", RED),
        "truncated_text": ("Truncated text", AMBER),
        "duplicate_key": ("Duplicate keys", RED),
        "type_drift": ("Type drift (dates)", AMBER),
    }
    order = ["dropped_row", "amount_altered", "qty_changed",
             "truncated_text", "duplicate_key", "extra_row",
             "field_changed", "text_changed", "date_changed",
             "unexplained_mismatch", "type_drift"]
    present = [k for k in order if s["defects_by_class"].get(k)]
    present += [k for k in s["defects_by_class"] if k not in order]
    if not present:
        present = ["dropped_row"]
    classes = [(class_style.get(k, (k.replace("_", " ").title(), RED))[0],
                s["defects_by_class"].get(k, 0),
                class_style.get(k, ("", RED))[1]) for k in present]
    names = [c[0] for c in classes]
    counts = [c[1] for c in classes]
    colors = [c[2] for c in classes]
    fig, ax = plt.subplots(figsize=(10, 4.4))
    y = range(len(names))
    ax.barh(list(y), counts, color=colors, height=0.55)
    ax.set_yticks(list(y))
    ax.set_yticklabels(names)
    ax.invert_yaxis()
    ax.set_xlabel("Defects found")
    ax.set_xlim(0, max(max(counts) * 1.25, 1))
    ax.set_title(f"{s['counts']['total_defects']} defects found — {s['verdict']} (SAMPLE, {period})")
    ax.grid(axis="x", color=LIGHT, lw=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for i, n in enumerate(counts):
        ax.text(n + 0.3, i, str(n), va="center", fontsize=11, fontweight="bold")
    ax.text(0.98, 0.06,
            "Red = money or keys wrong (blocks sign-off).\n"
            "Amber = cosmetic (fix, then re-run).",
            transform=ax.transAxes, ha="right", va="bottom",
            fontsize=9, color=GREY)
    fig.tight_layout()
    fig.savefig(OUT / "defect_breakdown.png", dpi=150)
    plt.close(fig)

    # ---- 3. revenue bridge ----
    steps = [("Legacy\nrevenue", rev["legacy_revenue_pkr"], NAVY),
             (f"Dropped\n{s['counts']['dropped_keys']} lines",
              -rev["dropped_revenue_pkr"], RED),
             ("Amount\ndeltas (net)", rev["amount_delta_sum_pkr"], RED),
             ("Duplicate\ncopies", rev["duplicate_revenue_pkr"], AMBER)]
    if rev.get("extra_revenue_pkr"):
        steps.append(("Invented\nrows", rev["extra_revenue_pkr"], RED))
    steps.append(("Migrated\nrevenue", rev["migrated_revenue_pkr"], TEAL))
    names = [st[0] for st in steps]
    vals = [st[1] for st in steps]
    cols = [st[2] for st in steps]
    fig, ax = plt.subplots(figsize=(10, 4.4))
    x = np.arange(len(names))
    bars = ax.bar(x, vals, color=cols, width=0.6)
    ax.set_xticks(x)
    ax.set_xticklabels(names)
    ax.yaxis.set_major_formatter(FuncFormatter(pkr_m))
    ax.set_ylabel("PKR")
    ax.set_ylim(0, rev["legacy_revenue_pkr"] * 1.12)
    ax.set_title(f"The money bridge — where the "
                 f"PKR {abs(rev['revenue_diff_pkr']):,.0f} went (SAMPLE)")
    ax.grid(axis="y", color=LIGHT, lw=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 180_000,
                f"PKR {v:,.0f}" if v >= 0 else f"−PKR {abs(v):,.0f}",
                ha="center", fontsize=9, fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT / "revenue_bridge.png", dpi=150)
    plt.close(fig)

    for name in ("monthly_variance.png", "defect_breakdown.png",
                 "revenue_bridge.png"):
        print(f"wrote {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
