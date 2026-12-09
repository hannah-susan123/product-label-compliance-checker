"""Generate fictional label images, a supplier invoice PDF, an answer key and the offline cache.

All brands, companies and addresses are invented. Run:  python -m labelcheck.generate_samples
"""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import ROOT
from .extractor import CACHE_PATH, file_key

SAMPLE_DIR = ROOT / "sample_data"
LABEL_DIR = SAMPLE_DIR / "labels"

MFR = {"food": ("Sunvale Foods LLC", "12 Orchard Road, Larnaca, Cyprus"),
       "cosmetics": ("Petalcraft Cosmetics Ltd", "88 Meadow Lane, Porto, Portugal"),
       "electronics": ("Voltaro Devices Co.", "5 Harbour Street, Penang, Malaysia")}

# Each product: full label data + which fields are deliberately removed ("planted problems").
PRODUCTS = [
    dict(sku="FOOD-001", product_name="Sunvale Date & Almond Bars", category="food", net_quantity="200 g",
         country_of_origin="Cyprus", production_date="01/09/2026", expiry_date="01/09/2027", batch_number="L2609A",
         ingredients="Dates (60%), almonds (25%), oats, honey", warnings=None, ar="ألواح التمر واللوز - 200 غ",
         remove=[], price=4.50, qty=120),
    dict(sku="FOOD-002", product_name="Oasis Wildflower Honey", category="food", net_quantity="500 g",
         country_of_origin="Cyprus", production_date="15/08/2026", expiry_date="15/08/2028", batch_number="HN0815",
         ingredients="100% wildflower honey", warnings="Not suitable for infants under 12 months",
         ar="عسل الزهور البرية - 500 غ", remove=["expiry_date"], price=9.80, qty=60),
    dict(sku="FOOD-003", product_name="Crispy Lentil Chips Sea Salt", category="food", net_quantity="150 g",
         country_of_origin="Cyprus", production_date="20/10/2026", expiry_date="20/04/2027", batch_number="LC2010",
         ingredients="Lentil flour (70%), sunflower oil, sea salt", warnings=None, ar=None,
         remove=["arabic_language"], price=2.75, qty=200),
    dict(sku="FOOD-004", product_name="Golden Chamomile Tea", category="food", net_quantity="200 g",
         country_of_origin="Cyprus", production_date="05/07/2026", expiry_date="05/07/2028", batch_number="GT0705",
         ingredients="Chamomile flowers (100%)", warnings=None, ar="شاي البابونج الذهبي - 200 غ",
         remove=[], price=6.20, qty=80, invoice_net="250 g"),  # planted invoice quantity mismatch
    dict(sku="COS-001", product_name="Aloe Soft Hand Cream", category="cosmetics", net_quantity="75 ml",
         country_of_origin="Portugal", production_date="10/06/2026", expiry_date="10/06/2028", batch_number="AH0610",
         ingredients="Aqua, aloe barbadensis leaf juice, glycerin, cetearyl alcohol",
         warnings="For external use only. Avoid contact with eyes.", ar="كريم اليدين بالصبار - 75 مل",
         remove=["batch_number"], price=5.40, qty=150),
    dict(sku="COS-002", product_name="Citrus Burst Shampoo", category="cosmetics", net_quantity="250 ml",
         country_of_origin="Portugal", production_date="02/05/2026", expiry_date="02/05/2029", batch_number="CS0205",
         ingredients="Aqua, sodium laureth sulfate, citrus peel extract, parfum",
         warnings="Avoid contact with eyes. If contact occurs, rinse well with water.", ar="شامبو الحمضيات - 250 مل",
         remove=["warnings"], price=7.10, qty=90),
    dict(sku="COS-003", product_name="Rose Petal Face Mist", category="cosmetics", net_quantity="100 ml",
         country_of_origin="Portugal", production_date="18/09/2026", expiry_date="18/09/2028", batch_number="RM1809",
         ingredients="Rosa damascena flower water, glycerin", warnings="For external use only. Do not spray near eyes.",
         ar="رذاذ الوجه بماء الورد - 100 مل", remove=[], price=8.90, qty=70),
    dict(sku="ELEC-001", product_name="BreezeMate USB Desk Fan", category="electronics", net_quantity="1 unit",
         country_of_origin="Malaysia", production_date="03/2026", expiry_date=None, batch_number="BF2603",
         ingredients=None, warnings="Keep away from water. Do not insert fingers into the blades.",
         ar="مروحة مكتب USB - وحدة واحدة", remove=["country_of_origin"], price=11.00, qty=40),
    dict(sku="ELEC-002", product_name="PocketCharge 10000 mAh Power Bank", category="electronics", net_quantity="1 unit",
         country_of_origin="Malaysia", production_date="07/2026", expiry_date=None, batch_number="PB2607",
         ingredients=None, warnings="Do not expose to heat above 45 C. Do not puncture or disassemble.",
         ar="شاحن متنقل 10000 مللي أمبير - وحدة واحدة", remove=[], price=18.50, qty=50),
    dict(sku="ELEC-003", product_name="GlowNest LED Night Light", category="electronics", net_quantity="1 unit",
         country_of_origin="Malaysia", production_date="08/2026", expiry_date=None, batch_number="GN2608",
         ingredients=None, warnings="Indoor use only. Not a toy - keep away from children.", ar=None,
         remove=["arabic_language", "manufacturer_address"], price=6.75, qty=100),
]
GHOST_ITEM = dict(sku="COS-004", description="Mint Lip Balm", net="4.5 g", qty=200, price=1.90)  # no label

# Hand-written Arabic drafts used as the offline "AI translation" for the two labels without Arabic.
OFFLINE_TRANSLATIONS = {
    "FOOD-003": "رقائق العدس المقرمشة بملح البحر\nالوزن الصافي: 150 غ",
    "ELEC-003": "ضوء ليلي LED من GlowNest\nالكمية: وحدة واحدة\nللاستخدام الداخلي فقط. ليس لعبة - يحفظ بعيداً عن متناول الأطفال.",
}
COLORS = {"food": "#F3E9D2", "cosmetics": "#F6E1EA", "electronics": "#DDE8F3"}


def font(size, bold=False):
    names = (["arialbd.ttf", "tahomabd.ttf"] if bold else []) + ["arial.ttf", "tahoma.ttf", "DejaVuSans.ttf"]
    for n in names:
        for base in ("", "C:/Windows/Fonts/"):
            try:
                return ImageFont.truetype(base + n, size)
            except OSError:
                pass
    return ImageFont.load_default()


def label_data(p) -> dict:
    """Ground-truth extraction result (what a perfect AI read should return)."""
    mfr_name, mfr_addr = MFR[p["category"]]
    d = dict(sku=p["sku"], product_name=p["product_name"], category=p["category"], net_quantity=p["net_quantity"],
             manufacturer_name=mfr_name, manufacturer_address=mfr_addr, country_of_origin=p["country_of_origin"],
             production_date=p["production_date"], expiry_date=p["expiry_date"], batch_number=p["batch_number"],
             ingredients=p["ingredients"], warnings=p["warnings"], languages=["en", "ar"])
    for f in p["remove"]:
        if f == "arabic_language":
            d["languages"] = ["en"]
        else:
            d[f] = None
    lines = [d["product_name"], f"Net quantity: {d['net_quantity']}"] + ([d["warnings"]] if d["warnings"] else [])
    d["key_text_english"] = "\n".join(lines)
    return d


def draw_label(d: dict, p: dict, path: Path):
    W, H = 900, 640
    img = Image.new("RGB", (W, H), COLORS[d["category"]])
    g = ImageDraw.Draw(img)
    g.rectangle([10, 10, W - 10, H - 10], outline="#333333", width=4)
    g.text((40, 30), d["product_name"], font=font(38, True), fill="#111111")
    g.text((40, 85), f"SKU: {d['sku']}", font=font(20), fill="#444444")
    g.text((W - 240, 85), d["net_quantity"], font=font(34, True), fill="#111111")
    rows = [("Ingredients" if d["category"] == "food" else "Composition", d["ingredients"]),
            ("Warning", d["warnings"]),
            ("Manufactured by", d["manufacturer_name"] and f"{d['manufacturer_name']}" + (f", {d['manufacturer_address']}" if d["manufacturer_address"] else "")),
            ("Country of origin", d["country_of_origin"]),
            ("Production date", d["production_date"]),
            ("Expiry date" if d["category"] == "food" else "Best before", d["expiry_date"]),
            ("Batch / Lot", d["batch_number"])]
    y = 150
    for k, v in rows:
        if not v:
            continue
        g.text((40, y), f"{k}: {v}", font=font(21), fill="#222222")
        y += 42
    if "ar" in d["languages"] and p["ar"]:
        # Pillow without libraqm does not shape Arabic; text is still legible enough for a demo.
        g.text((40, H - 90), p["ar"], font=font(28), fill="#111111")
    img.save(path, optimize=False)


def make_invoice(path: Path) -> dict:
    lines = []
    for p in PRODUCTS:
        net = p.get("invoice_net", p["net_quantity"])
        lines.append(dict(sku=p["sku"], description=p["product_name"], net_quantity=net, quantity=p["qty"],
                          unit_price=p["price"], line_total=round(p["qty"] * p["price"], 2)))
    gi = GHOST_ITEM
    lines.append(dict(sku=gi["sku"], description=gi["description"], net_quantity=gi["net"], quantity=gi["qty"],
                      unit_price=gi["price"], line_total=round(gi["qty"] * gi["price"], 2)))
    inv = dict(invoice_number="INV-2026-0417", supplier="Meridian Trading FZE (fictional)", date="02/12/2026",
               currency="USD", line_items=lines)

    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(path), pagesize=A4, title="Supplier Invoice", invariant=1)
    rows = [["SKU", "Description", "Net qty", "Qty", "Unit price", "Total"]] + [
        [l["sku"], l["description"], l["net_quantity"], l["quantity"], f"{l['unit_price']:.2f}", f"{l['line_total']:.2f}"]
        for l in lines]
    total = sum(l["line_total"] for l in lines)
    rows.append(["", "", "", "", "TOTAL USD", f"{total:.2f}"])
    t = Table(rows, colWidths=[60, 190, 55, 40, 65, 65])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E78")),
                           ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("GRID", (0, 0), (-1, -2), 0.5, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8.5)]))
    doc.build([Paragraph("<b>COMMERCIAL INVOICE</b>", styles["Title"]),
               Paragraph(f"Supplier: {inv['supplier']}<br/>Unit 4, Free Zone Business Park, Example City", styles["Normal"]),
               Paragraph(f"Invoice No: {inv['invoice_number']} &nbsp;&nbsp; Date: {inv['date']} &nbsp;&nbsp; Currency: USD", styles["Normal"]),
               Paragraph("Bill to: Demo Importer LLC (fictional)", styles["Normal"]), Spacer(1, 14), t])
    return inv


def main():
    LABEL_DIR.mkdir(parents=True, exist_ok=True)
    cache, answer = {}, {"labels": {}, "invoice": {}}
    for i, p in enumerate(PRODUCTS, 1):
        d = label_data(p)
        path = LABEL_DIR / f"{i:02d}_{p['sku']}.png"
        draw_label(d, p, path)
        cache[file_key("label", path.read_bytes())] = d
        answer["labels"][path.name] = {"sku": p["sku"], "expected_issues": sorted(p["remove"])}
        if p["sku"] in OFFLINE_TRANSLATIONS:
            cache[file_key("translate", d["key_text_english"].encode("utf-8"))] = OFFLINE_TRANSLATIONS[p["sku"]]
    inv_path = SAMPLE_DIR / "invoice.pdf"
    inv = make_invoice(inv_path)
    cache[file_key("invoice", inv_path.read_bytes())] = inv
    answer["invoice"] = {"missing_label": [GHOST_ITEM["sku"]], "quantity_mismatch": ["FOOD-004"], "label_not_on_invoice": []}
    (SAMPLE_DIR / "answer_key.json").write_text(json.dumps(answer, indent=2), encoding="utf-8")

    # Merge so real Gemini responses already cached (from online runs) are kept.
    existing = json.loads(CACHE_PATH.read_text(encoding="utf-8")) if CACHE_PATH.exists() else {}
    existing.update(cache)
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(PRODUCTS)} labels, invoice.pdf, answer_key.json and {CACHE_PATH.name}")


if __name__ == "__main__":
    main()
