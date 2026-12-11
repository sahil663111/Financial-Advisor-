"""
Hybrid Financial NLP Engine powered by spaCy + scikit-learn TF-IDF.

Parses natural language Indian financial commands such as:
  - "Spent 450 rs on Swiggy dinner via UPI yesterday"
  - "Received 1.2L salary from TechCorp"
  - "Paid 2499 for Airtel WiFi bill on card"
  - "Invested 15k in Nifty 50 SIP"
into structured entities, intent, category confidence distribution, and spans.
"""
from datetime import datetime, timedelta
import re
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.ml.expense_classifier.classifier import ExpenseClassifier, RULES

_BASE_CLASSIFIER = ExpenseClassifier()

try:
    import spacy
    _NLP = spacy.blank("en")
except Exception:
    class _FallbackToken:
        def __init__(self, text: str):
            self.text = text
            self.is_space = text.isspace()
            self.like_num = bool(re.fullmatch(r"[\d,]+(?:\.\d+)?", text))
            self.is_punct = bool(re.fullmatch(r"[^\w\s]+", text))

    def _NLP(text: str):
        return [_FallbackToken(tok) for tok in re.findall(r"\w+|[^\w\s]", text)]

# Rich Indian financial training snippets per category for TF-IDF similarity
_CATEGORY_CORPUS: dict[str, str] = {
    "FOOD": "swiggy zomato dinner lunch breakfast coffee chai biryani pizza burger restaurant cafe grocery bigbasket blinkit zepto instamart vegetables milk snacks",
    "TRAVEL": "uber ola rapido cab auto metro train irctc flight indigo air india petrol diesel cng fuel toll parking fastag trip travel",
    "SHOPPING": "amazon flipkart myntra meesho ajio nykaa clothes shoes watch electronics mobile laptop gadget purchase croma order",
    "BILLS": "electricity water gas broadband wifi internet airtel jio vi recharge mobile bill dth utility maintenance society insurance premium",
    "RENT": "house rent flat rent pg hostel accommodation lease landlord deposit",
    "EMI": "emi loan payment home loan car loan personal loan credit card bill mortgage",
    "MEDICAL": "hospital clinic doctor pharmacy medicine apollo fortis 1mg netmeds pharmeasy lab test diagnostic dental health",
    "EDUCATION": "course udemy coursera tuition coaching school college books stationery exam certification",
    "ENTERTAINMENT": "movie pvr inox netflix hotstar prime spotify gym cultfit concert gaming party club",
    "INVESTMENT": "zerodha groww upstox mutual fund sip nifty etf stocks shares equity bond fd fixed deposit sgb gold nps ppf",
    "OTHER": "misc transfer gift donation cash withdrawal fee charges",
}

_CATEGORIES = list(_CATEGORY_CORPUS.keys())
_VECTORIZER = TfidfVectorizer(ngram_range=(1, 2), lowercase=True)
_CORPUS_MATRIX = _VECTORIZER.fit_transform([_CATEGORY_CORPUS[c] for c in _CATEGORIES])

_PAYMENT_PATTERNS = [
    (re.compile(r"\b(upi|gpay|google pay|phonepe|paytm|bhim|cred upi)\b", re.I), "UPI"),
    (re.compile(r"\b(credit card|debit card|card|visa|mastercard|rupay|amex)\b", re.I), "CARD"),
    (re.compile(r"\b(netbanking|net banking|neft|imps|rtgs|bank transfer)\b", re.I), "NETBANKING"),
    (re.compile(r"\b(cash|atm)\b", re.I), "CASH"),
]

_INCOME_TRIGGERS = re.compile(
    r"\b(received|got|earned|credited|salary|bonus|freelance|dividend|income|refund)\b", re.I
)
_INVEST_TRIGGERS = re.compile(
    r"\b(invested|bought|sip|mutual fund|nifty|sgb|stocks?|shares?|etf|ppf|nps)\b", re.I
)
_EXPENSE_TRIGGERS = re.compile(
    r"\b(spent|paid|bought|ordered|charged|bill|rent|emi|booked|dinner|lunch)\b", re.I
)

_AMOUNT_RE = re.compile(
    r"(?:₹|rs\.?|inr)?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(k|thousand|l|lac|lakh|lakhs|cr|crore|crores)?\b",
    re.I,
)


def _extract_amount(text: str) -> tuple[float | None, tuple[int, int] | None]:
    # Prefer numbers accompanied by currency/suffix or standalone financial amounts (avoid years/dates like 50 in Nifty 50 if better candidate exists)
    candidates: list[tuple[float, tuple[int, int], int]] = []
    for m in _AMOUNT_RE.finditer(text):
        raw_num = m.group(1).replace(",", "")
        try:
            val = float(raw_num)
        except ValueError:
            continue
        suffix = (m.group(2) or "").lower()
        score = 1
        if any(sym in m.group(0).lower() for sym in ("₹", "rs", "inr")) or suffix:
            score += 3
        if val >= 50:
            score += 1
        # Avoid mistaking "Nifty 50" or duration units like "2 days ago" / "3 months"
        after = text[m.end():m.end() + 12].lower()
        before = text[max(0, m.start() - 8):m.start()].lower()
        if "nifty" in before or re.match(r"^\s*(?:days?|months?|years?)\b", after):
            continue
        if suffix in ("k", "thousand"):
            val *= 1_000
        elif suffix in ("l", "lac", "lakh", "lakhs"):
            val *= 100_000
        elif suffix in ("cr", "crore", "crores"):
            val *= 10_000_000
        candidates.append((round(val, 2), (m.start(), m.end()), score))

    if not candidates:
        return None, None
    candidates.sort(key=lambda x: (-x[2], -x[0]))
    best = candidates[0]
    return best[0], best[1]


def _extract_date(text: str, now: datetime) -> tuple[datetime, str]:
    lower = text.lower()
    if "yesterday" in lower:
        return now - timedelta(days=1), "yesterday"
    m = re.search(r"(\d+)\s+days?\s+ago", lower)
    if m:
        d = int(m.group(1))
        return now - timedelta(days=d), m.group(0)
    if "last week" in lower:
        return now - timedelta(days=7), "last week"
    return now, "today"


def _extract_merchant(doc) -> str | None:
    """Use spaCy tokenization + preposition patterns ('on X', 'at X', 'to X', 'from X') to extract merchant."""
    tokens = [t for t in doc if not t.is_space]
    preps = {"on", "at", "to", "from", "for"}
    stopwords = {"upi", "card", "cash", "netbanking", "yesterday", "today", "rs", "inr", "bill", "via", "by"}
    for idx, tok in enumerate(tokens):
        if tok.text.lower() in preps and idx + 1 < len(tokens):
            collected = []
            for nxt in tokens[idx + 1:idx + 4]:
                low = nxt.text.lower()
                if low in stopwords or nxt.like_num or nxt.is_punct or low in {"via", "using", "with", "on"}:
                    break
                collected.append(nxt.text)
            if collected:
                return " ".join(collected).strip()
    return None


def classify_with_tfidf(text: str, feedback_rows: list[dict] | None = None) -> dict[str, Any]:
    """Classify text using the feedback-trained Logistic Regression + TF-IDF ExpenseClassifier."""
    if feedback_rows:
        clf = ExpenseClassifier()
        clf.fit_with_feedback(feedback_rows)
    else:
        clf = _BASE_CLASSIFIER

    ml_res = clf.classify(text)
    alts = ml_res.get("top_alternatives") or []
    return {
        "category": ml_res["category"],
        "confidence": ml_res["confidence"],
        "top_predictions": alts,
        "engine": f"nlp+{ml_res['model_version']} ({ml_res['source']})",
        "needs_review": ml_res.get("needs_review", False),
    }


def parse_financial_text(text: str, feedback_rows: list[dict] | None = None) -> dict[str, Any]:
    """
    Full NLP parse of a user utterance into intent, entities, category, and structured payload.
    """
    now = datetime.utcnow()
    cleaned = text.strip()
    doc = _NLP(cleaned)

    amount, amt_span = _extract_amount(cleaned)
    parsed_date, date_label = _extract_date(cleaned, now)

    payment_method = "UPI"
    pm_span = None
    for pat, method in _PAYMENT_PATTERNS:
        m = pat.search(cleaned)
        if m:
            payment_method = method
            pm_span = (m.start(), m.end())
            break

    # Intent detection
    if _INCOME_TRIGGERS.search(cleaned) and not _EXPENSE_TRIGGERS.search(cleaned):
        intent = "LOG_INCOME"
    elif _INVEST_TRIGGERS.search(cleaned) and "sip" in cleaned.lower():
        intent = "LOG_EXPENSE"  # logged as INVESTMENT expense or holding
    elif amount is not None or _EXPENSE_TRIGGERS.search(cleaned):
        intent = "LOG_EXPENSE"
    else:
        intent = "FINANCIAL_QUERY"

    classification = classify_with_tfidf(cleaned, feedback_rows=feedback_rows)
    merchant = _extract_merchant(doc)

    # Highlighted entities for UI
    entities = []
    if amount is not None and amt_span:
        entities.append({"label": "AMOUNT", "text": cleaned[amt_span[0]:amt_span[1]], "value": amount})
    if merchant:
        entities.append({"label": "MERCHANT", "text": merchant, "value": merchant})
    if pm_span:
        entities.append({"label": "PAYMENT", "text": cleaned[pm_span[0]:pm_span[1]], "value": payment_method})
    if date_label != "today":
        entities.append({"label": "DATE", "text": date_label, "value": parsed_date.strftime("%Y-%m-%d")})
    entities.append({"label": "CATEGORY", "text": classification["category"], "value": classification["category"]})

    # Income source inference if LOG_INCOME
    income_source = "SALARY"
    if "freelance" in cleaned.lower():
        income_source = "FREELANCE"
    elif "dividend" in cleaned.lower():
        income_source = "DIVIDENDS"
    elif "bonus" in cleaned.lower():
        income_source = "BONUS"

    return {
        "raw_text": cleaned,
        "tokens": [t.text for t in doc if not t.is_space],
        "intent": intent,
        "amount": amount,
        "category": classification["category"],
        "confidence": classification["confidence"],
        "top_predictions": classification["top_predictions"],
        "merchant": merchant or "General",
        "payment_method": payment_method,
        "income_source": income_source,
        "date": parsed_date.isoformat(),
        "date_label": date_label,
        "description": cleaned,
        "entities": entities,
        "nlp_engine": classification["engine"],
    }


_EVAL_BENCHMARK = [
    ("Spent 450 rs on Swiggy dinner via UPI", 450.0, "FOOD", "LOG_EXPENSE", "UPI"),
    ("Uber ride 320 to airport by card", 320.0, "TRAVEL", "LOG_EXPENSE", "CARD"),
    ("Paid 2499 for Airtel WiFi broadband bill", 2499.0, "BILLS", "LOG_EXPENSE", "UPI"),
    ("Received 1.2L salary from TechCorp", 120000.0, None, "LOG_INCOME", "UPI"),
    ("Bought medicines at Apollo Pharmacy for 890", 890.0, "MEDICAL", "LOG_EXPENSE", "UPI"),
    ("Monthly house rent 22000 via netbanking", 22000.0, "RENT", "LOG_EXPENSE", "NETBANKING"),
    ("Invested 15k in Nifty 50 SIP", 15000.0, "INVESTMENT", "LOG_EXPENSE", "UPI"),
    ("PVR cinema movie tickets 750 on card", 750.0, "ENTERTAINMENT", "LOG_EXPENSE", "CARD"),
]


def evaluate_nlp_pipeline(feedback_rows: list[dict] | None = None, extended: bool = False) -> dict[str, Any]:
    """Run deterministic evaluation benchmark on the integrated NLP + ML classifier pipeline."""
    from app.individual.ai_lab.nlp_benchmark import build_independent_nlp_dataset, run_benchmark

    if extended:
        full_dataset = build_independent_nlp_dataset()
        metrics = run_benchmark(parse_financial_text, feedback_rows=feedback_rows, cases=full_dataset)
        return {
            **metrics,
            "benchmark_mode": "extended_independent_660",
            "feedback_samples_loaded": len(feedback_rows or []),
            "classifier_version": _BASE_CLASSIFIER.model_version,
        }

    correct_cat = 0
    cat_total = 0
    correct_amt = 0
    correct_intent = 0
    cases = []

    for text, exp_amt, exp_cat, exp_intent, exp_pm in _EVAL_BENCHMARK:
        out = parse_financial_text(text, feedback_rows=feedback_rows)
        amt_ok = out["amount"] == exp_amt
        int_ok = out["intent"] == exp_intent
        if amt_ok:
            correct_amt += 1
        if int_ok:
            correct_intent += 1
        cat_ok = True
        if exp_cat is not None:
            cat_total += 1
            cat_ok = out["category"] == exp_cat
            if cat_ok:
                correct_cat += 1
        cases.append({
            "text": text,
            "predicted_category": out["category"],
            "confidence": out["confidence"],
            "amount_ok": amt_ok,
            "intent_ok": int_ok,
            "category_ok": cat_ok,
        })

    n = len(_EVAL_BENCHMARK)
    return {
        "benchmark_mode": "quick_regression",
        "benchmark_cases": n,
        "amount_accuracy": round(correct_amt / n, 3),
        "intent_accuracy": round(correct_intent / n, 3),
        "category_accuracy": round(correct_cat / max(1, cat_total), 3),
        "feedback_samples_loaded": len(feedback_rows or []),
        "classifier_version": _BASE_CLASSIFIER.model_version,
        "cases": cases,
    }
