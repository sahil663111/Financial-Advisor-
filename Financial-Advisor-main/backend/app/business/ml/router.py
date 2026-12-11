from fastapi import APIRouter, Depends
from typing import List

from app.database import get_db
from app.business.rbac.dependencies import OrgContext, require_org_member
from app.business.ml.schemas import (
    ForecastResponse,
    AnomalyResponse,
    ResolveAnomalyRequest,
    CreditRiskResponse,
    ScenarioRequest,
    HealthScoreResponse,
    StressTestRequest,
    ReconciliationTransactionInput,
    ReconciliationFeedbackRequest,
)
from app.business.ml import forecasting_service
from app.business.ml import anomaly_service
from app.business.ml import credit_risk_service
from app.business.ml import health_score_service
from app.business.ml import invoice_delay_service
from app.business.ml import reconciliation_service
from app.business.ml import stress_service
from app.business.ml import monitoring as ml_monitoring
from app.business.ml.customer_segmentation import segment_customers
from app.ml.duplicate_detector import detect_duplicate_records
from app.ml.recurring.detector import detect_recurring_expenses

router = APIRouter(tags=["Business - ML Intelligence"])

@router.get("/organizations/{org_id}/ml/forecast", response_model=ForecastResponse)
async def get_forecast(
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db)
):
    """
    Generates or fetches the latest 3-month cash flow and revenue forecast.
    """
    return await forecasting_service.generate_cashflow_forecast(ctx.org_id, db, months_back=12, forecast_months=3)

@router.get("/organizations/{org_id}/ml/anomalies", response_model=List[AnomalyResponse])
async def get_anomalies(
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db)
):
    """
    Runs anomaly detection on recent expenses and returns unresolved anomalies.
    """
    return await anomaly_service.detect_expense_anomalies(ctx.org_id, db, days_back=30)

@router.post("/organizations/{org_id}/ml/anomalies/{anomaly_id}/resolve")
async def resolve_anomaly(
    anomaly_id: str,
    req: ResolveAnomalyRequest,
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db)
):
    """
    Marks an anomaly as resolved with an optional note.
    """
    await anomaly_service.resolve_anomaly(ctx.org_id, anomaly_id, req.resolution_note, db)
    return {"status": "success", "message": "Anomaly resolved"}

@router.get("/organizations/{org_id}/ml/credit-risk", response_model=CreditRiskResponse)
async def get_credit_risk(
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db)
):
    """
    Calculates the Predicted Business Credit Risk Indicator.
    """
    return await credit_risk_service.calculate_credit_risk(ctx.org_id, db)

@router.post("/organizations/{org_id}/ml/scenarios/simulate", response_model=ForecastResponse)
async def simulate_scenario(
    req: ScenarioRequest,
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db)
):
    """
    Runs a scenario simulation by temporarily modifying historical baseline before forecasting.
    """
    return await forecasting_service.simulate_scenario(ctx.org_id, db, req, months_back=12, forecast_months=3)


@router.get("/organizations/{org_id}/ml/health-score", response_model=HealthScoreResponse)
async def get_health_score(
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db)
):
    """
    Calculates the composite Business Health Score.
    """
    return await health_score_service.calculate_health_score(ctx.org_id, db)


@router.get("/organizations/{org_id}/ml/invoice-delays")
async def get_invoice_delay_predictions(
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db),
):
    """Predict expected payment delays and overdue probabilities on open invoices."""
    return await invoice_delay_service.predict_open_invoices(ctx.org_id, db)


@router.post("/organizations/{org_id}/ml/invoice-delays/train")
async def train_invoice_delay_model(
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db),
):
    """Train organization-specific invoice payment-delay model on real paid invoices."""
    return await invoice_delay_service.train_org_invoice_delay_model(ctx.org_id, db)


@router.get("/organizations/{org_id}/ml/recurring")
async def get_business_recurring_expenses(
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db),
):
    """Detect recurring vendor bills & business subscriptions."""
    cursor = db.biz_expenses.find({"org_id": ctx.org_id, "status": {"$ne": "REJECTED"}}).sort("date", 1).limit(500)
    items = [doc async for doc in cursor]
    return detect_recurring_expenses(items)


@router.post("/organizations/{org_id}/ml/reconciliation/suggest")
async def suggest_reconciliation(
    req: ReconciliationTransactionInput,
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db),
):
    """Suggest candidate invoice/bill/journal matches for a bank transaction."""
    return await reconciliation_service.suggest_reconciliation_matches(ctx.org_id, req, db)


@router.post("/organizations/{org_id}/ml/reconciliation/feedback")
async def submit_reconciliation_feedback(
    req: ReconciliationFeedbackRequest,
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db),
):
    """Record human approval/rejection feedback for reconciliation matches."""
    return await reconciliation_service.record_reconciliation_feedback(ctx.org_id, ctx.user_id, req, db)


@router.post("/organizations/{org_id}/ml/stress-test")
async def run_stress_test(
    req: StressTestRequest,
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db),
):
    """Run cash-flow early warning and shock stress test."""
    return await stress_service.run_business_stress_test(ctx.org_id, req, db)


@router.get("/organizations/{org_id}/ml/monitoring")
async def get_ml_monitoring(
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db),
):
    """Inspect ML model versions, training sources, backtest MAE, and anomaly metrics."""
    return await ml_monitoring.get_ml_monitoring_summary(ctx.org_id, db)


@router.get("/organizations/{org_id}/ml/customer-segments")
async def get_customer_segments(
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db),
):
    """Cluster B2B customers by RFM & payment delay behavior and assess revenue concentration."""
    return await segment_customers(ctx.org_id, db)


@router.post("/organizations/{org_id}/ml/duplicates/scan")
async def scan_business_duplicates(
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db),
):
    """Scan organization expenses and invoices for near-duplicate postings or split bills."""
    exps = [doc async for doc in db.biz_expenses.find({"org_id": ctx.org_id, "status": {"$ne": "REJECTED"}}).sort("date", -1).limit(300)]
    invs = [doc async for doc in db.biz_invoices.find({"org_id": ctx.org_id, "status": {"$ne": "CANCELLED"}}).sort("issue_date", -1).limit(300)]
    exp_scan = detect_duplicate_records(exps, amount_key="amount", date_key="date")
    inv_scan = detect_duplicate_records(invs, amount_key="total_amount", date_key="issue_date")
    return {
        "org_id": ctx.org_id,
        "expenses_duplicate_scan": exp_scan,
        "invoices_duplicate_scan": inv_scan,
        "total_flagged_pairs": exp_scan["duplicate_count"] + inv_scan["duplicate_count"],
    }
