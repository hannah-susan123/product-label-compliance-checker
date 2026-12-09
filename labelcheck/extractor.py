"""Gemini vision extraction with an on-disk cache so the demo works offline."""
import hashlib
import json
import os
from pathlib import Path

from dotenv import load_dotenv

from . import ROOT
from .schemas import InvoiceData, LabelData

CACHE_PATH = ROOT / "cache" / "gemini_cache.json"

LABEL_PROMPT = (
    "You are a product label inspector. Read this product label image and extract the fields. "
    "Copy text exactly as printed. If a field is not printed on the label, return null - never guess. "
    "category must be one of food, cosmetics, electronics. "
    "languages: list ISO 639-1 codes of every language visibly present (e.g. 'en', 'ar'). "
    "key_text_english: the product name, net quantity and any warnings in English, one per line."
)
INVOICE_PROMPT = (
    "Extract the supplier invoice: invoice number, supplier name, date, currency and every line item "
    "(sku/product code, description, net quantity per unit such as '200 g', quantity ordered, unit price, line total). "
    "Return null for anything not present."
)
TRANSLATE_PROMPT = (
    "Translate this product label text into Modern Standard Arabic for a UAE consumer label. "
    "Return only the Arabic text, keeping one line per input line.\n\n"
)


def file_key(kind: str, data: bytes) -> str:
    return f"{kind}:{hashlib.sha256(data).hexdigest()}"


class OfflineCacheMiss(RuntimeError):
    pass


class Extractor:
    """mode: 'offline' = cache only; 'online' = always call Gemini; 'auto' = cache first, then Gemini."""

    def __init__(self, mode: str = "auto", cache_path: Path = CACHE_PATH):
        load_dotenv(ROOT / ".env")
        self.mode = mode
        self.cache_path = Path(cache_path)
        self.cache = json.loads(self.cache_path.read_text(encoding="utf-8")) if self.cache_path.exists() else {}
        self._client = None

    # ---- cache helpers -------------------------------------------------
    def _save(self):
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(self.cache, indent=2, ensure_ascii=False), encoding="utf-8")

    def _cached_or_call(self, key: str, call):
        if self.mode != "online" and key in self.cache:
            return self.cache[key]
        if self.mode == "offline":
            raise OfflineCacheMiss(f"No cached result for {key}. Switch to online mode and set GEMINI_API_KEY.")
        result = call()
        self.cache[key] = result
        self._save()
        return result

    # ---- Gemini --------------------------------------------------------
    @property
    def client(self):
        if self._client is None:
            from google import genai
            key = os.getenv("GEMINI_API_KEY")
            if not key:
                raise RuntimeError("GEMINI_API_KEY not set. Put it in a .env file or use offline mode.")
            self._client = genai.Client(api_key=key)
        return self._client

    @property
    def model(self) -> str:
        return os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

    def _gemini_json(self, data: bytes, mime: str, prompt: str, schema) -> dict:
        from google.genai import types
        resp = self.client.models.generate_content(
            model=self.model,
            contents=[types.Part.from_bytes(data=data, mime_type=mime), prompt],
            config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=schema, temperature=0),
        )
        return schema.model_validate_json(resp.text).model_dump()

    # ---- public API ----------------------------------------------------
    def extract_label(self, path: Path) -> LabelData:
        data = Path(path).read_bytes()
        mime = "image/png" if str(path).lower().endswith(".png") else "image/jpeg"
        raw = self._cached_or_call(file_key("label", data), lambda: self._gemini_json(data, mime, LABEL_PROMPT, LabelData))
        return LabelData.model_validate(raw)

    def extract_invoice(self, path: Path) -> InvoiceData:
        data = Path(path).read_bytes()
        raw = self._cached_or_call(file_key("invoice", data),
                                   lambda: self._gemini_json(data, "application/pdf", INVOICE_PROMPT, InvoiceData))
        return InvoiceData.model_validate(raw)

    def translate_to_arabic(self, english: str) -> str:
        def call():
            resp = self.client.models.generate_content(model=self.model, contents=TRANSLATE_PROMPT + english)
            return resp.text.strip()
        return self._cached_or_call(file_key("translate", english.encode("utf-8")), call)
