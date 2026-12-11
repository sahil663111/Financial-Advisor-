"""
Duplicate Invoice/Expense Detector & Merchant Entity Resolution.

Combines deterministic Indian merchant normalization with character n-gram TF-IDF
cosine similarity, amount proximity, and date-window matching to flag duplicate
receipts, double-billed vendor invoices, or split-approval attempts.
"""
from datetime import datetime
import math
import re
from typing import Any, Iterable, Optional

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


_MERCHANT_CANONICAL: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bswiggy\b|\binstamart\b", re.I), "Swiggy"),
    (re.compile(r"\bzomato\b|\bblinkit\b", re.I), "Zomato"),
    (re.compile(r"\bamazon\b|\bamzn\b", re.I), "Amazon"),
    (re.compile(r"\bflipkart\b", re.I), "Flipkart"),
    (re.compile(r"\buber\b", re.I), "Uber"),
    (re.compile(r"\bola\s*cabs?\b|\bolacabs\b|\bola\b", re.I), "Ola"),
    (re.compile(r"\bairtel\b", re.I), "Airtel"),
    (re.compile(r"\bjio\b|\breliance\s*jio\b", re.I), "Jio"),
    (re.compile(r"\bnetflix\b", re.I), "Netflix"),
    (re.compile(r"\bspotify\b", re.I), "Spotify"),
    (re.compile(r"\baws\b|\bamazon\s*web\s*services\b", re.I), "AWS"),
    (re.compile(r"\bgoogle\s*(?:cloud|workspace|ads)\b", re.I), "Google"),
    (re.compile(r"\bmicrosoft\b|\bazure\b", re.I), "Microsoft"),
    (re.compile(r"\brazorpay\b", re.I), "Razorpay"),
    (re.compile(r"\bzerodha\b", re.I), "Zerodha"),
]


def normalize_merchant(raw_text: str) -> str:
    """Resolve noisy payment-gateway/UPI strings to canonical merchant names."""
    text = re.sub(r"[*#@_/\-]+", " ", (raw_text or "").strip())
    text = re.sub(r"\b\d{4,}\b", " ", text)
    for pat, canonical in _MERCHANT_CANONICAL:
        if pat.search(text):
            return canonical
    tokens = [t for t in re.sub(r"[^a-zA-Z0-9\s]", " ", text).split() if len(t) > 1]
    return " ".join(tokens[:3]).title() if tokens else "General"


def _parse_dt(val: Any) -> Optional[datetime]:
    if isinstance(val, datetime):
        return val.replace(tzinfo=None)
    if isinstance(val, str):
        try:
            return datetime.fromisoformat(val.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            return None
    return None


def detect_duplicate_records(
    records: Iterable[dict[str, Any]],
    *,
    amount_key: str = "amount",
    text_keys: tuple[str, ...] = ("vendor_name", "merchant", "description", "customer_name", "invoice_number"),
    date_key: str = "date",
    max_days_gap: int = 7,
    min_score: float = 0.72,
) -> dict[str, Any]:
    """Scan expenses or invoices for near-duplicate postings or split-bill anomalies."""
    items = []
    for doc in records:
        amt = float(doc.get(amount_key) or 0.0)
        if amt <= 0:
            continue
        raw_text = " ".join(str(doc.get(k) or "") for k in text_keys).strip()
        dt = _parse_dt(doc.get(date_key) or doc.get("issue_date") or doc.get("created_at"))
        items.append({
            "id": str(doc.get("_id") or doc.get("id") or ""),
            "amount": amt,
            "raw_text": raw_text,
            "merchant": normalize_merchant(raw_text),
            "date": dt,
        })

    if len(items) < 2:
        return {
            "model_version": "tfidf-dedup-v1",
            "records_scanned": len(items),
            "duplicate_pairs": [],
            "duplicate_count": 0,
        }

    texts = [it["raw_text"] or it["merchant"] for it in items]
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1)
    tfidf = vec.fit_transform(texts)
    sim_mat = cosine_similarity(tfidf)

    pairs: list[dict[str, Any]] = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            max_amt = max(a["amount"], b["amount"], 1.0)
            amt_rel_diff = abs(a["amount"] - b["amount"]) / max_amt
            if amt_rel_diff > 0.03:
                continue

            days_diff = abs((a["date"] - b["date"]).days) if (a["date"] and b["date"]) else 0
            if days_diff > max_days_gap:
                continue

            text_sim = float(sim_mat[i, j])
            same_merchant = 1.0 if (a["merchant"] == b["merchant"] and a["merchant"] != "General") else 0.0
            amt_score = math.exp(-amt_rel_diff * 25.0)
            date_score = math.exp(-days_diff / max(float(max_days_gap), 1.0))

            dup_score = round(0.45 * amt_score + 0.30 * max(text_sim, same_merchant) + 0.25 * date_score, 3)
            if dup_score >= min_score:
                pairs.append({
                    "record_a_id": a["id"],
                    "record_b_id": b["id"],
                    "normalized_merchant": a["merchant"],
                    "amount_a": round(a["amount"], 2),
                    "amount_b": round(b["amount"], 2),
                    "days_apart": days_diff,
                    "text_similarity": round(text_sim, 3),
                    "duplicate_risk_score": dup_score,
                    "reason": f"Near-identical {a['merchant']} amount (₹{a['amount']:,.0f} vs ₹{b['amount']:,.0f}) within {days_diff}d.",
                })

    pairs.sort(key=lambda p: p["duplicate_risk_score"], reverse=True)
    return {
        "model_version": "tfidf-dedup-v1",
        "records_scanned": len(items),
        "duplicate_pairs": pairs[:25],
        "duplicate_count": len(pairs),
    }
