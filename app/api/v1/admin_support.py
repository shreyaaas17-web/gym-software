from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.time import utc_now
from app.models.support import SupportRequest
from app.models.users import User
from app.schemas.support import SupportRequestOut, SupportRequestUpdate
from app.services.audit_log_service import write_audit_log


router = APIRouter(tags=["Admin | Support"])


def admin_required(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role not in {"admin", "superadmin"}:
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


@router.get("", response_model=list[SupportRequestOut])
def list_support_requests(
    status: Literal["open", "in_progress", "resolved", "closed"] | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _admin: User = Depends(admin_required),
):
    query = db.query(SupportRequest)
    if status:
        query = query.filter(SupportRequest.status == status)
    return (
        query.order_by(SupportRequest.created_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )


@router.patch("/{request_id}", response_model=SupportRequestOut)
def update_support_request(
    request_id: str,
    body: SupportRequestUpdate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
):
    if not body.model_fields_set or (
        body.status is None and "admin_response" not in body.model_fields_set
    ):
        raise HTTPException(status_code=422, detail="Provide a status or response")

    support_request = (
        db.query(SupportRequest)
        .filter(SupportRequest.request_id == request_id)
        .with_for_update()
        .first()
    )
    if support_request is None:
        raise HTTPException(status_code=404, detail="Support request not found")

    old_status = support_request.status
    if "status" in body.model_fields_set and body.status is not None:
        support_request.status = body.status
        if body.status in {"resolved", "closed"}:
            support_request.resolved_at = support_request.resolved_at or utc_now()
        else:
            support_request.resolved_at = None
    if "admin_response" in body.model_fields_set:
        support_request.admin_response = (
            body.admin_response.strip() if body.admin_response else None
        )
    support_request.assigned_to = admin.user_id
    support_request.updated_at = utc_now()
    write_audit_log(
        db,
        category="crud",
        action="support_request.updated",
        entity_type="support_request",
        entity_id=support_request.request_id,
        actor=admin,
        request=request,
        metadata={
            "previous_status": old_status,
            "status": support_request.status,
            "response_present": bool(support_request.admin_response),
        },
    )
    db.commit()
    db.refresh(support_request)
    return support_request
