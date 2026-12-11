from typing import Optional
from fastapi import APIRouter, Depends, Query

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.twin.schemas import TwinLinkRequest, TwinSimulateRequest, ProposalDecisionRequest
from app.twin import service

router = APIRouter(prefix="/twin", tags=["Personal-Business Financial Twin"])


@router.get("/links")
async def get_twin_links(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    return await service.list_twin_links(current_user["_id"], db)


@router.post("/links")
async def create_or_update_twin_link(
    req: TwinLinkRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    return await service.upsert_twin_link(current_user["_id"], req, db)


@router.delete("/links/{org_id}")
async def delete_twin_link(
    org_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    return await service.revoke_twin_link(current_user["_id"], org_id, db)


@router.post("/simulate")
async def simulate_twin(
    req: TwinSimulateRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    return await service.simulate_financial_twin(current_user["_id"], req, db)


@router.get("/proposals")
async def get_proposals(
    org_id: Optional[str] = Query(default=None),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    return await service.list_proposals(current_user["_id"], org_id, db)


@router.post("/proposals/{proposal_id}/decide")
async def decide_proposal(
    proposal_id: str,
    req: ProposalDecisionRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    return await service.decide_proposal(current_user["_id"], proposal_id, req, db)
