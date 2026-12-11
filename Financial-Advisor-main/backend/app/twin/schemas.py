from typing import Optional
from pydantic import BaseModel, Field


class TwinLinkRequest(BaseModel):
    org_id: str
    allow_personal_to_business_reads: bool = True
    allow_business_to_personal_reads: bool = True
    notes: Optional[str] = None


class TwinSimulateRequest(BaseModel):
    org_id: str
    proposed_owner_withdrawal_monthly: float = Field(default=50000.0, ge=0.0)
    proposed_new_hire_monthly: float = Field(default=0.0, ge=0.0)
    personal_goal_id: Optional[str] = None
    revenue_shock_pct: float = Field(default=0.0, ge=-80.0, le=50.0)
    invoice_delay_extra_days: int = Field(default=0, ge=0, le=90)
    personal_expense_shock_monthly: float = Field(default=0.0, ge=0.0)
    horizon_months: int = Field(default=6, ge=3, le=12)
    create_proposals: bool = True


class ProposalDecisionRequest(BaseModel):
    decision: str  # APPROVE | REJECT
    note: Optional[str] = None
