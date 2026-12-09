"""End-to-end: extract -> verify -> recommend -> report."""
from dataclasses import dataclass
from pathlib import Path

from . import ROOT
from .extractor import Extractor
from .recommendations import add_recommendations
from .reports import build_package
from .rules import check_label, cross_check_invoice, load_checklist
from .schemas import InvoiceData, InvoiceFinding, ProductResult


@dataclass
class Inspection:
    results: list[ProductResult]
    invoice: InvoiceData
    invoice_findings: list[InvoiceFinding]
    package: Path | None


def run_inspection(label_paths, invoice_path, out_dir=ROOT / "output", mode="auto",
                   checklist_path=ROOT / "checklist.yaml", make_package=True) -> Inspection:
    extractor = Extractor(mode=mode)
    checklist = load_checklist(checklist_path)
    results = []
    for p in sorted(map(Path, label_paths)):
        label = extractor.extract_label(p)
        results.append(ProductResult(filename=p.name, label=label, issues=check_label(label, checklist)))
    invoice = extractor.extract_invoice(invoice_path)
    findings = cross_check_invoice([r.label for r in results], invoice)
    for r in results:
        r.invoice_findings = [f for f in findings if f.sku and r.label.sku and f.sku == r.label.sku.upper()
                              and f.kind != "label_not_on_invoice"]
        add_recommendations(r, extractor)
    package = build_package(results, invoice, findings, out_dir, checklist_path) if make_package else None
    return Inspection(results, invoice, findings, package)


if __name__ == "__main__":
    import sys
    mode = sys.argv[1] if len(sys.argv) > 1 else "offline"
    ins = run_inspection(sorted((ROOT / "sample_data" / "labels").glob("*.png")),
                         ROOT / "sample_data" / "invoice.pdf", mode=mode)
    for r in ins.results:
        print(f"{r.status:6} {r.filename:32} {[i.rule_id for i in r.issues]}")
    for f in ins.invoice_findings:
        print("INVOICE", f.kind, f.detail)
    print("Package:", ins.package)
