from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime


class ForecastDataPoint(BaseModel):
    date: str
    actual_value: Optional[float] = None
    forecast_value: Optional[float] = None
    lower_bound: Optional[float] = None
    upper_bound: Optional[float] = None


class ForecastResponse(BaseModel):
    model_config = {"protected_namespaces": ()}
    revenue_forecast: List[ForecastDataPoint]
    expense_forecast: List[ForecastDataPoint]
    net_cash_forecast: List[ForecastDataPoint]
    currency: str = "INR"
    last_updated: datetime
    model_metadata: Optional[dict] = None


class AnomalyResponse(BaseModel):
    id: str
    date: datetime
    amount: float
    category: str
    description: str
    is_anomaly: bool
    z_score: float
    severity: str  # e.g., "HIGH", "MEDIUM"
    reason: str
    is_resolved: bool


class ResolveAnomalyRequest(BaseModel):
    resolution_note: str


class CreditRiskResponse(BaseModel):
    model_config = {"protected_namespaces": ()}
    score: int = Field(..., ge=0, le=1000)
    risk_category: str  # "Low", "Medium", "High"
    positive_factors: List[str]
    risk_factors: List[str]
    last_updated: datetime
    ml_distress_probability: Optional[float] = None
    model_version: str = "gbdt-sme-risk-v2"
    training_source: str = "synthetic_sme_calibration"


class ScenarioRequest(BaseModel):
    revenue_change_pct: float = 0.0
    expense_change_pct: float = 0.0
    new_fixed_cost_monthly: float = 0.0


class HealthMetricComponent(BaseModel):
    name: str
    value: Optional[float] = None
    score: int = Field(..., ge=0, le=100)
    status: str
    impact: str


class HealthScoreResponse(BaseModel):
    score: int = Field(..., ge=0, le=100)
    status: str
    components: List[HealthMetricComponent]
    last_updated: datetime


class StressTestRequest(BaseModel):
    revenue_shock_pct: float = -20.0
    expense_shock_pct: float = 10.0
    invoice_delay_shock_days: int = 21
    extra_monthly_payroll: float = 0.0
    horizon_months: int = Field(default=3, ge=1, le=12)


class ReconciliationTransactionInput(BaseModel):
    transaction_id: Optional[str] = None
    date: datetime
    amount: float
    description: str
    direction: str = "CREDIT"  # CREDIT (inflow) or DEBIT (outflow)


class ReconciliationFeedbackRequest(BaseModel):
    transaction_description: str
    transaction_amount: float
    candidate_type: str  # INVOICE | BILL | JOURNAL
    candidate_id: str
    candidate_label: str
    accepted: bool
