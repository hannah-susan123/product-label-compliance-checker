"""End-to-end on the sample data in offline mode: every planted problem caught, no false alarms."""
import json
import zipfile

import pytest

from labelcheck import ROOT
from labelcheck.pipeline import run_inspection
from labelcheck.recommendations import DRAFT_TAG

ANSWER = json.loads((ROOT / "sample_data" / "answer_key.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def inspection(tmp_path_factory):
    labels = sorted((ROOT / "sample_data" / "labels").glob("*.png"))
    return run_inspection(labels, ROOT / "sample_data" / "invoice.pdf", out_dir=tmp_path_factory.mktemp("out"), mode="offline")


def test_all_labels_processed(inspection):
    assert {r.filename for r in inspection.results} == set(ANSWER["labels"])


@pytest.mark.parametrize("filename", sorted(ANSWER["labels"]))
def test_label_issues_match_answer_key(inspection, filename):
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
