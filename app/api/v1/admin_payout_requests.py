"""Admin review of gym payout requests; this router never initiates transfers."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.time import utc_now
from app.models.financials import GymPayoutRequest
from app.models.users import User
from app.schemas.payouts import GymPayoutRequestDecision, GymPayoutRequestOut
from app.services.audit_log_service import write_audit_log


router = APIRouter(tags=["Admin | Payout Requests"])


def admin_required(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role not in {"admin", "superadmin"}:
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


@router.get("", response_model=list[GymPayoutRequestOut])
def list_payout_requests(
    status: Literal["pending", "approved", "rejected"] | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _admin: User = Depends(admin_required),
):
    query = db.query(GymPayoutRequest)
    if status:
        query = query.filter(GymPayoutRequest.status == status)
    return (
        query.order_by(GymPayoutRequest.created_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )


@router.post("/{request_id}/decision", response_model=GymPayoutRequestOut)
def decide_payout_request(
    request_id: str,
    body: GymPayoutRequestDecision,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
):
    exists = db.query(GymPayoutRequest.request_id).filter(
        GymPayoutRequest.request_id == request_id
    ).first()
    if not exists:
        raise HTTPException(status_code=404, detail="Payout request not found")
    updated = (
        db.query(GymPayoutRequest)
        .filter(
            GymPayoutRequest.request_id == request_id,
            GymPayoutRequest.status == "pending",
        )
        .update(
            {
                GymPayoutRequest.status: body.decision,
                GymPayoutRequest.decision_by: admin.user_id,
                GymPayoutRequest.decision_at: utc_now(),
                GymPayoutRequest.decision_note: body.note,
            },
            synchronize_session=False,
        )
    )
    if updated != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Payout request has already been reviewed")

    payout_request = db.get(GymPayoutRequest, request_id)
    if payout_request is None:
        db.rollback()
        raise HTTPException(status_code=404, detail="Payout request not found")
    write_audit_log(
        db,
        category="crud",
        action=f"gym_payout_request.{body.decision}_record_only",
        entity_type="gym_payout_request",
        entity_id=request_id,
        actor=admin,
        request=request,
        metadata={
            "gym_id": payout_request.gym_id,
            "amount": str(payout_request.amount),
            "currency": payout_request.currency,
        },
    )
    db.commit()
    db.refresh(payout_request)
    return payout_request
