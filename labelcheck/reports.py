"""Excel summary, Word inspection report and the final zip package."""
import json
import zipfile
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .schemas import InvoiceData, InvoiceFinding, ProductResult

FILLS = {"PASS": "C6EFCE", "REVIEW": "FFEB9C", "FAIL": "FFC7CE"}
DISCLAIMER = ("Checked against a SIMPLIFIED DEMO checklist inspired by UAE-style labelling rules. "
              "This is not an official standard; results must be verified by a qualified inspector.")


def write_excel(results: list[ProductResult], invoice_findings: list[InvoiceFinding], path: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    headers = ["File", "SKU", "Product", "Category", "Status", "Label issues", "Suggestions", "Invoice findings"]
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
    for r in results:
        ws.append([r.filename, r.label.sku, r.label.product_name, r.label.category, r.status,
                   "\n".join(i.description for i in r.issues) or "None",
                   "\n".join(i.suggestion for i in r.issues) or "-",
                   "\n".join(f.detail for f in r.invoice_findings) or "-"])
        ws.cell(ws.max_row, 5).fill = PatternFill("solid", fgColor=FILLS[r.status])
    for col, width in zip("ABCDEFGH", [26, 11, 26, 12, 9, 40, 60, 50]):
        ws.column_dimensions[col].width = width
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"

    inv = wb.create_sheet("Invoice check")
    inv.append(["Finding", "SKU", "Detail"])
    for c in inv[1]:
        c.font = Font(bold=True)
    for f in invoice_findings:
        inv.append([f.kind, f.sku, f.detail])
    inv.column_dimensions["A"].width, inv.column_dimensions["C"].width = 22, 90
    wb.create_sheet("Notes").append([DISCLAIMER])
    wb.save(path)
    return path


def write_word(results: list[ProductResult], invoice: InvoiceData, invoice_findings: list[InvoiceFinding], path: Path) -> Path:
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10.5)

    # Cover page
    for _ in range(6):
        doc.add_paragraph()
    t = doc.add_paragraph("Product Label Inspection Report")
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t.runs[0].font.size, t.runs[0].bold = Pt(26), True
    for line in [f"Supplier: {invoice.supplier or '-'}", f"Invoice: {invoice.invoice_number or '-'} ({invoice.date or '-'})",
                 f"Report date: {date.today():%d %B %Y}", f"Products inspected: {len(results)}"]:
        p = doc.add_paragraph(line)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = doc.add_paragraph(DISCLAIMER)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.runs[0].italic = True
    doc.add_page_break()

    # Summary
    doc.add_heading("1. Summary", level=1)
    counts = {s: sum(r.status == s for r in results) for s in ("PASS", "REVIEW", "FAIL")}
    doc.add_paragraph(f"PASS: {counts['PASS']}    REVIEW: {counts['REVIEW']}    FAIL: {counts['FAIL']}    "
                      f"Invoice findings: {len(invoice_findings)}")
    table = doc.add_table(rows=1, cols=4)
    table.style = "Light Grid Accent 1"
    for cell, h in zip(table.rows[0].cells, ["SKU", "Product", "Status", "Issues"]):
        cell.text = h
    for r in results:
        row = table.add_row().cells
        row[0].text, row[1].text, row[2].text = r.label.sku or "-", r.label.product_name or "-", r.status
        row[3].text = str(len(r.issues))

    # Per-product findings
    doc.add_heading("2. Findings per product", level=1)
    for r in results:
        doc.add_heading(f"{r.label.sku or '?'} - {r.label.product_name or r.filename} [{r.status}]", level=2)
        doc.add_paragraph(f"Source image: {r.filename}")
        if not r.issues:
            doc.add_paragraph("All checklist items present.")
        for i in r.issues:
            p = doc.add_paragraph(style="List Bullet")
            run = p.add_run(f"Missing: {i.description}. ")
            run.bold = True
            run.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)
            p.add_run(f"Suggestion: {i.suggestion}")
            if i.draft_translation:
                doc.add_paragraph(i.draft_translation)
        for f in r.invoice_findings:
            doc.add_paragraph(f"Invoice: {f.detail}", style="List Bullet")

    # Invoice check
    doc.add_heading("3. Invoice cross-check", level=1)
    if not invoice_findings:
        doc.add_paragraph("Invoice and labels match.")
    for f in invoice_findings:
        doc.add_paragraph(f"[{f.kind}] {f.detail}", style="List Bullet")
    doc.save(path)
    return path


def build_package(results, invoice, invoice_findings, out_dir: Path, checklist_path: Path) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = f"{date.today():%Y%m%d}"
    xlsx = write_excel(results, invoice_findings, out_dir / f"inspection_summary_{stamp}.xlsx")
    docx = write_word(results, invoice, invoice_findings, out_dir / f"inspection_report_{stamp}.docx")
    data = out_dir / f"inspection_data_{stamp}.json"
    data.write_text(json.dumps({
        "invoice": invoice.model_dump(),
        "products": [r.model_dump() | {"status": r.status} for r in results],
        "invoice_findings": [f.model_dump() for f in invoice_findings],
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    zip_path = out_dir / f"inspection_package_{stamp}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in (xlsx, docx, data, Path(checklist_path)):
            z.write(f, f.name)
    return zip_path
