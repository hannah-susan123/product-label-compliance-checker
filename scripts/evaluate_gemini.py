"""Run Gemini (online) on the sample data and score field-level accuracy against the generator's ground truth.

Usage:  python scripts/evaluate_gemini.py      (needs GEMINI_API_KEY in .env)
Writes sample_data/gemini_evaluation.json and replaces cache/gemini_cache.json with real Gemini responses.
"""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from labelcheck import ROOT  # noqa: E402
from labelcheck.extractor import CACHE_PATH  # noqa: E402
from labelcheck.generate_samples import PRODUCTS, label_data, make_invoice  # noqa: E402
from labelcheck.pipeline import run_inspection  # noqa: E402

LABEL_FIELDS = ["sku", "product_name", "category", "net_quantity", "manufacturer_name", "manufacturer_address",
                "country_of_origin", "production_date", "expiry_date", "batch_number", "ingredients", "warnings", "languages"]


def norm(v):
    """Lower-case and drop punctuation so 'Cyprus.' == 'cyprus'; lists compared as sorted sets."""
    if v is None:
        return None
    if isinstance(v, list):
        return sorted({x.lower() for x in v})
    s = re.sub(r"[^\w%]+", " ", str(v).lower()).strip()
    return s or None


def main():
    CACHE_PATH.unlink(missing_ok=True)  # start fresh: everything cached below is real Gemini output
    labels = sorted((ROOT / "sample_data" / "labels").glob("*.png"))
    ins = run_inspection(labels, ROOT / "sample_data" / "invoice.pdf", mode="online", out_dir=ROOT / "output")
    answer = json.loads((ROOT / "sample_data" / "answer_key.json").read_text(encoding="utf-8"))
    truth = {p["sku"]: label_data(p) for p in PRODUCTS}

    report, correct, total = {"labels": {}}, 0, 0
    for r in ins.results:
        exp_sku = answer["labels"][r.filename]["sku"]
        t, got = truth[exp_sku], r.label.model_dump()
        wrong = {f: {"expected": t[f], "gemini": got[f]} for f in LABEL_FIELDS if norm(t[f]) != norm(got[f])}
        correct += len(LABEL_FIELDS) - len(wrong)
        total += len(LABEL_FIELDS)
        exp_issues = answer["labels"][r.filename]["expected_issues"]
        got_issues = sorted(i.rule_id for i in r.issues)
        report["labels"][r.filename] = {
            "fields_correct": len(LABEL_FIELDS) - len(wrong), "fields_total": len(LABEL_FIELDS), "wrong_fields": wrong,
            "expected_issues": exp_issues, "found_issues": got_issues,
            "missed": sorted(set(exp_issues) - set(got_issues)), "false_alarms": sorted(set(got_issues) - set(exp_issues)),
            "draft_translations": [i.draft_translation for i in r.issues if i.draft_translation],
        }

    tmp_pdf = ROOT / "output" / "_tmp_invoice.pdf"
    inv_truth = make_invoice(tmp_pdf)
    tmp_pdf.unlink()
    inv_got = ins.invoice.model_dump()
    inv_wrong, inv_total = {}, 0
    for f in ["invoice_number", "supplier", "date", "currency"]:
        inv_total += 1
        if norm(inv_truth[f]) != norm(inv_got[f]):
            inv_wrong[f] = {"expected": inv_truth[f], "gemini": inv_got[f]}
    got_lines = {(l["sku"] or "").upper(): l for l in inv_got["line_items"]}
    for tl in inv_truth["line_items"]:
        gl = got_lines.get(tl["sku"], {})
        for f in ["sku", "description", "net_quantity", "quantity", "unit_price", "line_total"]:
            inv_total += 1
            if f in ("quantity", "unit_price", "line_total"):
                ok = gl.get(f) is not None and abs(float(gl[f]) - float(tl[f])) < 0.005
            else:
                ok = norm(gl.get(f)) == norm(tl[f])
            if not ok:
                inv_wrong[f"{tl['sku']}.{f}"] = {"expected": tl[f], "gemini": gl.get(f)}
    inv_found = {}
    for fd in ins.invoice_findings:
        inv_found.setdefault(fd.kind, []).append(fd.sku)

    inv_ok = inv_total - len(inv_wrong)
    report["summary"] = {
        "model": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        "label_field_accuracy": f"{correct}/{total} = {100 * correct / total:.1f}%",
        "invoice_field_accuracy": f"{inv_ok}/{inv_total} = {100 * inv_ok / inv_total:.1f}%",
        "missed_planted_problems": sum(len(v["missed"]) for v in report["labels"].values()),
        "false_alarms": sum(len(v["false_alarms"]) for v in report["labels"].values()),
        "invoice_findings_expected": answer["invoice"], "invoice_findings_found": inv_found,
    }
    report["invoice_wrong_fields"] = inv_wrong
    out = ROOT / "sample_data" / "gemini_evaluation.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
