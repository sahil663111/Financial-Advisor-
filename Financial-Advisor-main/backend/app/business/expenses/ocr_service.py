"""Business OCR receipt extraction enhanced with merchant entity normalization and duplicate scanning."""
from typing import Any, Optional

from app.business.ocr.provider import GeminiOCRProvider, MockOCRProvider, OCRProvider
from app.config import settings
from app.ml.duplicate_detector import detect_duplicate_records, normalize_merchant


def get_ocr_provider() -> OCRProvider:
    if settings.gemini_api_keys_list or settings.LLM_API_KEY:
        return GeminiOCRProvider()
    return MockOCRProvider()


async def process_receipt_image(
    image_bytes: bytes,
    mime_type: str,
    *,
    org_id: Optional[str] = None,
    db: Any = None,
) -> dict:
    """
    Extract structured receipt fields, canonicalize noisy merchant names, and
    optionally check existing organization expenses for near-duplicate bills.
    """
    provider = get_ocr_provider()
    result = await provider.extract_receipt_data(image_bytes, mime_type)

    raw_vendor = str(result.get("vendor") or result.get("merchant") or result.get("description") or "")
    result["normalized_merchant"] = normalize_merchant(raw_vendor)

    if org_id and db is not None and float(result.get("total_amount") or result.get("amount") or 0.0) > 0:
        existing = [
            doc async for doc in db.biz_expenses.find(
                {"org_id": org_id, "status": {"$ne": "REJECTED"}}
            ).sort("date", -1).limit(120)
        ]
        probe = {
            "_id": "candidate_receipt",
            "amount": float(result.get("total_amount") or result.get("amount") or 0.0),
            "vendor_name": result["normalized_merchant"],
            "description": raw_vendor or result["normalized_merchant"],
            "date": result.get("date"),
        }
        scan = detect_duplicate_records([probe, *existing])
        cand_dups = [
            p for p in scan["duplicate_pairs"]
            if p["record_a_id"] == "candidate_receipt" or p["record_b_id"] == "candidate_receipt"
        ]
        result["duplicate_warning"] = cand_dups[0] if cand_dups else None
    else:
        result["duplicate_warning"] = None

    return result
