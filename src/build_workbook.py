"""P34 — build the Post-Migration Validation workbook (openpyxl, live formulas).

Sheets:
  Verdict             — the sign-off page: verdict, KPI cards, the three
                        NO-GO reasons, defects by class (COUNTIF/SUMIF),
                        the fix list, the two headline charts embedded.
                        Worst/best month variance via _xlfn.MINIFS /
                        _xlfn.MAXIFS, average via _xlfn.AGGREGATE.
  Rowcount Recon      — monthly row counts + revenue, all derived
                        columns as LIVE formulas
  Monthly x Category  — month x category revenue recon (formulas)
  Key Coverage        — the 12 dropped keys + the 2 duplicate keys
  Value Diffs         — the 8 altered amounts (formulas)
  Checksum            — the 18 checksum mismatches + their defect class
  Defects             — the full 32-defect register (signed impact
                        column sums to the revenue gap)
  Lineage             — field mapping + flow
  Data Dictionary     — every column, every KPI, the verdict rule

The Verdict sheet's best/worst/average lookups use the post-2007
functions MAXIFS, MINIFS and AGGREGATE, written with the _xlfn.
prefix so LibreOffice recalculates them (openpyxl writes the
prefix verbatim; Excel reads the same form). src/checks.py
recalculates the workbook in LibreOffice and compares every one
of those values with an independent recompute.
Usage:  python3 src/build_workbook.py
"""
import json
import math
import sqlite3
from pathlib import Path

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "processed" / "beas.db"
OUT = ROOT / "outputs" / "post_migration_validation_workbook_SAMPLE.xlsx"

NAVY = "1F3864"
TEAL = "2E7D6F"
NAVY_FILL = PatternFill("solid", fgColor=NAVY)
TEAL_FILL = PatternFill("solid", fgColor=TEAL)
LIGHT_FILL = PatternFill("solid", fgColor="E8EDF3")
RED_FILL = PatternFill("solid", fgColor="F4CCCC")
GREEN_FILL = PatternFill("solid", fgColor="D9EAD3")
WHITE_FONT = Font(color="FFFFFF", bold=True, size=12)
TITLE_FONT = Font(color=NAVY, bold=True, size=18)
SUB_FONT = Font(color="404040", size=11)
HEAD_FONT = Font(color="FFFFFF", bold=True, size=11)
BODY_FONT = Font(size=11)
SMALL_FONT = Font(size=10, color="404040")
RED_FONT = Font(color="B3261E", bold=True, size=14)
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
PKR_FMT = '#,##0'
PCT_FMT = '0.00%'
PCT1_FMT = '0.0%'

MONTH_NAMES = {"01": "Jan", "02": "Feb", "03": "Mar", "04": "Apr",
               "05": "May", "06": "Jun"}
CATEGORIES = ["Beauty & Care", "Clothing", "Electronics",
              "Groceries", "Home & Kitchen"]

def field_mapping(summary):
    """Legacy → target column mapping. The counts (drifted dates,
    truncated names, changed amounts) come from the reconciliation, so
    a re-run on other files maps its own numbers — never typed."""
    return [
        ("sale_id", "sale_id",
         "Key. Copied verbatim; must be unique in target."),
        ("sale_date", "sale_date",
         f"ISO YYYY-MM-DD in legacy. "
         f"{summary['counts']['type_drift_rows']} target rows arrived as "
         f"DD/MM/YYYY text (type drift) — same day, wrong format."),
        ("order_id", "order_id", "Copied verbatim."),
        ("customer_id", "customer_id", "Copied verbatim."),
        ("channel", "channel", "Copied verbatim (Store / Online / WhatsApp)."),
        ("product", "product",
         f"Copied verbatim. "
         f"{summary['defects_by_class'].get('truncated_text', 0)} target "
         f"rows arrived truncated to 12 characters."),
        ("category", "category", "Copied verbatim."),
        ("qty", "qty", "Copied verbatim; no qty changed in this migration."),
        ("unit_price_pkr", "unit_price_pkr",
         "Copied verbatim; no price changed."),
        ("line_amount_pkr", "line_amount_pkr",
         f"Copied verbatim in principle. "
         f"{summary['counts']['amount_diffs']} target rows arrived with a "
         f"different amount — the money defect."),
    ]


def money(n):
    return f"PKR {n:,.0f}"


def style_header(ws, row, ncols):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = NAVY_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center",
                                   wrap_text=True)
        cell.border = BOX


def section_head(ws, row, text, ncols=6):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=ncols)
    cell = ws.cell(row=row, column=1, value=text)
    cell.font = Font(color="FFFFFF", bold=True, size=11)
    cell.fill = NAVY_FILL
    cell.alignment = Alignment(horizontal="left", vertical="center")


def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    recon = [dict(r) for r in conn.execute(
        "SELECT * FROM recon_rowcount WHERE month != 'TOTAL' ORDER BY month")]
    total = dict(conn.execute(
        "SELECT * FROM recon_rowcount WHERE month = 'TOTAL'").fetchone())
    monthly_cat = [dict(r) for r in conn.execute(
        "SELECT * FROM recon_monthly_category ORDER BY month, category")]
    dropped = [dict(r) for r in conn.execute(
        "SELECT * FROM recon_keys WHERE status = 'dropped' ORDER BY sale_id")]
    dups = [dict(r) for r in conn.execute(
        "SELECT * FROM recon_duplicates ORDER BY sale_id")]
    dup_month = {d["sale_id"]: dict(conn.execute(
        "SELECT month FROM legacy_sales WHERE sale_id = ?",
        (d["sale_id"],)).fetchone())["month"] for d in dups}
    value_diffs = [dict(r) for r in conn.execute(
        "SELECT * FROM recon_value_diff ORDER BY sale_id")]
    mismatches = [dict(r) for r in conn.execute(
        "SELECT * FROM recon_checksum WHERE status = 'mismatch' ORDER BY sale_id")]
    defects = [dict(r) for r in conn.execute(
        "SELECT * FROM recon_defects ORDER BY month, defect_type, sale_id")]
    conn.close()
    summary = json.loads((ROOT / "outputs" / "reconciliation_summary.json").read_text())

    mismatch_class = {}
    for d in defects:
        if d["defect_type"] in ("amount_altered", "truncated_text", "type_drift"):
            mismatch_class.setdefault(d["sale_id"], d["defect_type"])

    wb = Workbook()

    # ================= Rowcount Recon =================
    ws = wb.active
    ws.title = "Rowcount Recon"
    headers = ["Month", "Legacy rows", "Target rows", "Row diff",
               "Legacy revenue (PKR)", "Target revenue (PKR)",
               "Revenue diff (PKR)", "Variance %"]
    ws.append(headers)
    style_header(ws, 1, len(headers))
    for i, m in enumerate(recon):
        r = i + 2
        ws.cell(row=r, column=1,
               value=f"{MONTH_NAMES[m['month'][5:]]} {m['month'][:4]}")
        ws.cell(row=r, column=2, value=m["legacy_rows"])
        ws.cell(row=r, column=3, value=m["target_rows"])
        ws.cell(row=r, column=4, value=f"=B{r}-C{r}")
        ws.cell(row=r, column=5, value=m["legacy_revenue_pkr"])
        ws.cell(row=r, column=6, value=m["target_revenue_pkr"])
        ws.cell(row=r, column=7, value=f"=F{r}-E{r}")
        ws.cell(row=r, column=8, value=f"=IF(E{r}=0,\"\",G{r}/E{r})")
        for c in (2, 3, 4):
            ws.cell(row=r, column=c).number_format = '#,##0'
        for c in (5, 6, 7):
            ws.cell(row=r, column=c).number_format = PKR_FMT
        ws.cell(row=r, column=8).number_format = PCT_FMT
        for c in range(1, len(headers) + 1):
            ws.cell(row=r, column=c).border = BOX
            ws.cell(row=r, column=c).font = BODY_FONT
    r = 8
    ws.cell(row=r, column=1, value="TOTAL").font = Font(bold=True, size=11)
    for c, f in ((2, "=SUM(B2:B7)"), (3, "=SUM(C2:C7)"), (4, "=B8-C8"),
                 (5, "=SUM(E2:E7)"), (6, "=SUM(F2:F7)"), (7, "=F8-E8")):
        ws.cell(row=r, column=c, value=f).font = Font(bold=True, size=11)
        ws.cell(row=r, column=c).number_format = '#,##0' if c <= 4 else PKR_FMT
    ws.cell(row=r, column=8, value="=IF(E8=0,\"\",G8/E8)").number_format = PCT_FMT
    ws.cell(row=r, column=8).font = Font(bold=True, size=11)
    for c in range(1, len(headers) + 1):
        ws.cell(row=r, column=c).border = BOX
        ws.cell(row=r, column=c).fill = LIGHT_FILL
    for i, w in enumerate([14, 13, 13, 11, 20, 20, 18, 12], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1

    # ================= Monthly x Category =================
    wc = wb.create_sheet("Monthly x Category")
    cheaders = ["Month", "Category", "Legacy rows", "Target rows", "Row diff",
                "Legacy revenue (PKR)", "Target revenue (PKR)",
                "Revenue diff (PKR)", "Variance %"]
    wc.append(cheaders)
    style_header(wc, 1, len(cheaders))
    for i, m in enumerate(monthly_cat):
        r = i + 2
        wc.cell(row=r, column=1,
               value=f"{MONTH_NAMES[m['month'][5:]]} {m['month'][:4]}")
        wc.cell(row=r, column=2, value=m["category"])
        wc.cell(row=r, column=3, value=m["legacy_rows"])
        wc.cell(row=r, column=4, value=m["target_rows"])
        wc.cell(row=r, column=5, value=f"=C{r}-D{r}")
        wc.cell(row=r, column=6, value=m["legacy_revenue_pkr"])
        wc.cell(row=r, column=7, value=m["target_revenue_pkr"])
        wc.cell(row=r, column=8, value=f"=G{r}-F{r}")
        wc.cell(row=r, column=9, value=f"=IF(F{r}=0,\"\",H{r}/F{r})")
        for c in (3, 4, 5):
            wc.cell(row=r, column=c).number_format = '#,##0'
        for c in (6, 7, 8):
            wc.cell(row=r, column=c).number_format = PKR_FMT
        wc.cell(row=r, column=9).number_format = PCT_FMT
        for c in range(1, len(cheaders) + 1):
            wc.cell(row=r, column=c).border = BOX
            wc.cell(row=r, column=c).font = BODY_FONT
    r = 32
    wc.cell(row=r, column=1, value="TOTAL").font = Font(bold=True, size=11)
    wc.cell(row=r, column=2, value="All categories").font = Font(bold=True, size=11)
    for c, f in ((3, "=SUM(C2:C31)"), (4, "=SUM(D2:D31)"), (5, "=C32-D32"),
                 (6, "=SUM(F2:F31)"), (7, "=SUM(G2:G31)"), (8, "=G32-F32")):
        wc.cell(row=r, column=c, value=f).font = Font(bold=True, size=11)
        wc.cell(row=r, column=c).number_format = '#,##0' if c <= 5 else PKR_FMT
    wc.cell(row=r, column=9, value="=IF(F32=0,\"\",H32/F32)").number_format = PCT_FMT
    wc.cell(row=r, column=9).font = Font(bold=True, size=11)
    for c in range(1, len(cheaders) + 1):
        wc.cell(row=r, column=c).border = BOX
        wc.cell(row=r, column=c).fill = LIGHT_FILL
    for i, w in enumerate([14, 16, 13, 13, 11, 20, 20, 18, 12], start=1):
        wc.column_dimensions[get_column_letter(i)].width = w
    wc.freeze_panes = "A2"
    wc.sheet_properties.pageSetUpPr.fitToPage = True
    wc.page_setup.orientation = "landscape"
    wc.page_setup.fitToWidth = 1
    wc.page_setup.fitToHeight = 1

    # ================= Key Coverage =================
    wk = wb.create_sheet("Key Coverage")
    wk.merge_cells("A1:F1")
    wk["A1"] = (f"DROPPED KEYS — legacy lines that never arrived "
                f"({len(dropped)})")
    wk["A1"].font = Font(color="FFFFFF", bold=True, size=11)
    wk["A1"].fill = NAVY_FILL
    kheaders = ["Sale ID", "Month", "Legacy amount (PKR)", "Legacy product",
                "Status", "Note"]
    for c, h in enumerate(kheaders, start=1):
        cell = wk.cell(row=2, column=c, value=h)
        cell.fill = NAVY_FILL
        cell.font = HEAD_FONT
        cell.border = BOX
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for i, d in enumerate(dropped):
        r = i + 3
        wk.cell(row=r, column=1, value=d["sale_id"])
        wk.cell(row=r, column=2,
               value=f"{MONTH_NAMES[d['month'][5:]]} {d['month'][:4]}")
        wk.cell(row=r, column=3, value=d["legacy_amount_pkr"])
        wk.cell(row=r, column=3).number_format = PKR_FMT
        wk.cell(row=r, column=4, value=d["legacy_product"])
        wk.cell(row=r, column=5, value="dropped")
        wk.cell(row=r, column=6, value="not in target — re-run the migration")
        for c in range(1, 7):
            wk.cell(row=r, column=c).border = BOX
            wk.cell(row=r, column=c).font = BODY_FONT
    r = 15
    wk.cell(row=r, column=1, value="TOTAL DROPPED").font = Font(bold=True, size=11)
    wk.cell(row=r, column=3, value="=SUM(C3:C14)").font = Font(bold=True, size=11)
    wk.cell(row=r, column=3).number_format = PKR_FMT
    wk.cell(row=r, column=4,
           value="revenue that never arrived").font = BODY_FONT
    for c in range(1, 7):
        wk.cell(row=r, column=c).border = BOX
        wk.cell(row=r, column=c).fill = LIGHT_FILL
    wk.merge_cells("A17:F17")
    wk["A17"] = (f"DUPLICATE KEYS — keys appearing twice in the target "
                 f"({len(dups)})")
    wk["A17"].font = Font(color="FFFFFF", bold=True, size=11)
    wk["A17"].fill = NAVY_FILL
    dheaders = ["Sale ID", "Month", "Occurrences", "First row no",
                "Last row no", "Amount counted twice (PKR)"]
    for c, h in enumerate(dheaders, start=1):
        cell = wk.cell(row=18, column=c, value=h)
        cell.fill = NAVY_FILL
        cell.font = HEAD_FONT
        cell.border = BOX
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for i, d in enumerate(dups):
        r = i + 19
        wk.cell(row=r, column=1, value=d["sale_id"])
        wk.cell(row=r, column=2,
               value=f"{MONTH_NAMES[dup_month[d['sale_id']][5:]]} "
                     f"{dup_month[d['sale_id']][:4]}")
        wk.cell(row=r, column=3, value=d["occurrences"])
        wk.cell(row=r, column=4, value=d["first_row_no"])
        wk.cell(row=r, column=5, value=d["last_row_no"])
        wk.cell(row=r, column=6, value=d["duplicated_amount_pkr"] / 2)
        wk.cell(row=r, column=6).number_format = PKR_FMT
        for c in range(1, 7):
            wk.cell(row=r, column=c).border = BOX
            wk.cell(row=r, column=c).font = BODY_FONT
    r = 21
    wk.cell(row=r, column=1, value="TOTAL DOUBLE-COUNTED").font = Font(bold=True, size=11)
    wk.cell(row=r, column=6, value="=SUM(F19:F20)").font = Font(bold=True, size=11)
    wk.cell(row=r, column=6).number_format = PKR_FMT
    for c in range(1, 7):
        wk.cell(row=r, column=c).border = BOX
        wk.cell(row=r, column=c).fill = LIGHT_FILL
    for i, w in enumerate([14, 14, 14, 26, 12, 30], start=1):
        wk.column_dimensions[get_column_letter(i)].width = w
    wk.freeze_panes = "A3"
    wk.sheet_properties.pageSetUpPr.fitToPage = True
    wk.page_setup.orientation = "landscape"
    wk.page_setup.fitToWidth = 1
    wk.page_setup.fitToHeight = 1

    # ================= Value Diffs =================
    wv = wb.create_sheet("Value Diffs")
    wv.merge_cells("A1:I1")
    wv["A1"] = ("VALUE DIFFS — matched keys whose amount or qty changed "
                f"in the move ({len(value_diffs)})")
    wv["A1"].font = Font(color="FFFFFF", bold=True, size=11)
    wv["A1"].fill = NAVY_FILL
    vheaders = ["Sale ID", "Month", "Legacy qty", "Target qty", "Qty diff",
                "Legacy amount (PKR)", "Target amount (PKR)",
                "Amount diff (PKR)", "Amount diff %"]
    for c, h in enumerate(vheaders, start=1):
        cell = wv.cell(row=2, column=c, value=h)
        cell.fill = NAVY_FILL
        cell.font = HEAD_FONT
        cell.border = BOX
        cell.alignment = Alignment(horizontal="center", vertical="center",
                                   wrap_text=True)
    for i, v in enumerate(value_diffs):
        r = i + 3
        wv.cell(row=r, column=1, value=v["sale_id"])
        wv.cell(row=r, column=2,
               value=f"{MONTH_NAMES[v['month'][5:]]} {v['month'][:4]}")
        wv.cell(row=r, column=3, value=v["legacy_qty"])
        wv.cell(row=r, column=4, value=v["target_qty"])
        wv.cell(row=r, column=5, value=f"=D{r}-C{r}")
        wv.cell(row=r, column=6, value=v["legacy_amount_pkr"])
        wv.cell(row=r, column=7, value=v["target_amount_pkr"])
        wv.cell(row=r, column=8, value=f"=G{r}-F{r}")
        wv.cell(row=r, column=9, value=f"=IF(F{r}=0,\"\",H{r}/F{r})")
        for c in (3, 4, 5):
            wv.cell(row=r, column=c).number_format = '#,##0'
        for c in (6, 7, 8):
            wv.cell(row=r, column=c).number_format = PKR_FMT
        wv.cell(row=r, column=9).number_format = PCT_FMT
        for c in range(1, 10):
            wv.cell(row=r, column=c).border = BOX
            wv.cell(row=r, column=c).font = BODY_FONT
    r = 11
    wv.cell(row=r, column=1, value="TOTAL").font = Font(bold=True, size=11)
    for c, f in ((6, "=SUM(F3:F10)"), (7, "=SUM(G3:G10)"), (8, "=SUM(H3:H10)")):
        wv.cell(row=r, column=c, value=f).font = Font(bold=True, size=11)
        wv.cell(row=r, column=c).number_format = PKR_FMT
    wv.cell(row=r, column=9, value="=IF(F11=0,\"\",H11/F11)").number_format = PCT_FMT
    wv.cell(row=r, column=9).font = Font(bold=True, size=11)
    for c in range(1, 10):
        wv.cell(row=r, column=c).border = BOX
        wv.cell(row=r, column=c).fill = LIGHT_FILL
    for i, w in enumerate([12, 12, 11, 11, 10, 19, 19, 17, 13], start=1):
        wv.column_dimensions[get_column_letter(i)].width = w
    wv.freeze_panes = "A3"
    wv.sheet_properties.pageSetUpPr.fitToPage = True
    wv.page_setup.orientation = "landscape"
    wv.page_setup.fitToWidth = 1
    wv.page_setup.fitToHeight = 1

    # ================= Checksum =================
    wh = wb.create_sheet("Checksum")
    wh.merge_cells("A1:F1")
    wh["A1"] = ("CHECKSUM MISMATCHES — matched keys whose row hash changed "
                f"in the move ({len(mismatches)})")
    wh["A1"].font = Font(color="FFFFFF", bold=True, size=11)
    wh["A1"].fill = NAVY_FILL
    hheaders = ["Sale ID", "Month", "Legacy hash (first 12)",
                "Target hash (first 12)", "Status", "Defect class"]
    for c, h in enumerate(hheaders, start=1):
        cell = wh.cell(row=2, column=c, value=h)
        cell.fill = NAVY_FILL
        cell.font = HEAD_FONT
        cell.border = BOX
        cell.alignment = Alignment(horizontal="center", vertical="center",
                                   wrap_text=True)
    for i, m in enumerate(mismatches):
        r = i + 3
        wh.cell(row=r, column=1, value=m["sale_id"])
        wh.cell(row=r, column=2,
               value=f"{MONTH_NAMES[m['month'][5:]]} {m['month'][:4]}")
        wh.cell(row=r, column=3, value=m["legacy_hash"][:12])
        wh.cell(row=r, column=4, value=m["target_hash"][:12])
        wh.cell(row=r, column=5, value="mismatch")
        wh.cell(row=r, column=6,
               value=mismatch_class.get(m["sale_id"], "unexplained"))
        for c in range(1, 7):
            wh.cell(row=r, column=c).border = BOX
            wh.cell(row=r, column=c).font = BODY_FONT
    r = 21
    wh.cell(row=r, column=1, value="TOTAL MISMATCHES").font = Font(bold=True, size=11)
    wh.cell(row=r, column=5, value=f"=COUNTA(A3:A20)").font = Font(bold=True, size=11)
    for c in range(1, 7):
        wh.cell(row=r, column=c).border = BOX
        wh.cell(row=r, column=c).fill = LIGHT_FILL
    for i, w in enumerate([12, 12, 22, 22, 12, 16], start=1):
        wh.column_dimensions[get_column_letter(i)].width = w
    wh.freeze_panes = "A3"
    wh.sheet_properties.pageSetUpPr.fitToPage = True
    wh.page_setup.orientation = "landscape"
    wh.page_setup.fitToWidth = 1
    wh.page_setup.fitToHeight = 1

    # ================= Defects =================
    wd = wb.create_sheet("Defects")
    wd.merge_cells("A1:F1")
    wd["A1"] = f"DEFECT REGISTER — every defect found ({len(defects)} rows)"
    wd["A1"].font = Font(color="FFFFFF", bold=True, size=11)
    wd["A1"].fill = NAVY_FILL
    dheaders = ["Defect type", "Sale ID", "Month", "Detail",
                "Revenue impact (PKR)", "Signed impact (PKR)"]
    for c, h in enumerate(dheaders, start=1):
        cell = wd.cell(row=2, column=c, value=h)
        cell.fill = NAVY_FILL
        cell.font = HEAD_FONT
        cell.border = BOX
        cell.alignment = Alignment(horizontal="center", vertical="center",
                                   wrap_text=True)
    for i, d in enumerate(defects):
        r = i + 3
        wd.cell(row=r, column=1, value=d["defect_type"])
        wd.cell(row=r, column=2, value=d["sale_id"])
        wd.cell(row=r, column=3,
               value=f"{MONTH_NAMES[d['month'][5:]]} {d['month'][:4]}")
        wd.cell(row=r, column=4, value=d["detail"])
        wd.cell(row=r, column=5, value=d["revenue_impact_pkr"])
        wd.cell(row=r, column=5).number_format = PKR_FMT
        # dropped revenue is money LOST, so it signs negative; amount
        # deltas are already signed; duplicates add to the target.
        wd.cell(row=r, column=6,
               value=f"=IF(A{r}=\"dropped_row\",-E{r},E{r})")
        wd.cell(row=r, column=6).number_format = PKR_FMT
        for c in range(1, 7):
            wd.cell(row=r, column=c).border = BOX
            wd.cell(row=r, column=c).font = BODY_FONT
            wd.cell(row=r, column=c).alignment = Alignment(
                wrap_text=True, vertical="top")
        wd.row_dimensions[r].height = 30
    r = 35
    wd.cell(row=r, column=1, value="TOTAL").font = Font(bold=True, size=11)
    wd.cell(row=r, column=5, value="=SUM(E3:E34)").font = Font(bold=True, size=11)
    wd.cell(row=r, column=5).number_format = PKR_FMT
    wd.cell(row=r, column=6, value="=SUM(F3:F34)").font = Font(bold=True, size=11)
    wd.cell(row=r, column=6).number_format = PKR_FMT
    wd.cell(row=r, column=4,
           value="Signed impact total = the revenue gap "
                 "(legacy − migrated)").font = BODY_FONT
    for c in range(1, 7):
        wd.cell(row=r, column=c).border = BOX
        wd.cell(row=r, column=c).fill = LIGHT_FILL
    for i, w in enumerate([16, 12, 12, 72, 19, 19], start=1):
        wd.column_dimensions[get_column_letter(i)].width = w
    wd.freeze_panes = "A3"
    wd.sheet_properties.pageSetUpPr.fitToPage = True
    wd.page_setup.orientation = "landscape"
    wd.page_setup.fitToWidth = 1
    wd.page_setup.fitToHeight = 1

    # ================= Lineage =================
    wl = wb.create_sheet("Lineage")
    wl.column_dimensions["A"].width = 20
    wl.column_dimensions["B"].width = 20
    wl.column_dimensions["C"].width = 76
    wl.merge_cells("A1:C1")
    wl["A1"] = "Lineage — Beas Mart post-migration validation"
    wl["A1"].font = TITLE_FONT
    wl.merge_cells("A2:C2")
    wl["A2"] = ("legacy_sales.csv (900) → staging_legacy → legacy_sales  ·  "
                "migrated_sales.csv (890) → staging_target → target_sales  ·  "
                "sql/01–05 → recon tables  ·  src/reconcile.py → verdict")
    wl["A2"].font = SUB_FONT
    wl["A2"].alignment = Alignment(wrap_text=True, vertical="top")
    wl.row_dimensions[2].height = 30
    for c, h in enumerate(["Legacy column", "Target column", "Rule / what happened"],
                          start=1):
        cell = wl.cell(row=4, column=c, value=h)
        cell.fill = NAVY_FILL
        cell.font = HEAD_FONT
        cell.border = BOX
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for i, (a, b, c) in enumerate(field_mapping(summary)):
        r = i + 5
        wl.cell(row=r, column=1, value=a)
        wl.cell(row=r, column=2, value=b)
        wl.cell(row=r, column=3, value=c)
        for col in range(1, 4):
            cell = wl.cell(row=r, column=col)
            cell.border = BOX
            cell.font = BODY_FONT
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        wl.row_dimensions[r].height = 30
    r = 16
    wl.merge_cells(f"A{r}:C{r}")
    wl.cell(row=r, column=1,
           value="What is deliberately NOT carried over: nothing. Every legacy "
                 "column has a target column and every legacy key should have "
                 "a target row — the 12 dropped keys are defects, not design, "
                 "and the 2 duplicate keys are defects to delete, not rows to keep.")
    wl.cell(row=r, column=1).font = BODY_FONT
    wl.cell(row=r, column=1).alignment = Alignment(wrap_text=True, vertical="top")
    wl.row_dimensions[r].height = 45

    # ================= Data Dictionary =================
    wdd = wb.create_sheet("Data Dictionary")
    wdd.column_dimensions["A"].width = 30
    wdd.column_dimensions["B"].width = 22
    wdd.column_dimensions["C"].width = 78
    wdd.merge_cells("A1:C1")
    wdd["A1"] = "Data dictionary — Beas Mart SAMPLE data"
    wdd["A1"].font = TITLE_FONT
    rows = [
        ("FILE / TABLE", "COLUMN", "MEANING"),
        ("data/raw/legacy_sales.csv", "sale_id",
         "Sale-line key, S-nnnn (900 lines, Jan–Jun 2026). The source of truth."),
        ("data/raw/legacy_sales.csv", "sale_date",
         "Date of the sale, ISO YYYY-MM-DD."),
        ("data/raw/legacy_sales.csv", "order_id / customer_id",
         "Order number and customer code (CUST-nnn, 400-customer pool)."),
        ("data/raw/legacy_sales.csv", "channel",
         "Store, Online or WhatsApp."),
        ("data/raw/legacy_sales.csv", "product / category",
         "25 products in 5 categories."),
        ("data/raw/legacy_sales.csv", "qty / unit_price_pkr",
         "Quantity and selling price per unit."),
        ("data/raw/legacy_sales.csv", "line_amount_pkr",
         "qty × unit_price — the line's value."),
        ("data/raw/migrated_sales.csv", "same 10 columns",
         f"The target after the move "
         f"({summary['counts']['migrated_rows']} lines). Same columns, same "
         f"keys — with {summary['counts']['total_defects']} planted defects "
         f"the recon must find."),
        ("data/raw/data_manifest.json", "planted_defects",
         "The planted-defect list (counts + sale_ids) the checks verify against."),
        ("KPI — row diff", "recon_rowcount",
         f"Legacy rows − target rows, by month. {total['row_diff']} rows "
         f"short overall."),
        ("KPI — revenue diff", "recon_rowcount",
         f"Target revenue − legacy revenue, by month. "
         f"{money(total['revenue_diff_pkr'])} overall "
         f"({total['revenue_diff_pct']:.2f}%)."),
        ("KPI — dropped revenue %", "recon_verdict",
         f"Dropped revenue ÷ legacy revenue = "
         f"{summary['revenue']['dropped_revenue_pct']:.2f}% — above the "
         f"{summary['verdict_rule']['dropped_revenue_pct_limit']}% limit."),
        ("KPI — checksum", "recon_checksum",
         f"sha256 of the canonical row string, legacy vs target (first "
         f"occurrence per key). {summary['counts']['checksum_mismatch']} "
         f"mismatches of {summary['counts']['matched_keys']} matched keys."),
        ("KPI — amount diff", "recon_value_diff",
         f"Target amount − legacy amount per matched key. "
         f"{summary['counts']['amount_diffs']} rows, total absolute "
         f"difference "
         f"{money(summary['revenue']['total_abs_amount_diff_pkr'])}."),
        ("Verdict rule", "src/reconcile.py",
         "NO-GO if dropped revenue > 0.5%, OR any amount differs, OR any "
         "key is duplicated. CONDITIONAL GO if only cosmetic defects remain. "
         "GO if zero defects."),
        ("Verdict — worst / best month", "Verdict C14 / C15",
         "MINIFS / MAXIFS over the monthly variance % column, written "
         "with the _xlfn. prefix so LibreOffice recalculates them."),
        ("Verdict — average variance", "Verdict C16",
         "AGGREGATE(1, 6, …) — average ignoring errors — also _xlfn.-prefixed."),
        ("DATABASE", "data/processed/beas.db",
         "SQLite (staging_legacy, staging_target, legacy_sales, "
         "target_sales, recon_*). Rebuilds from the scripts; never uploaded."),
    ]
    r = 3
    for a, b, c in rows:
        wdd.cell(row=r, column=1, value=a)
        wdd.cell(row=r, column=2, value=b)
        wdd.cell(row=r, column=3, value=c)
        for col in range(1, 4):
            cell = wdd.cell(row=r, column=col)
            cell.border = BOX
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if r == 3:
                cell.fill = NAVY_FILL
                cell.font = HEAD_FONT
            else:
                cell.font = BODY_FONT
        wdd.row_dimensions[r].height = 30 if r > 3 else 18
        r += 1

    # ================= Verdict (cover) =================
    cov = wb.create_sheet("Verdict", 0)
    cov.sheet_properties.pageSetUpPr.fitToPage = True
    cov.page_setup.orientation = "portrait"
    cov.page_setup.paperSize = cov.PAPERSIZE_A4
    cov.page_setup.fitToWidth = 1
    cov.page_setup.fitToHeight = 0
    for col, w in zip("ABCDEF", (36, 20, 20, 15, 15, 16)):
        cov.column_dimensions[col].width = w

    cov.merge_cells("A1:F1")
    cov["A1"] = "Beas Mart — Post-Migration Data Validation Pack"
    cov["A1"].font = TITLE_FONT
    cov.merge_cells("A2:F2")
    cov["A2"] = ("January–June 2026  ·  The move already happened — did "
                 "anything break?  ·  SAMPLE data — fictional general store, "
                 "Faisalabad")
    cov["A2"].font = SUB_FONT
    cov.merge_cells("A3:F3")
    cov["A3"] = ("Every number below is a live formula on the Rowcount Recon, "
                 "Key Coverage, Value Diffs, Checksum and Defects sheets")
    cov["A3"].font = SMALL_FONT

    section_head(cov, 4, "THE VERDICT")
    cov.merge_cells("A5:B5")
    cov["A5"] = "Verdict"
    cov["A5"].font = Font(bold=True, size=12)
    cov["A5"].border = BOX
    cov.merge_cells("C5:D5")
    v = cov.cell(row=5, column=3, value=summary["verdict"])
    v.font = RED_FONT
    v.border = BOX
    v.fill = RED_FILL
    v.alignment = Alignment(horizontal="center", vertical="center")
    cov.merge_cells("E5:F5")
    cov.cell(row=5, column=5,
            value="Do not sign off — fix, re-run, re-validate").font = BODY_FONT
    cov.cell(row=5, column=5).border = BOX
    cov.row_dimensions[5].height = 24

    cov.merge_cells("A6:B6")
    cov["A6"] = "KPI"
    cov.merge_cells("C6:D6")
    cov["C6"] = "Value"
    cov.merge_cells("E6:F6")
    cov["E6"] = "Note"
    for col in ("A6", "C6", "E6"):
        cov[col].fill = NAVY_FILL
        cov[col].font = HEAD_FONT
        cov[col].alignment = Alignment(horizontal="center", vertical="center")
        cov[col].border = BOX

    rev = summary["revenue"]
    cards = [
        ("Legacy rows", "='Rowcount Recon'!B8", "PKR",
         f"{summary['counts']['legacy_rows']} sale lines in the source file"),
        ("Migrated rows", "='Rowcount Recon'!C8", "PKR",
         f"{summary['counts']['migrated_rows']} lines arrived "
         f"({summary['counts']['dropped_keys']} dropped, "
         f"{summary['counts']['duplicate_keys']} duplicated)"),
        ("Dropped keys", "=COUNTA('Key Coverage'!A3:A14)", "num",
         "2 per month, every month"),
        ("Legacy revenue (PKR)", "='Rowcount Recon'!E8", "PKR",
         "the source of truth"),
        ("Migrated revenue (PKR)", "='Rowcount Recon'!F8", "PKR",
         "as stored in the target file"),
        ("Revenue gap (PKR)", "='Rowcount Recon'!G8", "PKR",
         f"{rev['revenue_diff_pct']:.2f}% of legacy revenue"),
        ("Dropped revenue (PKR)", "=SUM('Key Coverage'!C3:C14)", "PKR",
         f"{rev['dropped_revenue_pct']:.2f}% of legacy revenue — above the "
         f"{summary['verdict_rule']['dropped_revenue_pct_limit']}% limit"),
        ("Worst month variance (MINIFS)",
         "=_xlfn.MINIFS('Rowcount Recon'!H2:H7,'Rowcount Recon'!H2:H7,\"<0\")",
         "pct",
         "=\"Worst month: \"&INDEX('Rowcount Recon'!A2:A7,MATCH(_xlfn.MINIFS("
         "'Rowcount Recon'!H2:H7,'Rowcount Recon'!H2:H7,\"<0\"),"
         "'Rowcount Recon'!H2:H7,0))"),
        ("Best month variance (MAXIFS)",
         "=_xlfn.MAXIFS('Rowcount Recon'!H2:H7,'Rowcount Recon'!H2:H7,\">-1\")",
         "pct",
         "=\"Best month: \"&INDEX('Rowcount Recon'!A2:A7,MATCH(_xlfn.MAXIFS("
         "'Rowcount Recon'!H2:H7,'Rowcount Recon'!H2:H7,\">-1\"),"
         "'Rowcount Recon'!H2:H7,0))"),
        ("Average monthly variance (AGGREGATE)",
         "=_xlfn.AGGREGATE(1,6,'Rowcount Recon'!H2:H7)", "pct",
         "average of the 6 monthly variances, errors ignored"),
        ("Checksum mismatches", "=COUNTA('Checksum'!A3:A20)", "num",
         f"of {summary['counts']['matched_keys']} matched keys"),
        ("Total defects", "=COUNTA('Defects'!A3:A34)", "num",
         "every one named in the Defects sheet"),
    ]
    for i, (label, formula, kind, note) in enumerate(cards):
        r = 7 + i
        cov.merge_cells(f"A{r}:B{r}")
        cov.cell(row=r, column=1, value=label).font = BODY_FONT
        cov.cell(row=r, column=1).border = BOX
        cov.merge_cells(f"C{r}:D{r}")
        v = cov.cell(row=r, column=3, value=formula)
        v.border = BOX
        v.font = Font(bold=True, size=11)
        if kind == "PKR":
            v.number_format = PKR_FMT
        elif kind == "pct":
            v.number_format = PCT_FMT
        cov.merge_cells(f"E{r}:F{r}")
        n = cov.cell(row=r, column=5)
        n.border = BOX
        n.font = BODY_FONT
        n.value = note

    sr = 20
    section_head(cov, sr, "WHY NO-GO — THE THREE REASONS")
    sr += 1
    for j, reason in enumerate(summary["verdict_reasons"], start=1):
        cov.merge_cells(f"A{sr}:F{sr}")
        cell = cov.cell(row=sr, column=1, value=f"{j}. {reason}")
        cell.font = BODY_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        cov.row_dimensions[sr].height = 30
        sr += 1
    sr += 1
    section_head(cov, sr, "DEFECTS BY CLASS — LIVE COUNTS FROM THE DEFECT REGISTER")
    sr += 1
    cov.merge_cells(f"A{sr}:B{sr}")
    cov.cell(row=sr, column=1, value="Defect class").font = HEAD_FONT
    cov.cell(row=sr, column=1).fill = NAVY_FILL
    cov.cell(row=sr, column=1).border = BOX
    cov.merge_cells(f"C{sr}:D{sr}")
    cov.cell(row=sr, column=3, value="Count").font = HEAD_FONT
    cov.cell(row=sr, column=3).fill = NAVY_FILL
    cov.cell(row=sr, column=3).border = BOX
    cov.merge_cells(f"E{sr}:F{sr}")
    cov.cell(row=sr, column=5, value="Signed revenue impact (PKR)").font = HEAD_FONT
    cov.cell(row=sr, column=5).fill = NAVY_FILL
    cov.cell(row=sr, column=5).border = BOX
    sr += 1
    class_rows = [
        ("dropped_row", "Dropped rows — never arrived"),
        ("amount_altered", "Amount altered — money changed"),
        ("truncated_text", "Truncated text — product names cut"),
        ("duplicate_key", "Duplicate keys — counted twice"),
        ("type_drift", "Type drift — dates as DD/MM/YYYY text"),
    ]
    class_first = sr
    for dtype, label in class_rows:
        cov.merge_cells(f"A{sr}:B{sr}")
        cov.cell(row=sr, column=1, value=label).font = BODY_FONT
        cov.cell(row=sr, column=1).border = BOX
        cov.merge_cells(f"C{sr}:D{sr}")
        v = cov.cell(row=sr, column=3,
                    value=f"=COUNTIF(Defects!A3:A34,\"{dtype}\")")
        v.font = Font(bold=True, size=11)
        v.border = BOX
        cov.merge_cells(f"E{sr}:F{sr}")
        v = cov.cell(row=sr, column=5,
                    value=f"=SUMIF(Defects!A3:A34,\"{dtype}\",Defects!F3:F34)")
        v.font = Font(bold=True, size=11)
        v.border = BOX
        v.number_format = PKR_FMT
        sr += 1
    cov.merge_cells(f"A{sr}:B{sr}")
    cov.cell(row=sr, column=1, value="TOTAL").font = Font(bold=True, size=11)
    cov.cell(row=sr, column=1).border = BOX
    cov.cell(row=sr, column=1).fill = LIGHT_FILL
    cov.merge_cells(f"C{sr}:D{sr}")
    v = cov.cell(row=sr, column=3, value=f"=SUM(C{class_first}:C{sr - 1})")
    v.font = Font(bold=True, size=11)
    v.border = BOX
    v.fill = LIGHT_FILL
    cov.merge_cells(f"E{sr}:F{sr}")
    v = cov.cell(row=sr, column=5, value=f"=SUM(E{class_first}:E{sr - 1})")
    v.font = Font(bold=True, size=11)
    v.border = BOX
    v.fill = LIGHT_FILL
    v.number_format = PKR_FMT
    sr += 2
    section_head(cov, sr, "WHAT MUST HAPPEN BEFORE SIGN-OFF")
    sr += 1
    for j, fix in enumerate(summary["fix_list"], start=1):
        cov.merge_cells(f"A{sr}:F{sr}")
        cell = cov.cell(row=sr, column=1, value=f"{j}. {fix}")
        cell.font = BODY_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        cov.row_dimensions[sr].height = max(
            30, 15 * math.ceil(len(cell.value) / 130))
        sr += 1
    sr += 1
    section_head(cov, sr, "THE MONEY IN TWO PICTURES")
    chart_row = sr + 1
    img1 = XLImage(str(ROOT / "outputs" / "monthly_variance.png"))
    img1.width, img1.height = 760, 334
    cov.add_image(img1, f"A{chart_row}")
    img2 = XLImage(str(ROOT / "outputs" / "revenue_bridge.png"))
    img2.width, img2.height = 760, 334
    cov.add_image(img2, f"A{chart_row + 19}")
    foot_row = chart_row + 38
    cov.merge_cells(f"A{foot_row}:F{foot_row}")
    cov.cell(row=foot_row, column=1, value=(
        f"SAMPLE — Beas Mart is fictional; the "
        f"{summary['counts']['legacy_rows']} legacy lines and the "
        f"{summary['counts']['migrated_rows']} migrated lines are generated "
        f"with seed 34, and the {summary['counts']['total_defects']} defects "
        "were planted on purpose so the reconciliation could be proven "
        "against them. What is real is the method: every number above is a "
        "live formula, recomputed from the loaded files. Worst/best month "
        "use MINIFS/MAXIFS and the average month uses AGGREGATE, written "
        "with the _xlfn. prefix so LibreOffice recalculates them. Legacy "
        f"revenue {money(rev['legacy_revenue_pkr'])} · migrated "
        f"{money(rev['migrated_revenue_pkr'])} · gap "
        f"{money(rev['revenue_diff_pkr'])} · dropped "
        f"{money(rev['dropped_revenue_pkr'])} · verdict "
        f"{summary['verdict']}."
    )).font = SMALL_FONT
    cov.cell(row=foot_row, column=1).alignment = Alignment(
        wrap_text=True, vertical="top")
    cov.row_dimensions[foot_row].height = 60

    wb.save(OUT)
    print(f"wrote {OUT.name} — sheets: {wb.sheetnames}")


if __name__ == "__main__":
    main()
