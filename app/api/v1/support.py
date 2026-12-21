from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.support import SupportRequest
from app.models.users import User
from app.schemas.support import SupportRequestCreate, SupportRequestOut
from app.services.audit_log_service import write_audit_log


router = APIRouter(tags=["Support"])


@router.post("/requests", response_model=SupportRequestOut, status_code=201)
def create_support_request(
    body: SupportRequestCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    support_request = SupportRequest(
        user_id=current_user.user_id,
        subject=body.subject.strip(),
        category=body.category,
        message=body.message.strip(),
    )
    db.add(support_request)
    db.flush()
    write_audit_log(
        db,
        category="crud",
        action="support_request.created",
        entity_type="support_request",
        entity_id=support_request.request_id,
        actor=current_user,
        request=request,
        metadata={"category": support_request.category},
    )
    db.commit()
    db.refresh(support_request)
    return support_request


@router.get("/requests", response_model=list[SupportRequestOut])
def list_my_support_requests(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(SupportRequest)
        .filter(SupportRequest.user_id == current_user.user_id)
        .order_by(SupportRequest.created_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )


@router.get("/requests/{request_id}", response_model=SupportRequestOut)
def get_my_support_request(
    request_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    support_request = (
        db.query(SupportRequest)
        .filter(
            SupportRequest.request_id == request_id,
            SupportRequest.user_id == current_user.user_id,
        )
        .first()
    )
    if support_request is None:
        raise HTTPException(status_code=404, detail="Support request not found")
    return support_request
