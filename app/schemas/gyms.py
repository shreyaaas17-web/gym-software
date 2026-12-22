from fastapi import UploadFile
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from typing import Optional, List, Dict
from uuid import UUID
from enum import Enum  
from datetime import datetime
from typing import Literal
from pydantic import field_validator


class GymBase(BaseModel):
    name: str
    address: str
    description: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]
    contact_email: Optional[EmailStr]
    contact_phone: Optional[str]
    equipment: Optional[List[str]] = []
    facilities: Optional[List[str]] = []
    capacity: Optional[int]
    opening_hours: Optional[Dict[str, str]] = {}

class GymCreate(GymBase):
    pass

class GymResponse(BaseModel):
    gym_id: str
    owner_id: str

    name: str
    description: Optional[str]
    address: str

    latitude: Optional[float]
    longitude: Optional[float]

    contact_email: Optional[EmailStr]
    contact_phone: Optional[str]

    equipment: List[str] = []
    facilities: List[str] = []
    opening_hours: Dict[str, str] = {}
    capacity: Optional[int]

    status: str
    subscription_tier: str

    average_rating: float
    total_ratings: int

    model_config = ConfigDict(from_attributes=True)

class GymListResponse(BaseModel):
    gyms: List[GymResponse]
    total: int

    model_config = ConfigDict(from_attributes=True)

class GymUpdate(BaseModel):
    name: Optional[str]
    address: Optional[str]
    description: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]
    contact_email: Optional[EmailStr]
    contact_phone: Optional[str]
    equipment: Optional[List[str]]
    facilities: Optional[List[str]]
    capacity: Optional[int]
    opening_hours: Optional[Dict[str, str]] 

class GymPhotoCreate(BaseModel):
    is_primary: bool = False  # we still accept this

class GymDocumentType(str, Enum):
    business_license = "business_license"
    tax_id = "tax_id"
    proof_of_ownership = "proof_of_ownership"
    other = "other"

class GymDocumentCreate(BaseModel):
    document_type: GymDocumentType

class FileResponse(BaseModel):
    file_id: str
    original_filename: str
    extension: str
    mime_type: str
    storage_url: str
    storage_key: str
    file_type: str
    purpose: str

    model_config = ConfigDict(from_attributes=True)

class GymPhotoResponse(BaseModel):
    gym_photo_id: str
    gym_id: str
    is_primary: bool
    display_order: int
    file: FileResponse

    model_config = ConfigDict(from_attributes=True)

class GymDocumentResponse(BaseModel):
    gym_document_id: str
    gym_id: str
    document_type: str
    file: FileResponse

    model_config = ConfigDict(from_attributes=True)



class GymStaffStatus(str, Enum):
    active = "active"
    inactive = "inactive"
    suspended = "suspended"


class GymStaffCreate(BaseModel):
    user_id: str = Field(min_length=1, max_length=128)
    role: str = Field(min_length=1, max_length=80)
    assigned_classes: Optional[str] = Field(default=None, max_length=500)


class GymStaffRead(BaseModel):
    staff_id: str
    gym_id: str
    user_id: str
    role: str
    assigned_classes: Optional[str]
    status: GymStaffStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class GymStaffListResponse(BaseModel):
    staff: List[GymStaffRead]



class GymQRCodeOut(BaseModel):
    qr_nonce: str
    file_url: str
    is_active: bool
    created_at: datetime

    model_config = {
        "from_attributes": True
    }


class GymReceivePaymentsOut(BaseModel):
    payout_method: str | None
    payout_currency: str

    paystack_recipient_code: str | None

    payout_account_name: str | None
    payout_bank_code: str | None
    payout_account_number: str | None

    payout_momo_provider: str | None
    payout_momo_number: str | None

    payouts_enabled: bool
    payout_recipient_verified_at: datetime | None

    model_config = {"from_attributes": True}


class GymReceivePaymentsUpsert(BaseModel):
    payout_method: Literal["bank", "momo"] | None = None
    payout_currency: str | None = None

    payout_account_name: str | None = None
    payout_bank_code: str | None = None
    payout_account_number: str | None = None

    payout_momo_provider: str | None = None
    payout_momo_number: str | None = None

    @field_validator("payout_currency")
    @classmethod
    def _normalize_currency(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip().upper()
        return v or None


class GymOwnerVerificationStatusSchema(BaseModel):
    application_id: str
    status: str
    submitted_at: datetime
    reviewed_at: Optional[datetime]
    rejection_reason: Optional[str]
    withdrawn_at: Optional[datetime] = None
    withdrawn_reason: Optional[str] = None

    model_config = {"from_attributes": True}


