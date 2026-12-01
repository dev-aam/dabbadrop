from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict


ConsentPurposeType = Literal[
    "account_profile",
    "kyc_verification",
    "location_matching",
    "proximity_alerts",
]


class DpdpNoticeItem(BaseModel):
    purpose: ConsentPurposeType
    data_items: list[str]
    description: str


class DpdpNoticeResponse(BaseModel):
    policy_version: str
    statute: str
    data_fiduciary: str
    grievance_officer_email: str
    dpb_complaint_note: str
    items: list[DpdpNoticeItem]


class ConsentActionRequest(BaseModel):
    purpose: ConsentPurposeType


class ConsentRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    purpose: str
    policy_version: str
    granted_at: datetime
    withdrawn_at: Optional[datetime] = None


class DataExportResponse(BaseModel):
    exported_at: datetime
    policy_version: str
    profile: dict[str, Any]
    consents: list[ConsentRecordResponse]
    kyc_records: list[dict[str, Any]]
    listings: list[dict[str, Any]]
    donations: list[dict[str, Any]]


class EraseAccountResponse(BaseModel):
    status: str
    anonymized_user_id: int
    audit_logs_retained: bool = True
    message: str
