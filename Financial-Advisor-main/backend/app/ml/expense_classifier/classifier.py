"""
Expense Classifier — TF-IDF + LogisticRegression + Word-Boundary Rules + Feedback Learning (v2).
Combines a supervised text classifier trained on curated Indian transaction descriptions
with user correction feedback and word-boundary keyword matching.
"""
import re
from typing import Optional
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline


RULES: list[tuple[list[str], str]] = [
    (["swiggy", "zomato", "dunzo", "restaurant", "cafe", "dhaba", "hotel", "biryani",
      "pizza", "burger", "coffee", "chai", "food", "meal", "lunch", "dinner", "breakfast",
      "snack", "grocery", "vegetables", "fruits", "supermart", "bigbasket", "blinkit",
      "zepto", "instamart", "bakery", "starbucks", "dominos"], "FOOD"),
    (["uber", "ola", "rapido", "auto", "cab", "taxi", "bus", "metro", "train", "irctc",
      "flight", "indigo", "air india", "spicejet", "vistara", "airline", "petrol", "fuel",
      "diesel", "cng", "toll", "parking", "travel", "trip", "journey", "fastag"], "TRAVEL"),
    (["amazon", "flipkart", "myntra", "meesho", "ajio", "nykaa", "shopping", "clothes",
      "dress", "shoes", "shirt", "jeans", "accessories", "watch", "electronics", "mobile",
      "laptop", "gadget", "purchase", "croma", "reliance digital"], "SHOPPING"),
    (["electricity", "water", "gas", "broadband", "wifi", "internet", "airtel", "jio",
      "vodafone", "bsnl", "recharge", "mobile bill", "utility", "maintenance", "society",
      "cable", "dth", "tata sky", "subscription", "netflix", "hotstar", "prime",
      "spotify", "youtube premium", "bescom", "tata power"], "BILLS"),
    (["rent", "rental", "house rent", "flat rent", "pg", "hostel", "accommodation",
      "lease", "nobroker", "landlord"], "RENT"),
    (["emi", "loan payment", "equated monthly", "home loan", "car loan", "personal loan",
      "credit card payment", "mortgage", "bajaj finserv", "hdfc loan"], "EMI"),
    (["hospital", "clinic", "doctor", "medicine", "pharmacy", "medical", "health",
      "apollo", "fortis", "max hospital", "1mg", "netmeds", "pharmeasy", "diagnostic",
      "lab", "test", "surgery", "dental", "eye care", "physiotherapy", "practo"], "MEDICAL"),
    (["school", "college", "university", "course", "fees", "tuition", "coaching",
      "udemy", "coursera", "byju", "unacademy", "books", "stationery", "exam",
      "certification", "education", "upgrad"], "EDUCATION"),
    (["movie", "cinema", "pvr", "inox", "concert", "show", "theatre", "gaming",
      "game", "sports", "gym", "fitness", "club", "party", "outing", "fun",
      "amusement", "bowling", "karting", "bookmyshow", "cultfit"], "ENTERTAINMENT"),
    (["zerodha", "groww", "upstox", "angel", "mutual fund", "sip", "nps", "ppf",
      "stock", "share", "equity", "bond", "fd", "fixed deposit", "gold", "invest",
      "portfolio", "demat", "kuvera", "coin"], "INVESTMENT"),
]


# Seed training corpus spanning Indian merchant & transaction phrasing
_BASE_TRAINING_CORPUS: list[tuple[str, str]] = [
    ("swiggy food order biryani dinner", "FOOD"),
    ("zomato lunch thali restaurant", "FOOD"),
    ("blinkit groceries milk vegetables", "FOOD"),
    ("zepto instant grocery fruits bread", "FOOD"),
    ("bigbasket monthly supermarket groceries", "FOOD"),
    ("starbucks coffee evening snack", "FOOD"),
    ("chai sutta bar tea breakfast", "FOOD"),
    ("dominos pizza dinner weekend", "FOOD"),
    ("local dhaba meal lunch", "FOOD"),
    ("uber cab ride office commute", "TRAVEL"),
    ("ola auto ride station", "TRAVEL"),
    ("rapido bike taxi commute", "TRAVEL"),
    ("irctc train ticket booking", "TRAVEL"),
    ("indigo flight ticket delhi mumbai", "TRAVEL"),
    ("indian oil petrol fuel refill", "TRAVEL"),
    ("hpcl diesel highway fastag toll", "TRAVEL"),
    ("delhi metro card recharge", "TRAVEL"),
    ("airport parking cab travel", "TRAVEL"),
    ("amazon electronics headphones purchase", "SHOPPING"),
    ("flipkart shoes clothes sale", "SHOPPING"),
    ("myntra shirt jeans fashion order", "SHOPPING"),
    ("ajio dress sneakers apparel", "SHOPPING"),
    ("nykaa cosmetics skincare order", "SHOPPING"),
    ("croma laptop charger accessory", "SHOPPING"),
    ("meesho home decor shopping", "SHOPPING"),
    ("airtel fiber broadband wifi bill", "BILLS"),
    ("jio prepaid mobile recharge", "BILLS"),
    ("bescom electricity power bill", "BILLS"),
    ("indane cooking gas cylinder bill", "BILLS"),
    ("apartment society maintenance charges", "BILLS"),
    ("netflix monthly streaming subscription", "BILLS"),
    ("spotify premium music subscription", "BILLS"),
    ("tata power utility electricity bill", "BILLS"),
    ("water board monthly utility bill", "BILLS"),
    ("monthly house rent transfer landlord", "RENT"),
    ("flat rent upi payment", "RENT"),
    ("pg hostel monthly accommodation rent", "RENT"),
    ("apartment lease rent payment", "RENT"),
    ("hdfc home loan emi debit", "EMI"),
    ("icici car loan monthly emi", "EMI"),
    ("bajaj finserv personal loan installment", "EMI"),
    ("credit card bill emi payment", "EMI"),
    ("mortgage monthly equated installment", "EMI"),
    ("apollo pharmacy medicines prescription", "MEDICAL"),
    ("tata 1mg medicine order tablets", "MEDICAL"),
    ("pharmeasy health checkup lab test", "MEDICAL"),
    ("fortis hospital doctor consultation", "MEDICAL"),
    ("dental clinic root canal checkup", "MEDICAL"),
    ("practo online doctor appointment", "MEDICAL"),
    ("coursera data science course fee", "EDUCATION"),
    ("udemy python programming course", "EDUCATION"),
    ("college semester tuition fees", "EDUCATION"),
    ("school books stationery notebooks", "EDUCATION"),
    ("certification exam registration fee", "EDUCATION"),
    ("pvr cinemas movie tickets popcorn", "ENTERTAINMENT"),
    ("bookmyshow inox weekend movie", "ENTERTAINMENT"),
    ("cultfit gym membership renewal", "ENTERTAINMENT"),
    ("concert tickets live show outing", "ENTERTAINMENT"),
    ("playstation gaming store purchase", "ENTERTAINMENT"),
    ("zerodha kite equity delivery", "INVESTMENT"),
    ("groww mutual fund monthly sip", "INVESTMENT"),
    ("ppf public provident fund deposit", "INVESTMENT"),
    ("nps tier 1 retirement contribution", "INVESTMENT"),
    ("sbi fixed deposit investment", "INVESTMENT"),
    ("sovereign gold bond investment", "INVESTMENT"),
    ("miscellaneous cash withdrawal atm", "OTHER"),
    ("general petty sundry adjustment", "OTHER"),
    ("unknown transfer reference note", "OTHER"),
]


class ExpenseClassifier:
    """
    Hybrid ML + Word-Boundary Expense Classifier (v2).
    Uses TF-IDF + LogisticRegression trained on base corpus + user correction feedback,
    combined with word-boundary regex matching for transparent explanations.
    """

    model_version: str = "tfidf-logreg-v2"

    def __init__(self):
        self._pipeline: Optional[Pipeline] = None
        self._feedback_count: int = 0
        self._exact_feedback_map: dict[str, str] = {}
        self._compiled_rules: list[tuple[list[tuple[str, re.Pattern]], str]] = [
            (
                [(kw, re.compile(rf"\b{re.escape(kw)}\b")) for kw in keywords],
                category,
            )
            for keywords, category in RULES
        ]
        self.fit_with_feedback([])

    def fit_with_feedback(self, feedback_rows: list[dict]) -> dict:
        """
        Train / retrain the TF-IDF + LogisticRegression pipeline with optional
        user correction feedback rows: [{"text": ..., "category": ...}, ...].
        """
        texts = [t for t, _ in _BASE_TRAINING_CORPUS]
        labels = [c for _, c in _BASE_TRAINING_CORPUS]

        # Also add rule keywords as synthetic single-phrase anchors
        for keywords, category in RULES:
            for kw in keywords:
                texts.append(kw)
                labels.append(category)

        self._exact_feedback_map = {}
        valid_feedback = 0
        for row in feedback_rows or []:
            txt = (row.get("text") or "").strip()
            cat = (row.get("category") or "").strip().upper()
            if txt and cat:
                self._exact_feedback_map[txt.lower()] = cat
                # Weight verified user corrections 4x so the classifier adapts immediately
                for _ in range(4):
                    texts.append(txt)
                    labels.append(cat)
                valid_feedback += 1

        pipe = Pipeline([
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), lowercase=True, sublinear_tf=True)),
            ("clf", LogisticRegression(max_iter=1000, C=2.5, class_weight="balanced", random_state=42)),
        ])
        pipe.fit(texts, labels)
        self._pipeline = pipe
        self._feedback_count = valid_feedback
        return {
            "training_samples": len(texts),
            "feedback_samples": valid_feedback,
            "classes": list(pipe.classes_),
        }

    def _match_word_boundary_rule(self, text_lower: str) -> Optional[tuple[str, str]]:
        for patterns, category in self._compiled_rules:
            for kw, pat in patterns:
                if pat.search(text_lower):
                    return category, kw
        return None

    def classify(self, text: str) -> dict:
        """
        Classify expense description into a category.
        Returns category, confidence, source, matched_keyword, top_alternatives, needs_review.
        """
        text_clean = (text or "").strip()
        text_lower = text_clean.lower()

        if not text_clean:
            return {
                "category": "OTHER",
                "confidence": 0.0,
                "model_version": self.model_version,
                "source": "empty_input",
                "matched_keyword": None,
                "top_alternatives": [],
                "needs_review": True,
            }

        # 1. Exact prior user correction match
        if text_lower in self._exact_feedback_map:
            cat = self._exact_feedback_map[text_lower]
            return {
                "category": cat,
                "confidence": 0.98,
                "model_version": self.model_version,
                "source": "user_feedback_exact",
                "matched_keyword": None,
                "top_alternatives": [],
                "needs_review": False,
            }

        # 2. ML prediction (TF-IDF + LogisticRegression)
        probs = self._pipeline.predict_proba([text_clean])[0]
        classes = list(self._pipeline.classes_)
        ranked = sorted(zip(classes, probs), key=lambda x: x[1], reverse=True)
        ml_cat, ml_conf = ranked[0][0], float(ranked[0][1])

        # 3. Word-boundary rule signal
        rule_hit = self._match_word_boundary_rule(text_lower)

        final_cat = ml_cat
        final_conf = ml_conf
        matched_kw = rule_hit[1] if rule_hit else None
        source = "ml_tfidf_logreg"

        if rule_hit:
            rule_cat, kw = rule_hit
            if rule_cat == ml_cat:
                # Agreement boosts confidence
                final_conf = min(0.97, max(ml_conf, 0.85))
                source = "ml_and_rule_consensus"
            elif ml_conf < 0.55 and self._feedback_count == 0:
                final_cat = rule_cat
                final_conf = 0.82
                source = "word_boundary_rule"

        alternatives = [
            {"category": c, "confidence": round(float(p), 3)}
            for c, p in ranked[:3]
        ]

        return {
            "category": final_cat,
            "confidence": round(final_conf, 3),
            "model_version": self.model_version,
            "source": source,
            "matched_keyword": matched_kw,
            "top_alternatives": alternatives,
            "needs_review": final_conf < 0.65,
        }

    def get_model_info(self) -> dict:
        return {
            "model_version": self.model_version,
            "type": "tfidf_logistic_regression_with_feedback",
            "categories": [cat for _, cat in RULES] + ["OTHER"],
            "feedback_samples": self._feedback_count,
            "base_corpus_size": len(_BASE_TRAINING_CORPUS),
        }
