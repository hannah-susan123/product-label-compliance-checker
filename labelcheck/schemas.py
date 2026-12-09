"""Pydantic data models shared by extraction, rules and reports."""
from typing import Literal, Optional

from pydantic import BaseModel, Field


class LabelData(BaseModel):
    sku: Optional[str] = Field(None, description="Product code printed on the label, e.g. FOOD-001")
    product_name: Optional[str] = None
    category: Optional[Literal["food", "cosmetics", "electronics"]] = None
    net_quantity: Optional[str] = Field(None, description="e.g. '200 g', '250 ml', '1 unit'")
    manufacturer_name: Optional[str] = None
    manufacturer_address: Optional[str] = None
    country_of_origin: Optional[str] = None
    production_date: Optional[str] = None
    expiry_date: Optional[str] = None
    batch_number: Optional[str] = None
    ingredients: Optional[str] = Field(None, description="Ingredients or composition text")
    warnings: Optional[str] = None
    languages: list[str] = Field(default_factory=list, description="ISO 639-1 codes of languages on the label, e.g. ['en','ar']")
    key_text_english: Optional[str] = Field(None, description="Main English label text (name, quantity, warnings) for translation")


class InvoiceLine(BaseModel):
    sku: Optional[str] = None
    description: Optional[str] = None
    net_quantity: Optional[str] = None
    quantity: Optional[int] = None
    unit_price: Optional[float] = None
    line_total: Optional[float] = None


class InvoiceData(BaseModel):
    invoice_number: Optional[str] = None
    supplier: Optional[str] = None
    date: Optional[str] = None
    currency: Optional[str] = None
    line_items: list[InvoiceLine] = Field(default_factory=list)


class Issue(BaseModel):
    rule_id: str
    description: str
    suggestion: str
    draft_translation: Optional[str] = None


class InvoiceFinding(BaseModel):
    kind: Literal["missing_label", "quantity_mismatch", "label_not_on_invoice"]
    sku: Optional[str]
    detail: str


class ProductResult(BaseModel):
    filename: str
    label: LabelData
    issues: list[Issue] = Field(default_factory=list)
    invoice_findings: list[InvoiceFinding] = Field(default_factory=list)

    @property
    def status(self) -> str:
        if self.issues:
            return "FAIL"
        if self.invoice_findings:
            return "REVIEW"
        return "PASS"
