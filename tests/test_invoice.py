from labelcheck.rules import cross_check_invoice
from labelcheck.schemas import InvoiceData, InvoiceLine, LabelData


def inv(*lines):
    return InvoiceData(invoice_number="I1", line_items=[InvoiceLine(sku=s, description=s, net_quantity=q, quantity=1)
                                                        for s, q in lines])


def test_all_matching_gives_no_findings():
    labels = [LabelData(sku="A-1", net_quantity="200 g"), LabelData(sku="B-1", net_quantity="1 unit")]
    assert cross_check_invoice(labels, inv(("A-1", "200g"), ("b-1", "1 unit"))) == []


def test_invoice_item_without_label():
    f = cross_check_invoice([LabelData(sku="A-1", net_quantity="200 g")], inv(("A-1", "200 g"), ("Z-9", "5 g")))
    assert [(x.kind, x.sku) for x in f] == [("missing_label", "Z-9")]


def test_quantity_mismatch():
    f = cross_check_invoice([LabelData(sku="A-1", net_quantity="200 g")], inv(("A-1", "250 g")))
    assert [(x.kind, x.sku) for x in f] == [("quantity_mismatch", "A-1")]


def test_label_not_on_invoice():
    f = cross_check_invoice([LabelData(sku="A-1"), LabelData(sku="B-1")], inv(("A-1", None)))
    assert [(x.kind, x.sku) for x in f] == [("label_not_on_invoice", "B-1")]


def test_unknown_quantity_is_not_a_mismatch():
    assert cross_check_invoice([LabelData(sku="A-1", net_quantity=None)], inv(("A-1", "200 g"))) == []
