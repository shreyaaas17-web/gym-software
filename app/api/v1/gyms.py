from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, Request, UploadFile, File, Form
from sqlalchemy.orm import Session
from app.crud.favorites import toggle_favorite_gym
from app.schemas.gyms import (
    GymCreate,
    GymDocumentType,
    GymListResponse,
    GymResponse,
    GymUpdate,
    GymPhotoResponse,
    GymDocumentResponse,
    GymStaffCreate,
    GymStaffRead,
    GymStaffListResponse,
    GymQRCodeOut,
    GymReceivePaymentsOut,
    GymReceivePaymentsUpsert,
    GymOwnerVerificationStatusSchema,
)
from app.schemas.verifications import VerificationWithdrawRequest
from app.core.dependencies import get_db, get_current_user, require_gym_owner
from app.crud.gym import create_gym, get_gym, get_gym_by_id, get_gyms, search_gyms, list_gym_staff, add_staff_to_gym, remove_staff_from_gym
from app.crud.gym_media import add_or_replace_gym_photo, list_gym_photos, delete_gym_photo, add_or_replace_gym_document, list_gym_documents, delete_gym_document
from app.crud import gym_qr_code as crud
from app.crud import gym_owner as crud_gym_owner
from app.schemas.checkins import CheckinListResponse, CheckinRequest, CheckinResponse
from app.crud.checkins import get_gym_checkins

from app.models.announcements import Announcement
from app.models.financials import Payout
from app.models.leads import GymLead
from app.schemas.leads import GymLeadCreate
from app.schemas.announcements import (
    AnnouncementCreate,
    AnnouncementResponse,
    AnnouncementUpdateRequest
)
from app.crud.announcements import (
    create_announcement,
    list_published_announcements_for_gym
)

from app.services.checkin_service import perform_checkin
from app.services.paystack_service import PaystackService, ensure_paystack_payouts_enabled
from app.services.audit_log_service import write_audit_log
from app.models.verifications import VerificationApplication
from app.core.time import utc_now



router = APIRouter(tags=["Gyms"])
paystack_service = PaystackService()


@router.post("/", response_model=GymResponse)
def create_gym_endpoint(
    gym_data: GymCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user),
):
    # Only gym_owner can create a gym
    if current_user.role != "gym_owner":
        raise HTTPException(status_code=403, detail="Only gym owners can create gyms")
    
    gym = create_gym(db=db, owner_id=current_user.user_id, gym_data=gym_data)
    write_audit_log(
        db,
        category="crud",
        action="gym.created",
        entity_type="gym",
        entity_id=gym.gym_id,
        actor=current_user,
        request=request,
        success=True,
        metadata={"owner_id": current_user.user_id},
    )
    db.commit()
    return gym


@router.post("/request-verification")
async def request_gym_owner_verification(
    request: Request,
    document_types: str = Form(...),
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    if current_user.role != "gym_owner":
        raise HTTPException(status_code=403, detail="You are not a gym owner")

    doc_types = [dt.strip() for dt in document_types.split(",") if dt.strip()]
    if len(files) != len(doc_types):
        raise HTTPException(status_code=400, detail="Each file must have a document type")

    uploaded_files = [
        {"file": f.file, "filename": f.filename, "document_type": dt}
        for f, dt in zip(files, doc_types)
    ]

    try:
        application = crud_gym_owner.create_verification_request(
            db=db,
            user_id=current_user.user_id,
            uploaded_files=uploaded_files,
            uploader_id=current_user.user_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    write_audit_log(
        db,
        category="crud",
        action="gym_owner.verification.requested",
        entity_type="verification_application",
        entity_id=application.application_id,
        actor=current_user,
        request=request,
        success=True,
        metadata={
            "applicant_type": "gym_owner",
            "applicant_id": current_user.user_id,
            "document_types": doc_types,
            "file_count": len(files),
        },
    )
    db.commit()

    return {
        "application_id": application.application_id,
        "status": application.status,
        "submitted_at": application.submitted_at,
    }


@router.get("/me/verification", response_model=List[GymOwnerVerificationStatusSchema])
def get_my_gym_owner_verification_status(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    if current_user.role != "gym_owner":
        raise HTTPException(status_code=403, detail="Only gym owners can access this")

    return crud_gym_owner.get_verification_requests(db, user_id=current_user.user_id)


@router.post("/me/verification/{application_id}/withdraw")
def withdraw_my_gym_owner_verification_request(
    application_id: str,
    payload: VerificationWithdrawRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    if current_user.role != "gym_owner":
        raise HTTPException(status_code=403, detail="Only gym owners can access this")

    application = (
        db.query(VerificationApplication)
        .filter(
            VerificationApplication.application_id == application_id,
            VerificationApplication.applicant_type == "gym_owner",
            VerificationApplication.applicant_id == current_user.user_id,
        )
        .first()
    )
    if not application:
        raise HTTPException(status_code=404, detail="Verification application not found")

    if application.status in {"approved", "rejected"}:
        raise HTTPException(status_code=400, detail=f"Cannot withdraw an application in status={application.status}")
    if application.status == "withdrawn":
        raise HTTPException(status_code=400, detail="Application already withdrawn")
    if application.status not in {"pending", "more_info_required"}:
        raise HTTPException(status_code=400, detail=f"Cannot withdraw an application in status={application.status}")

    application.status = "withdrawn"
    application.withdrawn_reason = payload.reason.strip()
    application.withdrawn_at = utc_now()
    application.withdrawn_by = current_user.user_id

    db.add(application)
    write_audit_log(
        db,
        category="crud",
        action="gym_owner.verification.withdrawn",
        entity_type="verification_application",
        entity_id=application.application_id,
        actor=current_user,
        request=request,
        success=True,
        metadata={
            "applicant_type": "gym_owner",
            "applicant_id": current_user.user_id,
            "withdraw_reason": payload.reason,
        },
    )
    db.commit()
    db.refresh(application)

    return {
        "application_id": application.application_id,
        "status": application.status,
        "withdrawn_at": application.withdrawn_at,
        "withdrawn_reason": application.withdrawn_reason,
    }




@router.patch("/{gym_id}")
def patch_gym(
    gym_id: str,
    data: GymUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    gym = get_gym_by_id(db, gym_id)
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")

    if current_user.role not in {"admin", "superadmin"}:
        if current_user.role != "gym_owner" or gym.owner_id != current_user.user_id:
            raise HTTPException(status_code=403, detail="Not authorized to modify this gym")

    updates = data.dict(exclude_unset=True)
    for key, value in updates.items():
        setattr(gym, key, value)
    db.add(gym)
    write_audit_log(
        db,
        category="crud",
        action="gym.updated",
        entity_type="gym",
        entity_id=gym_id,
        actor=current_user,
        request=request,
        success=True,
        metadata={"changed_fields": list(updates.keys())},
    )
    db.commit()
    db.refresh(gym)
    return gym

@router.delete("/{gym_id}")
def remove_gym(
    gym_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    # Hard delete is destructive: superadmin-only.
    if current_user.role != "superadmin":
        raise HTTPException(status_code=403, detail="Superadmin access required")

    gym = get_gym_by_id(db, gym_id)
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")

    db.delete(gym)
    write_audit_log(
        db,
        category="crud",
        action="gym.deleted",
        entity_type="gym",
        entity_id=gym_id,
        actor=current_user,
        request=request,
        success=True,
        metadata={},
    )
    db.commit()
    return {"message": "Gym deleted successfully"}


@router.get("/search", response_model=GymListResponse)
def search_gyms_endpoint(
    q: str = Query(..., min_length=1),
    skip: int = 0,
    limit: int = 10,
    db: Session = Depends(get_db)
):
    gyms, total = search_gyms(db, q, skip=skip, limit=limit)
    return GymListResponse(gyms=gyms, total=total)

@router.get("/", response_model=GymListResponse)
def list_gyms(
    skip: int = 0,
    limit: int = 10,
    status: str = "active",
    subscription_tier: str = None,
    equipment: str = None,
    facility: str = None,
    min_capacity: int = None,
    lat: float = None,
    lng: float = None,
    radius_km: float = None,
    db: Session = Depends(get_db)
):
    gyms, total = get_gyms(
        db,
        skip=skip,
        limit=limit,
        status=status,
        subscription_tier=subscription_tier,
        equipment=equipment,
        facility=facility,
        min_capacity=min_capacity,
        lat=lat,
        lng=lng,
        radius_km=radius_km
    )
    return GymListResponse(gyms=gyms, total=total)


@router.get("/{gym_id}", response_model=GymResponse)
def get_gym_endpoint(gym_id: str, db: Session = Depends(get_db)):
    gym = get_gym(db=db, gym_id=gym_id)
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")
    return gym


@router.post("/{gym_id}/leads", status_code=201)
def submit_gym_enquiry(
    gym_id: str,
    payload: GymLeadCreate,
    db: Session = Depends(get_db),
):
    gym = get_gym(db=db, gym_id=gym_id)
    if not gym or gym.status != "active":
        raise HTTPException(status_code=404, detail="Gym not found")

    lead = GymLead(
        gym_id=gym.gym_id,
        full_name=payload.full_name,
        email=str(payload.email) if payload.email else None,
        phone=payload.phone,
        message=payload.message,
        source="public_form",
    )
    db.add(lead)
    db.commit()
    return {"message": "Enquiry sent"}



@router.post("/{gym_id}/photos", response_model=GymPhotoResponse)
def upload_or_replace_gym_photo(
    gym_id: str,
    file: UploadFile = File(...),
    gym_photo_id: Optional[str] = None,  # for replace
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """
    Upload a new gym photo or replace an existing one.
    """
    # Only gym owners should upload
    if current_user.role != "gym_owner":
        raise HTTPException(status_code=403, detail="Only gym owners can upload photos")

    ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"]
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=400, detail="Invalid file type. Only JPEG, PNG, WebP allowed.")

    try:
        photo = add_or_replace_gym_photo(
            db=db,
            gym_id=gym_id,
            file=file.file,
            filename=file.filename,
            uploaded_by=current_user.user_id,
            gym_photo_id=gym_photo_id,
        )
        return photo
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to upload photo: {str(e)}")


@router.get("/{gym_id}/photos", response_model=List[GymPhotoResponse])
def get_gym_photos(
    gym_id: str,
    db: Session = Depends(get_db)
):
    return list_gym_photos(db, gym_id)


@router.delete("/photos/{gym_photo_id}", response_model=GymPhotoResponse)
def remove_gym_photo(
    gym_photo_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    photo = delete_gym_photo(db, gym_photo_id)
    if not photo:
        raise HTTPException(status_code=404, detail="Photo not found")
    return photo


# ---------------------------
# GYM DOCUMENTS
# ---------------------------

@router.post("/{gym_id}/documents", response_model=GymDocumentResponse)
def upload_or_replace_gym_document(
    gym_id: str,
    file: UploadFile = File(...),
    document_type: GymDocumentType = Query(...),
    gym_document_id: Optional[str] = None,  # for replace
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """
    Upload a new gym document or replace an existing one.
    """
    if current_user.role != "gym_owner":
        raise HTTPException(status_code=403, detail="Only gym owners can upload documents")
    
    ALLOWED_DOC_TYPES = ["application/pdf", "application/msword", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"]
    if file.content_type not in ALLOWED_DOC_TYPES:
        raise HTTPException(status_code=400, detail="Invalid document type. Only PDF/DOC/DOCX allowed.")
        


    try:
        document = add_or_replace_gym_document(
            db=db,
            gym_id=gym_id,
            file=file.file,
            filename=file.filename,
            document_type=document_type.value,
            uploaded_by=current_user.user_id,
            gym_document_id=gym_document_id
        )
        return document
    except Exception as e:
     raise HTTPException(status_code=500, detail=f"Failed to upload document: {str(e)}")



@router.get("/{gym_id}/documents", response_model=List[GymDocumentResponse])
def get_gym_documents(
    gym_id: str,
    db: Session = Depends(get_db)
):
    return list_gym_documents(db, gym_id)


@router.delete("/documents/{gym_document_id}", response_model=GymDocumentResponse)
def remove_gym_document(
    gym_document_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    doc = delete_gym_document(db, gym_document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.get("/{gym_id}/staff", response_model=GymStaffListResponse)
def get_gym_staff(
    gym_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    gym = get_gym_by_id(db, gym_id)
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")

    if current_user.role != "gym_owner" or gym.owner_id != current_user.user_id:
        raise HTTPException(status_code=403, detail="Not authorized")

    staff = list_gym_staff(db, gym_id)
    return {"staff": staff}



@router.post("/{gym_id}/staff", response_model=GymStaffRead)
def add_gym_staff(
    gym_id: str,
    payload: GymStaffCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    gym = get_gym_by_id(db, gym_id)
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")

    if current_user.role != "gym_owner" or gym.owner_id != current_user.user_id:
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        return add_staff_to_gym(
            db=db,
            gym_id=gym_id,
            user_id=payload.user_id,
            role=payload.role,
            assigned_classes=payload.assigned_classes,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{gym_id}/staff/{staff_id}")
def delete_gym_staff(
    gym_id: str,
    staff_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    gym = get_gym_by_id(db, gym_id)
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")

    if current_user.role != "gym_owner" or gym.owner_id != current_user.user_id:
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        remove_staff_from_gym(db, gym_id, staff_id)
        return {"detail": "Staff removed successfully"}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))





@router.post("/{gym_id}/qr", response_model=GymQRCodeOut)
def create_or_rotate_gym_qr(gym_id: str, db: Session = Depends(get_db), user=Depends(require_gym_owner)):
    """
    Generate a new QR code for the gym. Rotates old QR if exists.
    """
    qr = crud.create_gym_qr_code(db, gym_id)
    return GymQRCodeOut(
        qr_nonce=qr.qr_nonce,
        file_url=qr.file.storage_url if qr.file else None,
        is_active=qr.is_active,
        created_at=qr.created_at
    )

@router.get("/{gym_id}/qr", response_model=GymQRCodeOut)
def get_gym_qr(gym_id: str, db: Session = Depends(get_db)):
    """
    Retrieve active QR code for gym.
    """
    qr = crud.get_gym_qr_code(db, gym_id)
    if not qr:
        raise HTTPException(status_code=404, detail="QR code not found")
    return GymQRCodeOut(
        qr_nonce=qr.qr_nonce,
        file_url=qr.file.storage_url if qr.file else None,
        is_active=qr.is_active,
        created_at=qr.created_at
    )


@router.post("/{gym_id}/checkin", response_model=CheckinResponse)
def gym_checkin(
    gym_id: str,
    payload: CheckinRequest,
    db: Session = Depends(get_db),
    user = Depends(get_current_user),
):
    checkin = perform_checkin(
        db,
        user=user,
        gym_id=gym_id,
        qr_nonce=payload.qr_nonce,
        face_image_base64=payload.face_image_base64,
        client_lat=payload.client_lat,
        client_lng=payload.client_lng,
    )

    return CheckinResponse(
        checkin_id=checkin.checkin_id,
        status=checkin.status,
        face_score=checkin.face_score,
        rejected_reason=checkin.rejected_reason,
        created_at=checkin.created_at,
        confirmed_at=checkin.confirmed_at,
    )


@router.get("/{gym_id}/checkins", response_model=List[CheckinListResponse])
def list_gym_checkins(
    gym_id: str,
    db: Session = Depends(get_db),
    _owner=Depends(require_gym_owner),
):
    gym = get_gym_by_id(db, gym_id)
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")

    return get_gym_checkins(db, gym_id)


@router.post("/{gym_id}/favorite")
def favorite_gym(
    gym_id: str,
    db: Session = Depends(get_db),
    user = Depends(get_current_user),
):
    favorited = toggle_favorite_gym(db, user.user_id, gym_id)
    db.commit()

    return {"gym_id": gym_id, "favorited": favorited}



@router.post("/{gym_id}/announcements", response_model=AnnouncementResponse)
def create_gym_announcement(
    gym_id: str,
    payload: AnnouncementCreate,
    db: Session = Depends(get_db),
    user=Depends(require_gym_owner),
):
    announcement = Announcement(
        created_by=user.user_id,
        gym_id=gym_id,
        target_type="gym",
        title=payload.title,
        content=payload.content,
        audience=payload.audience,
        status=payload.status,
        publish_at=payload.publish_at,
        expires_at=payload.expires_at,
        is_important=payload.is_important,
    )

    announcement = create_announcement(db, announcement)

    return AnnouncementResponse(
        announcement_id=announcement.announcement_id,
        title=announcement.title,
        content=announcement.content,
        audience=announcement.audience,
        is_important=announcement.is_important,
        created_at=announcement.created_at,
        is_read=False,
    )

@router.get("/{gym_id}/announcements", response_model=list[AnnouncementResponse])
def list_gym_announcements(
    gym_id: str,
    db: Session = Depends(get_db),
    user = Depends(get_current_user),
):
    rows = list_published_announcements_for_gym(
        db,
        gym_id=gym_id,
        user_id=user.user_id
    )

    response = []
    for announcement, read_id in rows:
        response.append(
            AnnouncementResponse(
                announcement_id=announcement.announcement_id,
                title=announcement.title,
                content=announcement.content,
                audience=announcement.audience,
                is_important=announcement.is_important,
                created_at=announcement.created_at,
                is_read=read_id is not None,
            )
        )

    return response


@router.patch("/{gym_id}/announcements/{announcement_id}", response_model=AnnouncementResponse)
def update_gym_announcement(
    gym_id: str,
    announcement_id: str,
    payload: AnnouncementUpdateRequest,
    db: Session = Depends(get_db),
    user=Depends(require_gym_owner),
):
    announcement = db.query(Announcement).filter(
        Announcement.announcement_id == announcement_id,
        Announcement.gym_id == gym_id
    ).first()

    if not announcement:
        raise HTTPException(status_code=404, detail="Announcement not found")

    if announcement.status != "draft":
        raise HTTPException(status_code=400, detail="Only drafts can be updated")

    if user.user_id != announcement.created_by:
        raise HTTPException(status_code=403, detail="Permission denied")

    for field, value in payload.dict(exclude_unset=True).items():
        setattr(announcement, field, value)

    db.commit()
    db.refresh(announcement)
    return announcement


@router.post("/{gym_id}/announcements/{announcement_id}/publish", response_model=AnnouncementResponse)
def publish_gym_announcement(
    gym_id: str,
    announcement_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_gym_owner),
):
    announcement = (
        db.query(Announcement)
        .filter(
            Announcement.announcement_id == announcement_id,
            Announcement.gym_id == gym_id,
            Announcement.target_type == "gym",
        )
        .with_for_update(nowait=False)
        .first()
    )

    if not announcement:
        raise HTTPException(status_code=404, detail="Announcement not found")

    if announcement.created_by != user.user_id:
        raise HTTPException(status_code=403, detail="Permission denied")

    if announcement.status != "draft":
        raise HTTPException(status_code=400, detail="Only draft announcements can be published")

    announcement.status = "published"
    if not announcement.publish_at:
        announcement.publish_at = utc_now()

    db.add(announcement)
    write_audit_log(
        db,
        category="crud",
        action="gym_announcement.published",
        entity_type="announcement",
        entity_id=announcement.announcement_id,
        actor=user,
        request=request,
        success=True,
        payee_gym_id=gym_id,
        metadata={"audience": announcement.audience, "is_important": bool(announcement.is_important)},
    )
    db.commit()
    db.refresh(announcement)

    return AnnouncementResponse(
        announcement_id=announcement.announcement_id,
        title=announcement.title,
        content=announcement.content,
        audience=announcement.audience,
        is_important=announcement.is_important,
        created_at=announcement.created_at,
        is_read=False,
    )



# Receive payments endpoints
def _ensure_no_processing_payouts(db: Session, gym_id: str) -> None:
    processing = (
        db.query(Payout.payout_id)
        .filter(Payout.gym_id == gym_id, Payout.status == "processing")
        .first()
    )
    if processing:
        raise HTTPException(
            status_code=409,
            detail="Cannot modify receive-payments while a payout is processing",
        )


@router.get("/{gym_id}/receive-payments", response_model=GymReceivePaymentsOut)
def get_receive_payments(
    gym_id: str,
    db: Session = Depends(get_db),
    _user=Depends(require_gym_owner),
):
    gym = get_gym_by_id(db, gym_id)
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")
    return gym


@router.patch("/{gym_id}/receive-payments", response_model=GymReceivePaymentsOut)
def upsert_receive_payments(
    gym_id: str,
    payload: GymReceivePaymentsUpsert,
    request: Request,
    db: Session = Depends(get_db),
    _user=Depends(require_gym_owner),
):
    ensure_paystack_payouts_enabled()
    gym = get_gym_by_id(db, gym_id)
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")

    _ensure_no_processing_payouts(db, gym_id)

    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(status_code=400, detail="No fields provided")

    payout_method = data.get("payout_method", gym.payout_method)
    if payout_method not in (None, "bank", "momo"):
        raise HTTPException(status_code=400, detail="Invalid payout_method")

    if payout_method == "bank":
        required = ["payout_account_name", "payout_bank_code", "payout_account_number"]
        missing = [k for k in required if not (data.get(k) or getattr(gym, k, None))]
        if missing:
            raise HTTPException(status_code=400, detail=f"Missing bank fields: {', '.join(missing)}")
        gym.payout_momo_provider = None
        gym.payout_momo_number = None

    if payout_method == "momo":
        required = ["payout_momo_provider", "payout_momo_number"]
        missing = [k for k in required if not (data.get(k) or getattr(gym, k, None))]
        if missing:
            raise HTTPException(status_code=400, detail=f"Missing momo fields: {', '.join(missing)}")
        gym.payout_account_name = None
        gym.payout_bank_code = None
        gym.payout_account_number = None

    # Apply updates
    for k, v in data.items():
        setattr(gym, k, v)

    # Any change to receive-payments details invalidates recipient verification
    gym.paystack_recipient_code = None
    gym.payouts_enabled = False
    gym.payout_recipient_verified_at = None

    db.add(gym)
    write_audit_log(
        db,
        category="crud",
        action="gym.receive_payments.updated",
        entity_type="gym",
        entity_id=gym.gym_id,
        actor=_user,
        request=request,
        success=True,
        metadata={
            "changed_fields": list(data.keys()),
            "payout_method": getattr(gym, "payout_method", None),
            "payout_currency": getattr(gym, "payout_currency", None),
            "verification_invalidated": True,
        },
    )
    db.commit()
    db.refresh(gym)
    return gym


@router.post("/{gym_id}/receive-payments", response_model=GymReceivePaymentsOut)
def create_receive_payments(
    gym_id: str,
    payload: GymReceivePaymentsUpsert,
    request: Request,
    db: Session = Depends(get_db),
    _user=Depends(require_gym_owner),
):
    # POST is an alias for PATCH (first-time setup)
    return upsert_receive_payments(gym_id, payload, request, db, _user)


@router.delete("/{gym_id}/receive-payments", response_model=GymReceivePaymentsOut)
def delete_receive_payments(
    gym_id: str,
    request: Request,
    db: Session = Depends(get_db),
    _user=Depends(require_gym_owner),
):
    ensure_paystack_payouts_enabled()
    gym = get_gym_by_id(db, gym_id)
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")

    _ensure_no_processing_payouts(db, gym_id)

    # If we already created a recipient in Paystack, delete (deactivate) it there too
    deleted_on_provider = False
    if gym.paystack_recipient_code:
        paystack_service.delete_transfer_recipient(gym.paystack_recipient_code)
        deleted_on_provider = True

    gym.payout_method = None
    gym.payout_account_name = None
    gym.payout_bank_code = None
    gym.payout_account_number = None
    gym.payout_momo_provider = None
    gym.payout_momo_number = None

    gym.paystack_recipient_code = None
    gym.payouts_enabled = False
    gym.payout_recipient_verified_at = None

    db.add(gym)
    write_audit_log(
        db,
        category="crud",
        action="gym.receive_payments.deleted",
        entity_type="gym",
        entity_id=gym.gym_id,
        actor=_user,
        request=request,
        success=True,
        metadata={
            "verification_invalidated": True,
            "recipient_deleted_on_provider": deleted_on_provider,
        },
    )
    db.commit()
    db.refresh(gym)
    return gym


