"""Answer-key tests.

1. Rule engine on ground-truth label data: every planted problem caught, no false alarms.
2. Full pipeline on the cached REAL Gemini responses (offline mode). Known Gemini mistakes are xfail(strict=True),
   so they stay visible, and the test alerts us if a future cache refresh changes them.
"""
import json
import zipfile

import pytest

from labelcheck import ROOT
from labelcheck.pipeline import run_inspection
from labelcheck.generate_samples import PRODUCTS, label_data
from labelcheck.recommendations import DRAFT_TAG
from labelcheck.rules import check_label, load_checklist
from labelcheck.schemas import LabelData

ANSWER = json.loads((ROOT / "sample_data" / "answer_key.json").read_text(encoding="utf-8"))

# Real mistakes made by Gemini on the sample data (see README "Real Gemini accuracy").
KNOWN_GEMINI_MISSES = {
    "08_ELEC-001.png": "Gemini returned country_of_origin='Malaysia', inferred from the manufacturer address; "
                       "the label has no country-of-origin statement.",
}


@pytest.mark.parametrize("filename", sorted(ANSWER["labels"]))
def test_rule_engine_on_ground_truth(filename):
    sku = ANSWER["labels"][filename]["sku"]
    truth = LabelData(**label_data(next(p for p in PRODUCTS if p["sku"] == sku)))
    found = sorted(i.rule_id for i in check_label(truth, load_checklist()))
    assert found == ANSWER["labels"][filename]["expected_issues"]


@pytest.fixture(scope="module")
def inspection(tmp_path_factory):
    labels = sorted((ROOT / "sample_data" / "labels").glob("*.png"))
    return run_inspection(labels, ROOT / "sample_data" / "invoice.pdf", out_dir=tmp_path_factory.mktemp("out"), mode="offline")


def test_all_labels_processed(inspection):
    assert {r.filename for r in inspection.results} == set(ANSWER["labels"])


@pytest.mark.parametrize("filename", [
    pytest.param(f, marks=pytest.mark.xfail(strict=True, reason=KNOWN_GEMINI_MISSES[f])) if f in KNOWN_GEMINI_MISSES else f
    for f in sorted(ANSWER["labels"])])
def test_gemini_label_issues_match_answer_key(inspection, filename):
    result = next(r for r in inspection.results if r.filename == filename)
    expected = ANSWER["labels"][filename]
    assert result.label.sku == expected["sku"]
    assert sorted(i.rule_id for i in result.issues) == expected["expected_issues"]


def test_invoice_findings_match_answer_key(inspection):
    got = {}
    for f in inspection.invoice_findings:
        got.setdefault(f.kind, []).append(f.sku)
    for kind, skus in ANSWER["invoice"].items():
        assert sorted(got.get(kind, [])) == sorted(skus), kind
    assert set(got) <= set(ANSWER["invoice"])


def test_missing_arabic_gets_draft_translation(inspection):
    for r in inspection.results:
        for i in r.issues:
            if i.rule_id == "arabic_language":
                assert DRAFT_TAG in i.draft_translation
                assert any("\u0600" <= ch <= "\u06ff" for ch in i.draft_translation)


def test_status_values(inspection):
    status = {r.label.sku: r.status for r in inspection.results}
    assert status["FOOD-001"] == "PASS" and status["FOOD-004"] == "REVIEW" and status["FOOD-002"] == "FAIL"


def test_package_contents(inspection):
    names = zipfile.ZipFile(inspection.package).namelist()
    assert any(n.endswith(".xlsx") for n in names)
    assert any(n.endswith(".docx") for n in names)
    assert "checklist.yaml" in names
