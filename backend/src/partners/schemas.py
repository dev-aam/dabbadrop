from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


PartnerType = Literal["ngo", "restaurant"]
CityType = Literal["dehradun", "chandigarh", "bangalore"]


class PartnerOnboardRequest(BaseModel):
    partner_type: PartnerType
    name: str = Field(min_length=2, max_length=180)
    city: CityType
    pincode: str = Field(min_length=6, max_length=6)
    locality: Optional[str] = Field(default=None, max_length=120)
    capacity_label: Optional[str] = Field(default=None, max_length=80)
    lat: Optional[float] = None
    lng: Optional[float] = None
    darpan_id: Optional[str] = Field(default=None, max_length=64)
    trust_reg_no: Optional[str] = Field(default=None, max_length=64)
    fssai_license: Optional[str] = Field(default=None, max_length=14)
    gstin: Optional[str] = Field(default=None, max_length=20)
    hygiene_pledged: bool = True
    ekyc_completed: bool = True
    premise_photo_url: Optional[str] = None
    certificate_object_key: Optional[str] = None


class PartnerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_user_id: int
    partner_type: str
    name: str
    locality: str
    capacity_label: str
    city: str
    pincode: str
    lat: float
    lng: float
    darpan_id: Optional[str] = None
    trust_reg_no: Optional[str] = None
    fssai_license: Optional[str] = None
    gstin: Optional[str] = None
    fssai_verified: bool = False
    gstin_verified: bool = False
    verification_provider: Optional[str] = None
    verified_entity_name: Optional[str] = None
    verified_at: Optional[datetime] = None
    premise_photo_url: str
    certificate_object_key: Optional[str] = None
    approval_status: str
    created_at: datetime


class FssaiVerifyRequest(BaseModel):
    fssai_license: str = Field(min_length=1, max_length=20)


class FssaiVerifyResponse(BaseModel):
    valid: bool
    fssai_license: str
    provider: str
    entity_name: Optional[str] = None
    cached: bool = False
    message: str


class GstinVerifyRequest(BaseModel):
    gstin: str = Field(min_length=15, max_length=15)
    city: Optional[CityType] = None


class GstinVerifyResponse(BaseModel):
    valid: bool
    gstin: str
    provider: str
    entity_name: Optional[str] = None
    cached: bool = False
    message: str


class PartnerDocumentUrlResponse(BaseModel):
    partner_id: int
    object_key: str
    signed_url: str
    expires_in_seconds: int = 300
