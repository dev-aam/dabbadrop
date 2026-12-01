from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class RateOrReportRequest(BaseModel):
    claim_id: Optional[int] = None
    listing_id: Optional[int] = None
    target_user_id: Optional[int] = None
    stars: Optional[int] = Field(default=None, ge=1, le=5)
    is_abuse_report: bool = False
    reason: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = Field(default=None, max_length=1000)


class RateOrReportResponse(BaseModel):
    id: int
    is_abuse_report: bool
    resolution: str
    target_user_id: int
    new_trust_rating: float
    message: str


class AdminPartnerItem(BaseModel):
    id: int
    partner_type: str
    name: str
    city: str
    pincode: str
    badges: list[str]
    certificate_object_key: Optional[str] = None
    approval_status: str
    created_at: datetime


class AdminReportItem(BaseModel):
    id: int
    target_user_id: int
    target_name: str
    target_strikes: int
    target_suspended: bool
    city: str
    reason: str
    description: str
    resolution: str
    created_at: datetime


class AuditLogItem(BaseModel):
    id: int
    action: str
    entity_type: str
    entity_id: str
    message: str
    created_at: datetime


class AdminModerationQueueResponse(BaseModel):
    pending_partners: list[AdminPartnerItem]
    open_reports: list[AdminReportItem]
    audit_logs: list[AuditLogItem]


class AdminModerationActionRequest(BaseModel):
    entity_type: Literal["partner", "kyc", "report"]
    action: Literal["approve", "reject", "dismiss", "strike_issued", "suspended"]


class AdminModerationActionResponse(BaseModel):
    entity_type: str
    entity_id: int
    action: str
    target_strike_count: Optional[int] = None
    target_is_suspended: Optional[bool] = None
    message: str


class CityMetricItem(BaseModel):
    city: str
    name: str
    meals_today: int
    active_ngos: int
    avg_pickup_minutes: int


class AnalyticsResponse(BaseModel):
    cities: dict[str, CityMetricItem]
    thalis_total: int
    admin_pending_count: int
