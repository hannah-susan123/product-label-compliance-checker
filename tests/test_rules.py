import pytest

from labelcheck.rules import check_label, load_checklist, normalise_quantity
from labelcheck.schemas import LabelData

CHECKLIST = load_checklist()


def full_label(**overrides):
    base = dict(sku="X-1", product_name="Test", category="food", net_quantity="200 g", manufacturer_name="M",
                manufacturer_address="1 Road, City", country_of_origin="Cyprus", production_date="01/01/2026",
                expiry_date="01/01/2027", batch_number="B1", ingredients="Water", warnings=None, languages=["en", "ar"])
    base.update(overrides)
    return LabelData(**base)


def ids(label):
    return [i.rule_id for i in check_label(label, CHECKLIST)]


def test_complete_food_label_passes():
    assert ids(full_label()) == []


@pytest.mark.parametrize("field", ["product_name", "net_quantity", "manufacturer_name", "manufacturer_address",
                                   "country_of_origin", "production_date", "expiry_date", "batch_number", "ingredients"])
def test_each_missing_field_is_flagged(field):
    assert ids(full_label(**{field: None})) == [field]


@pytest.mark.parametrize("value", ["", "  ", "N/A", "none"])
def test_blank_like_values_count_as_missing(value):
    assert ids(full_label(batch_number=value)) == ["batch_number"]


def test_missing_arabic_flagged():
    assert ids(full_label(languages=["en"])) == ["arabic_language"]


def test_language_codes_case_insensitive():
    assert ids(full_label(languages=["EN", "AR"])) == []


def test_cosmetics_need_warnings_food_does_not():
    assert ids(full_label(category="cosmetics")) == ["warnings"]
    assert ids(full_label(category="food", warnings=None)) == []


def test_electronics_do_not_need_expiry_or_ingredients():
    label = full_label(category="electronics", expiry_date=None, ingredients=None, warnings="Keep dry")
    assert ids(label) == []


def test_every_rule_has_a_suggestion():
    assert all(r["suggestion"].strip() for r in CHECKLIST["rules"])


@pytest.mark.parametrize("a,b", [("200 g", "200G"), ("Net Wt. 200 g", "200 g"), ("1 unit", "1 units"), ("0.5 l", "0.50 L")])
def test_quantity_normalisation_equal(a, b):
    assert normalise_quantity(a) == normalise_quantity(b)


def test_quantity_normalisation_different():
    assert normalise_quantity("250 g") != normalise_quantity("200 g")
