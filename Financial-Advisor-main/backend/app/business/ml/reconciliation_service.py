"""
Learned Bank Reconciliation Assistant.

Matches bank statement transactions against open invoices, pending vendor bills,
and posted journal entries using TF-IDF n-gram cosine similarity, amount/date
Gaussian proximity, and an online LogisticRegression ranker trained on human
accept/reject decisions in `db.reconciliation_feedback`.
"""
from datetime import datetime
import math
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics.pairwise import cosine_similarity

from app.business.ml.schemas import ReconciliationFeedbackRequest, ReconciliationTransactionInput


def _parse_dt(val) -> datetime:
    if isinstance(val, datetime):
        return val.replace(tzinfo=None)
    if isinstance(val, str):
        try:
            return datetime.fromisoformat(val.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            pass
    return datetime.utcnow()


def _tfidf_similarity(a: str, b: str) -> float:
    sa = (a or "").strip()
    sb = (b or "").strip()
    if not sa or not sb:
        return 0.0
    try:
        vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=True)
        mat = vec.fit_transform([sa, sb])
        return float(cosine_similarity(mat[0:1], mat[1:2])[0, 0])
    except Exception:
        ta = set(sa.lower().split())
        tb = set(sb.lower().split())
        return (len(ta & tb) / len(ta | tb)) if (ta and tb) else 0.0


def _fit_feedback_ranker(feedback_rows: list[dict[str, Any]]) -> LogisticRegression | None:
    """Train a binary ranker over prior user reconciliation approvals/rejections."""
    labels = [1 if bool(fb.get("accepted")) else 0 for fb in feedback_rows]
    if len(feedback_rows) < 6 or len(set(labels)) < 2:
        return None
    X_fb = []
    for fb in feedback_rows:
        sim = _tfidf_similarity(str(fb.get("transaction_description", "")), str(fb.get("candidate_label", "")))
        tx_a = abs(float(fb.get("transaction_amount") or 0.0))
        cand_a = abs(float(fb.get("candidate_amount") or tx_a))
        amt_sim = math.exp(-abs(tx_a - cand_a) / max(tx_a, 1.0) * 8.0) if tx_a > 0 else 0.5
        X_fb.append([sim, amt_sim])
    clf = LogisticRegression(random_state=42)
    clf.fit(np.asarray(X_fb, dtype=float), np.asarray(labels, dtype=int))
    return clf


async def suggest_reconciliation_matches(
    org_id: str,
    tx: ReconciliationTransactionInput,
    db,
    limit: int = 5,
) -> dict[str, Any]:
    """
    Score candidate matches from invoices, bills, and posted journal entries
    using TF-IDF similarity and learned LogisticRegression feedback ranking.
    """
    feedback_rows = [
        doc async for doc in db.reconciliation_feedback.find({"org_id": org_id}).sort("created_at", -1).limit(200)
    ]
    feedback_boost: dict[str, float] = {}
    for fb in feedback_rows:
        key = f"{fb.get('candidate_type')}:{fb.get('candidate_label', '').lower()}"
        delta = 0.15 if fb.get("accepted") else -0.2
        feedback_boost[key] = max(-0.4, min(0.4, feedback_boost.get(key, 0.0) + delta))

    ranker = _fit_feedback_ranker(feedback_rows)
    candidates: list[dict[str, Any]] = []
    tx_amt = abs(float(tx.amount))
    tx_dt = _parse_dt(tx.date)
    direction = tx.direction.upper()

    if direction == "CREDIT":
        async for inv in db.biz_invoices.find({"org_id": org_id, "status": {"$in": ["SENT", "PARTIALLY_PAID", "OVERDUE"]}}).limit(100):
            cand_amt = float(inv.get("amount_due", inv.get("total_amount", 0.0)) or 0.0)
            cand_dt = _parse_dt(inv.get("due_date") or inv.get("issue_date"))
            label = f"{inv.get('invoice_number', '')} {inv.get('customer_name', '')}".strip()
            candidates.append({
                "candidate_type": "INVOICE",
                "candidate_id": str(inv["_id"]),
                "candidate_label": label,
                "amount": cand_amt,
                "date": cand_dt,
                "status": inv.get("status"),
            })

    if direction == "DEBIT":
        async for bill in db.biz_bills.find({"org_id": org_id, "status": {"$in": ["PENDING", "PARTIALLY_PAID", "OVERDUE"]}}).limit(100):
            cand_amt = float(bill.get("amount_due", bill.get("total_amount", 0.0)) or 0.0)
            cand_dt = _parse_dt(bill.get("due_date") or bill.get("bill_date"))
            label = f"{bill.get('bill_number', '')} {bill.get('vendor_name', '')}".strip()
            candidates.append({
                "candidate_type": "BILL",
                "candidate_id": str(bill["_id"]),
                "candidate_label": label,
                "amount": cand_amt,
                "date": cand_dt,
                "status": bill.get("status"),
            })

    async for je in db.journal_entries.find({"org_id": org_id, "status": "POSTED"}).sort("date", -1).limit(80):
        cand_amt = float(je.get("total_debit", 0.0) or 0.0)
        cand_dt = _parse_dt(je.get("date"))
        label = f"{je.get('entry_number', '')} {je.get('description', '')} {je.get('reference') or ''}".strip()
        candidates.append({
            "candidate_type": "JOURNAL",
            "candidate_id": str(je["_id"]),
            "candidate_label": label,
            "amount": cand_amt,
            "date": cand_dt,
            "status": je.get("status"),
        })

    scored = []
    for c in candidates:
        amt_diff = abs(tx_amt - c["amount"])
        amt_score = math.exp(-amt_diff / max(tx_amt, 1.0) * 8.0)
        days_diff = abs((tx_dt - c["date"]).days)
        date_score = math.exp(-days_diff / 21.0)
        text_score = _tfidf_similarity(tx.description, c["candidate_label"])

        fb_key = f"{c['candidate_type']}:{c['candidate_label'].lower()}"
        learned_adj = feedback_boost.get(fb_key, 0.0)
        base_score = (0.52 * amt_score) + (0.18 * date_score) + (0.30 * text_score) + learned_adj

        if ranker is not None:
            ml_prob = float(ranker.predict_proba(np.array([[text_score, amt_score]], dtype=float))[0, 1])
            blended = 0.65 * base_score + 0.35 * ml_prob
        else:
            ml_prob = None
            blended = base_score

        confidence = round(max(0.0, min(0.99, blended)), 3)
        if confidence >= 0.2:
            scored.append({
                "candidate_type": c["candidate_type"],
                "candidate_id": c["candidate_id"],
                "candidate_label": c["candidate_label"],
                "candidate_amount": round(c["amount"], 2),
                "candidate_date": c["date"].isoformat(),
                "amount_diff": round(amt_diff, 2),
                "days_diff": days_diff,
                "text_similarity": round(text_score, 3),
                "learned_feedback_adj": round(learned_adj, 3),
                "ml_rank_probability": round(ml_prob, 3) if ml_prob is not None else None,
                "confidence": confidence,
                "requires_approval": True,
            })

    scored.sort(key=lambda x: x["confidence"], reverse=True)
    return {
        "model_version": "tfidf-logreg-recon-v2" if ranker is not None else "tfidf-heuristic-recon-v2",
        "learned_ranker_active": ranker is not None,
        "transaction": {
            "description": tx.description,
            "amount": round(tx_amt, 2),
            "direction": direction,
            "date": tx_dt.isoformat(),
        },
        "suggestions": scored[:limit],
        "feedback_history_count": len(feedback_rows),
        "human_approval_required": True,
    }


async def record_reconciliation_feedback(
    org_id: str,
    user_id: str,
    req: ReconciliationFeedbackRequest,
    db,
) -> dict[str, Any]:
    now = datetime.utcnow()
    doc = {
        "org_id": org_id,
        "user_id": user_id,
        "transaction_description": req.transaction_description,
        "transaction_amount": req.transaction_amount,
        "candidate_type": req.candidate_type,
        "candidate_id": req.candidate_id,
        "candidate_label": req.candidate_label,
        "accepted": req.accepted,
        "created_at": now,
    }
    res = await db.reconciliation_feedback.insert_one(doc)
    return {
        "id": str(res.inserted_id),
        "status": "approved" if req.accepted else "rejected",
        "message": "Reconciliation feedback saved and will retrain match rankings.",
    }
