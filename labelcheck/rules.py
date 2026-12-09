"""Rule engine: plain Python, no AI. Checks labels against the checklist and cross-checks the invoice."""
import re
from pathlib import Path

import yaml

from . import ROOT
from .schemas import InvoiceData, InvoiceFinding, Issue, LabelData

MISSING_VALUES = {"", "n/a", "na", "none", "null", "-", "not stated", "unknown"}


def load_checklist(path: Path = ROOT / "checklist.yaml") -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def is_missing(value) -> bool:
    return value is None or str(value).strip().lower() in MISSING_VALUES


def check_label(label: LabelData, checklist: dict) -> list[Issue]:
    """Return one Issue per checklist rule the label fails."""
    category = label.category or "food"  # unknown category -> strictest common set
    issues = []
    for rule in checklist["rules"]:
        if category not in rule["applies_to"]:
            continue
        if "language" in rule:
            failed = rule["language"] not in [l.lower() for l in label.languages]
        else:
            failed = is_missing(getattr(label, rule["field"]))
        if failed:
            issues.append(Issue(rule_id=rule["id"], description=rule["description"], suggestion=rule["suggestion"]))
    return issues


def normalise_quantity(text) -> str | None:
    """'200 g' / '200G' / 'Net Wt. 200 g' -> '200g'."""
    if is_missing(text):
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*(kg|g|ml|l|units?|pcs?)\b", str(text).lower())
    if not m:
        return str(text).lower().replace(" ", "")
    unit = {"units": "unit", "pcs": "unit", "pc": "unit"}.get(m.group(2), m.group(2))
    return f"{float(m.group(1)):g}{unit}"


def cross_check_invoice(labels: list[LabelData], invoice: InvoiceData) -> list[InvoiceFinding]:
    """Find invoice items with no label, labels not on the invoice, and net-quantity mismatches."""
    by_sku = {l.sku.upper(): l for l in labels if l.sku}
    invoice_skus = set()
    findings = []
    for line in invoice.line_items:
        sku = (line.sku or "").upper()
        invoice_skus.add(sku)
        label = by_sku.get(sku)
        if label is None:
            findings.append(InvoiceFinding(kind="missing_label", sku=sku or None,
                                           detail=f"Invoice item '{line.description}' ({sku}) has no matching label image."))
            continue
        inv_q, lab_q = normalise_quantity(line.net_quantity), normalise_quantity(label.net_quantity)
        if inv_q and lab_q and inv_q != lab_q:
            findings.append(InvoiceFinding(kind="quantity_mismatch", sku=sku,
                                           detail=f"Invoice states net quantity '{line.net_quantity}' but label states '{label.net_quantity}'."))
    for sku in by_sku:
        if sku not in invoice_skus:
            findings.append(InvoiceFinding(kind="label_not_on_invoice", sku=sku,
                                           detail=f"Label {sku} is not listed on the supplier invoice."))
    return findings
