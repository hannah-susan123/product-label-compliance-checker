"""Attach suggestions; for missing Arabic, add an AI draft translation flagged for human review."""
from .extractor import Extractor
from .schemas import ProductResult

DRAFT_TAG = "DRAFT - needs human review"


def add_recommendations(result: ProductResult, extractor: Extractor) -> None:
    for issue in result.issues:
        if issue.rule_id != "arabic_language":
            continue
        english = result.label.key_text_english or result.label.product_name
        if not english:
            continue
        try:
            arabic = extractor.translate_to_arabic(english)
            issue.draft_translation = f"[{DRAFT_TAG}]\n{arabic}"
        except Exception as e:  # translation is a nice-to-have; never block the inspection
            issue.draft_translation = f"[Translation unavailable: {e}]"
