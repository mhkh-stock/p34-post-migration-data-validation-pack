"""P34 — build the post-migration sign-off report PDF (reportlab).

A 2–3 page sign-off report the owner can print or forward: the
verdict, the headline numbers, the monthly reconciliation, the
defect register by class, the revenue bridge, and the conditions
for sign-off. Every number comes from
outputs/reconciliation_summary.json (which comes from the DB) —
nothing is typed here.

Usage:  python3 src/build_report.py
"""
import calendar
import json
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (Image, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs" / "post_migration_signoff_report_SAMPLE.pdf"

NAVY = colors.HexColor("#1F3864")
TEAL = colors.HexColor("#2E7D6F")
RED = colors.HexColor("#B3261E")
GREY = colors.HexColor("#404040")
LIGHT = colors.HexColor("#E8EDF3")
RED_BG = colors.HexColor("#F4CCCC")

def month_name(month):
    return calendar.month_abbr[int(month[5:])]


def full_month_name(month):
    return calendar.month_name[int(month[5:])]


def money(n):
    return f"PKR {n:,.0f}"


def main():
    summary_path = ROOT / "outputs" / "reconciliation_summary.json"
    charts = [ROOT / "outputs" / n for n in
              ("monthly_variance.png", "revenue_bridge.png",
               "defect_breakdown.png")]
    missing = [str(q) for q in [summary_path, *charts] if not q.exists()]
    if missing:
        print("FAIL: missing " + ", ".join(missing)
              + " — run load_data, reconcile and build_charts first")
        return 1
    s = json.loads(summary_path.read_text())
    rev = s["revenue"]
    counts = s["counts"]

    styles = {
        "title": ParagraphStyle("title", fontName="Helvetica-Bold",
                                fontSize=17, leading=20, textColor=NAVY),
        "sub": ParagraphStyle("sub", fontName="Helvetica", fontSize=9.5,
                              leading=12, textColor=GREY),
        "h": ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=11,
                            leading=13, textColor=NAVY, spaceBefore=8,
                            spaceAfter=3),
        "body": ParagraphStyle("body", fontName="Helvetica", fontSize=9.5,
                               leading=13.5, textColor=colors.black,
                               spaceAfter=4),
        "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=9,
                               leading=11),
        "cellb": ParagraphStyle("cellb", fontName="Helvetica-Bold",
                                fontSize=9, leading=11),
        "cellc": ParagraphStyle("cellc", fontName="Helvetica", fontSize=9,
                                leading=11, alignment=1),
        "cellcb": ParagraphStyle("cellcb", fontName="Helvetica-Bold",
                                 fontSize=9, leading=11, alignment=1),
        "verdict": ParagraphStyle("verdict", fontName="Helvetica-Bold",
                                  fontSize=20, leading=24, textColor=RED,
                                  alignment=1),
        "foot": ParagraphStyle("foot", fontName="Helvetica", fontSize=8,
                               leading=10, textColor=GREY),
    }

    verdict_table = Table(
        [[Paragraph(f"<b>VERDICT: {s['verdict']}</b>", styles["verdict"])]],
        colWidths=[490])
    verdict_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), RED_BG),
        ("BOX", (0, 0), (-1, -1), 1, RED),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))

    kpi_rows = [
        ("Legacy rows", f"{counts['legacy_rows']:,}",
         f"{counts['legacy_rows']} sale lines, {s['period']}"),
        ("Migrated rows", f"{counts['migrated_rows']:,}",
         f"{counts['dropped_keys']} dropped, {counts['duplicate_keys']} duplicated, "
         f"{counts.get('extra_keys', 0)} invented"),
        ("Legacy revenue", money(rev["legacy_revenue_pkr"]),
         "the source of truth"),
        ("Migrated revenue", money(rev["migrated_revenue_pkr"]),
         "as stored in the target file"),
        ("Revenue gap", money(rev["revenue_diff_pkr"]),
         f"{rev['revenue_diff_pct']:.2f}% of legacy revenue"),
        ("Dropped revenue", money(rev["dropped_revenue_pkr"]),
         f"{rev['dropped_revenue_pct']:.2f}% of legacy revenue — "
         f"{'above' if rev['dropped_revenue_pct'] > s['verdict_rule']['dropped_revenue_pct_limit'] else 'within'} "
         f"the {s['verdict_rule']['dropped_revenue_pct_limit']}% limit"),
        ("Amounts changed", str(counts["amount_diffs"]),
         f"total absolute difference {money(rev['total_abs_amount_diff_pkr'])}"),
        ("Checksum mismatches", str(counts["checksum_mismatch"]),
         f"of {counts['matched_keys']} matched keys"),
        ("Total defects", str(counts["total_defects"]),
         "every one named in the defect register"),
    ]
    header = [Paragraph("<b>Headline</b>", styles["cellc"]),
              Paragraph("<b>Figure</b>", styles["cellc"]),
              Paragraph("<b>What it means</b>", styles["cellc"])]
    table_data = [header]
    for label, fig, mean in kpi_rows:
        table_data.append([
            Paragraph(label, styles["cell"]),
            Paragraph(f"<b>{fig}</b>", styles["cellc"]),
            Paragraph(mean, styles["cell"]),
        ])
    kpi_table = Table(table_data, colWidths=[130, 130, 230])
    kpi_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#BFBFBF")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))

    # monthly recon table
    m_header = [Paragraph("<b>Month</b>", styles["cellc"]),
                Paragraph("<b>Legacy rows</b>", styles["cellc"]),
                Paragraph("<b>Target rows</b>", styles["cellc"]),
                Paragraph("<b>Legacy revenue</b>", styles["cellc"]),
                Paragraph("<b>Target revenue</b>", styles["cellc"]),
                Paragraph("<b>Variance %</b>", styles["cellc"])]
    m_data = [m_header]
    for m in s["monthly"]:
        m_data.append([
            Paragraph(f"{month_name(m["month"])} {m['month'][:4]}",
                      styles["cellc"]),
            Paragraph(str(m["legacy_rows"]), styles["cellc"]),
            Paragraph(str(m["target_rows"]), styles["cellc"]),
            Paragraph(money(m["legacy_revenue_pkr"]), styles["cellc"]),
            Paragraph(money(m["target_revenue_pkr"]), styles["cellc"]),
            Paragraph(f"{m['revenue_diff_pct']:+.2f}%", styles["cellc"]),
        ])
    m_data.append([
        Paragraph("<b>TOTAL</b>", styles["cellcb"]),
        Paragraph(f"<b>{counts['legacy_rows']:,}</b>", styles["cellcb"]),
        Paragraph(f"<b>{counts['migrated_rows']:,}</b>", styles["cellcb"]),
        Paragraph(f"<b>{money(rev['legacy_revenue_pkr'])}</b>", styles["cellcb"]),
        Paragraph(f"<b>{money(rev['migrated_revenue_pkr'])}</b>", styles["cellcb"]),
        Paragraph(f"<b>{rev['revenue_diff_pct']:+.2f}%</b>", styles["cellcb"]),
    ])
    monthly_table = Table(m_data, colWidths=[70, 75, 75, 95, 95, 80])
    monthly_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#BFBFBF")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, LIGHT]),
        ("BACKGROUND", (0, -1), (-1, -1), LIGHT),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))

    # defects by class table
    class_labels = {
        "dropped_row": "Dropped rows",
        "amount_altered": "Amount altered",
        "qty_changed": "Qty changed",
        "truncated_text": "Truncated text",
        "duplicate_key": "Duplicate keys",
        "extra_row": "Invented rows",
        "field_changed": "Other field changed",
        "text_changed": "Text changed",
        "date_changed": "Date changed",
        "unexplained_mismatch": "Unexplained mismatch",
        "type_drift": "Type drift (dates)",
    }
    d_header = [Paragraph("<b>Defect class</b>", styles["cellc"]),
                Paragraph("<b>Count</b>", styles["cellc"]),
                Paragraph("<b>What it means</b>", styles["cellc"])]
    d_data = [d_header]
    class_meaning = {
        "dropped_row": "Legacy lines that never arrived — the money is missing.",
        "amount_altered": "Migrated amount differs from legacy — the money is wrong.",
        "qty_changed": "Migrated quantity differs from legacy.",
        "truncated_text": "Product names cut short — cosmetic, fix and re-run.",
        "duplicate_key": "Key appears more than once — revenue counted again.",
        "extra_row": "Target lines that were never in the legacy file.",
        "field_changed": "Another field (channel/category/customer/price) changed.",
        "text_changed": "Product text changed (not a simple truncation).",
        "date_changed": "The sale date itself changed, not just its format.",
        "unexplained_mismatch": "Checksum differs but no field differs.",
        "type_drift": "Dates stored as DD/MM/YYYY text — cosmetic, fix and re-run.",
    }
    order = ["dropped_row", "amount_altered", "qty_changed",
             "truncated_text", "duplicate_key", "extra_row",
             "field_changed", "text_changed", "date_changed",
             "unexplained_mismatch", "type_drift"]
    present = [k for k in order if s["defects_by_class"].get(k)]
    present += [k for k in s["defects_by_class"] if k not in order]
    for key in present:
        d_data.append([
            Paragraph(class_labels.get(
                key, key.replace("_", " ").title()), styles["cell"]),
            Paragraph(f"<b>{s['defects_by_class'].get(key, 0)}</b>",
                      styles["cellc"]),
            Paragraph(class_meaning.get(key, ""), styles["cell"]),
        ])
    d_data.append([
        Paragraph("<b>TOTAL</b>", styles["cellb"]),
        Paragraph(f"<b>{counts['total_defects']}</b>", styles["cellcb"]),
        Paragraph(f"<b>{counts['total_defects']} defects — every one named "
                  f"by sale_id in outputs/defects.csv</b>", styles["cell"]),
    ])
    defect_table = Table(d_data, colWidths=[130, 60, 300])
    defect_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#BFBFBF")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, LIGHT]),
        ("BACKGROUND", (0, -1), (-1, -1), LIGHT),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))

    def section(heading, text):
        return [Paragraph(heading, styles["h"]),
                Paragraph(text, styles["body"])]

    worst = min(s["monthly"], key=lambda m: m["revenue_diff_pct"])
    best = max(s["monthly"], key=lambda m: m["revenue_diff_pct"])
    # The trap month, from the data: row count looks complete but money
    # is still missing. Never typed — a re-run on other files must name
    # its own trap month (or none, if row counts never hide a loss).
    trap = next((m for m in s["monthly"]
                 if m["legacy_rows"] == m["target_rows"]
                 and m["revenue_diff_pkr"] != 0), None)
    if trap is not None:
        trap_text = (f"{full_month_name(trap["month"])} looks complete "
                     f"on row count ({trap['legacy_rows']} = "
                     f"{trap['target_rows']}) and still "
                     f"{'lost' if trap['revenue_diff_pkr'] < 0 else 'gained'} "
                     f"{money(abs(trap['revenue_diff_pkr']))} — row counts alone "
                     f"would have passed it. That is why this pack "
                     f"reconciles money, not just rows.")
    else:
        trap_text = ("No month hides a loss behind a complete row count — "
                     "every short month is short on rows too.")
    flow = [
        Paragraph("Beas Mart — post-migration sign-off report", styles["title"]),
        Paragraph(f"Post-Migration Data Validation Pack  ·  {s['period']}  ·  "
                  "SAMPLE data — fictional general store, Faisalabad",
                  styles["sub"]),
        Paragraph(f"The move already happened, and the validation says: "
                  f"{'do not sign off' if s['verdict'] == 'NO-GO' else 'sign off only after the fixes below' if s['verdict'] == 'CONDITIONAL GO' else 'sign off'}. "
                  f"Of {counts['legacy_rows']} legacy sale "
                  f"lines, {counts['migrated_rows']} arrived in the new "
                  f"system — {counts['dropped_keys']} never arrived, "
                  f"{counts['duplicate_keys']} keys arrived more than once, "
                  f"{counts.get('extra_keys', 0)} rows were invented, "
                  f"{counts['amount_diffs']} arrived with a different "
                  f"amount, and {counts['checksum_mismatch']} of "
                  f"{counts['matched_keys']} matched rows fail the checksum. "
                  f"The money gap is {money(rev['revenue_diff_pkr'])} "
                  f"({rev['revenue_diff_pct']:.2f}%).",
                  styles["body"]),
        verdict_table,
        Spacer(1, 3 * mm),
        kpi_table,
    ]
    flow += section(f"1 · Why {s['verdict']} — the reasons",
                    "<br/>".join(
                        f"{j}. {r}" for j, r in
                        enumerate(s["verdict_reasons"], start=1)))
    short_months = sum(1 for m in s["monthly"]
                       if m["revenue_diff_pkr"] < 0)
    flow += section("2 · Monthly reconciliation — "
                    + ("every month is short"
                       if short_months == len(s["monthly"])
                       else f"{short_months} of {len(s['monthly'])} "
                            f"months are short"),
                    f"Row counts and revenue, legacy vs migrated, by month. "
                    f"The worst month is "
                    f"{month_name(worst["month"])} "
                    f"({worst['revenue_diff_pct']:+.2f}%, "
                    f"{money(worst['revenue_diff_pkr'])}), the best is "
                    f"{month_name(best["month"])} "
                    f"({best['revenue_diff_pct']:+.2f}%). {trap_text}")
    flow.append(monthly_table)
    flow.append(Image(str(ROOT / "outputs" / "monthly_variance.png"),
                      width=490, height=215))
    flow += section("3 · Where the money went",
                    f"Legacy revenue {money(rev['legacy_revenue_pkr'])} "
                    f"minus dropped {money(rev['dropped_revenue_pkr'])} "
                    f"plus amount deltas {money(rev['amount_delta_sum_pkr'])} "
                    f"plus duplicate copies "
                    f"{money(rev['duplicate_revenue_pkr'])} "
                    f"plus invented rows "
                    f"{money(rev.get('extra_revenue_pkr', 0))} equals migrated "
                    f"revenue {money(rev['migrated_revenue_pkr'])} — the "
                    f"bridge closes to the rupee, so every rupee of the gap "
                    f"is explained, not just measured.")
    flow.append(Image(str(ROOT / "outputs" / "revenue_bridge.png"),
                      width=490, height=215))
    flow += section(f"4 · The defects — {counts['total_defects']}, every one named",
                    f"{len(present)} classes. Red blocks sign-off; amber is cosmetic "
                    "but still has to be fixed and re-run, because a system "
                    "that truncates names and drifts dates will do it again "
                    "on the next load.")
    flow.append(defect_table)
    flow.append(Image(str(ROOT / "outputs" / "defect_breakdown.png"),
                      width=490, height=215))
    flow += section("5 · Conditions for sign-off",
                    "<br/>".join(
                        f"{j}. {f}" for j, f in
                        enumerate(s["fix_list"], start=1)))
    flow += section("Method — how this was proven",
                    "Both files were loaded verbatim into SQLite staging, "
                    "typed into legacy_sales and target_sales, and "
                    "reconciled by five SQL queries (row counts, key "
                    "coverage, value diffs, per-row sha256 checksum, "
                    "month × category). The verdict rule is code in "
                    "src/reconcile.py: NO-GO if dropped revenue exceeds "
                    "0.5% of legacy revenue, or any amount or qty differs, "
                    "or any key is duplicated, or rows were invented, or "
                    "any other field changed; CONDITIONAL GO if defects "
                    "remain but none blocks sign-off; GO only on zero "
                    "defects. The same "
                    "numbers appear as live formulas in the Excel workbook, "
                    "and src/checks.py recomputes all of them independently "
                    "from the raw files — including re-finding the exact "
                    "planted-defect list.")
    flow.append(Spacer(1, 4 * mm))
    flow.append(Paragraph(
        f"SAMPLE — Beas Mart is fictional; the {counts['legacy_rows']} "
        f"legacy lines and the {counts['migrated_rows']} migrated lines are "
        f"generated with seed 34, and the {counts['total_defects']} defects "
        "were planted on purpose so the reconciliation could be proven "
        "against them. What is real is the method: P29 audited this move "
        "BEFORE it happened (readiness, mapping, quarantine); P34 validates "
        "AFTER it happened (did anything break?). The same five SQL queries, "
        "the same checksum rule and the same verdict rule run unchanged on "
        "the client's real legacy export and migrated file.",
        styles["foot"]))

    doc = SimpleDocTemplate(str(OUT), pagesize=A4,
                            leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=14 * mm, bottomMargin=12 * mm,
                            title="Beas Mart — Post-Migration Sign-Off Report (SAMPLE)",
                            author="Muhammad Hashir")
    doc.build(flow)
    print(f"wrote {OUT.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
