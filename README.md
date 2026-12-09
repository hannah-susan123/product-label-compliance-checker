# Product Label Compliance Checker

A portfolio demo of an inspection workflow: upload product label images and a supplier invoice, have an AI read
them, check every label against a labelling checklist, cross-check the invoice, and produce a standardised
inspection report package (Excel and Word files in a zip).

> **Important:** `checklist.yaml` is a **simplified demo checklist** loosely inspired by UAE-style labelling
> requirements. It is **not an official standard** (not a UAE.S / GSO / ESMA document) and must not be used for
> real compliance decisions. All products, brands, companies and addresses in `sample_data/` are fictional.

## What it does

| Step | How |
|---|---|
| 1. Extract | Gemini (vision) reads each label into a Pydantic schema (`LabelData`): name, net quantity, manufacturer, origin, dates, batch, ingredients, warnings, **languages present**. It also reads the invoice PDF into `InvoiceData` (number, supplier, date, line items, quantities, prices). |
| 2. Verify | A plain-Python rule engine (`labelcheck/rules.py`, no AI) applies `checklist.yaml` per product category and cross-checks the invoice: invoice items with no label, labels not on the invoice, and net-quantity mismatches. |
| 3. Recommend | Every failed rule comes with a concrete suggestion. If Arabic is missing, Gemini drafts an Arabic translation of the key text, marked **"DRAFT - needs human review"**. |
| 4. Report | An Excel summary (one row per product, colour-coded PASS / REVIEW / FAIL), a Word inspection report (cover page, summary, per-product findings, invoice check), and a JSON data file, all zipped into `output/inspection_package_YYYYMMDD.zip`. |

Status meanings: **FAIL** = at least one checklist item is missing; **REVIEW** = the label is complete but there is an invoice discrepancy; **PASS** = no findings.

## Project layout

```
app.py                     Streamlit demo
checklist.yaml             Simplified demo checklist (rules, categories, suggestions)
labelcheck/
  schemas.py               Pydantic models
  extractor.py             Gemini calls + offline cache
  rules.py                 Rule engine + invoice cross-check
  recommendations.py       Suggestions + draft Arabic translation
  reports.py               Excel / Word / zip
  pipeline.py              Runs the whole flow (also usable from the command line)
  generate_samples.py      Makes the fictional labels, invoice and answer key
scripts/evaluate_gemini.py Runs Gemini online and scores it against the ground truth
sample_data/               10 label PNGs, invoice.pdf, answer_key.json
cache/gemini_cache.json    Cached extraction results for offline demo mode
tests/                     pytest suite
screenshots/               Put demo screenshots here
```

## How to run (Windows)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

python -m pytest -q          # run the tests (offline, no API key needed)
streamlit run app.py         # open the demo app in your browser
```

In the app, keep **"Use built-in sample data"** ticked and mode **offline**, then click **Run inspection**.

Command-line run: `python -m labelcheck.pipeline offline`

Re-measure Gemini accuracy: `python scripts/evaluate_gemini.py` (needs a key; replaces the cache).

### Using the real Gemini API

1. Copy `.env.example` to `.env` and paste your key (`GEMINI_API_KEY=...`). `.env` is git-ignored.
2. Pick mode **online** (always call Gemini) or **auto** (use the cache when available) in the app, or run
   `python -m labelcheck.pipeline online`.
3. Real responses are written to `cache/gemini_cache.json`, so later runs work offline.

To regenerate the sample data: `python -m labelcheck.generate_samples`.

## Sample data and answer key

10 fictional labels (4 food, 3 cosmetics, 3 electronics); 3 are fully compliant and 7 contain planted problems:
missing expiry date, missing Arabic (x2), missing batch number, missing warnings, missing country of origin,
missing manufacturer address. The invoice lists all 10 products plus **COS-004 Mint Lip Balm**, which has no label,
and states **250 g** for Golden Chamomile Tea, whose label says **200 g**. `sample_data/answer_key.json` records the
expected findings, and the tests check that the tool finds every one of them and nothing else.

## Offline demo mode

`cache/gemini_cache.json` holds **real Gemini responses** (model `gemini-3.5-flash-lite`, recorded December 2026)
for the 10 sample labels, the invoice and the two Arabic draft translations. The cache is keyed by a SHA-256 hash of
each file, so the offline demo and tests replay genuine AI output with no internet and no key. If you regenerate the
sample images, the hashes change and you need to run online once again.

## Real Gemini accuracy (sample data)

Measured with `python scripts/evaluate_gemini.py`, which runs Gemini online, compares every extracted field with the
generator's ground truth (case and punctuation ignored), and saves the details to `sample_data/gemini_evaluation.json`.

| Measure | Result |
|---|---|
| Label fields read correctly (13 fields x 10 labels) | **126 / 130 = 96.9%** |
| Invoice fields read correctly (header + 11 line items) | **69 / 70 = 98.6%** |
| Planted label problems caught | **8 of 9** (1 missed) |
| False alarms | **0** |
| Invoice findings (missing label COS-004, quantity mismatch FOOD-004) | **both caught** |

**What Gemini got wrong:**

1. **Missed problem (serious): ELEC-001 USB Desk Fan.** The label has no country-of-origin line, but Gemini returned
   `country_of_origin = "Malaysia"`, apparently inferred from the manufacturer address ("Penang, Malaysia"). The rule
   engine therefore passed it. The prompt already says "never guess", so this is a real hallucination, and it
   shows why AI output needs a human check. This case is kept as a known failure (`xfail`) in the tests.
2. **Minor, 3 labels (ELEC-001/002/003):** Gemini included the printed "Warning:" prefix in the warnings text. The
   content is right; the strict scoring counts it as different. Ignoring this, label accuracy would be 129/130.
3. **Minor, invoice:** the supplier was read as "Meridian Trading FZE", dropping the "(fictional)" suffix.

The Arabic drafts Gemini wrote for FOOD-003 and ELEC-003 are in the cache and appear in the reports, marked
"DRAFT - needs human review". They have not been checked by an Arabic speaker. These are results from one run on
10 clean synthetic labels. They are not a general accuracy figure.

## Limitations

- The checklist is simplified and only checks whether each item is present; it does not check format, font size,
  placement, allergen rules, nutrition tables, Halal, ECAS/EQM marks or any category-specific technical regulation.
- Accuracy depends on Gemini; it may misread text or report an item as present when it is not (this happened once on the sample data, see above). A human must confirm
  every finding, and the Arabic translation is a draft only.
- Invoice-to-label matching relies on the SKU printed on the label.
- Labels are clean synthetic images; real photos (glare, curved packs, multiple panels per product) are harder.

## Next steps

- Ask Gemini to return the exact text it saw (evidence) for each field and reject values not found verbatim; this would have caught the inferred country of origin.
- Group several images (front/back panels) into one product.
- Check field formats (date validity, expiry after production, metric units).
- Show a confidence score per field and highlight its position on the image.
- Make checklists versioned per market (UAE, KSA, EU) and per product category.
- Measure real accuracy on a labelled set of photos; add CI with GitHub Actions.

## Screenshots

Save screenshots of the app and the reports in `screenshots/` (e.g. `app_results.png`, `excel_summary.png`, `word_report.png`).
