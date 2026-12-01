from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


DietType = Literal["veg", "non_veg"]
CityType = Literal["dehradun", "chandigarh", "bangalore"]


class ListingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    batch_code: str
    donor_id: int
    donor_name: str
    target_ngo_id: Optional[int] = None
    city: str
    pincode: str
    locality: str
    lat: float
    lng: float
    food_name: str
    servings: int
    dietary_type: str
    photo_url: str
    exif_gps_verified: bool
    exif_summary: str
    hygiene_pledged: bool
    hygiene_declaration_version: Optional[str] = None
    hygiene_pledged_at: Optional[datetime] = None
    hygiene_pledge_ip_hash: Optional[str] = None
    expires_at: datetime
    status: str
    distance_km: Optional[float] = None
    claim_id: Optional[int] = None
    rated: bool = False
    demo_pin_hint: Optional[str] = None
    pickup_pin: Optional[str] = None
    created_at: datetime


class ClaimResponse(BaseModel):
    claim_id: int
    listing_id: int
    batch_code: str
    status: str
    pickup_pin: str
    claimed_at: datetime
    message: str


class VerifyPinRequest(BaseModel):
    pin: str = Field(min_length=4, max_length=4, pattern=r"^\d{4}$")


class VerifyPinResponse(BaseModel):
    listing_id: int
    batch_code: str
    claim_id: int
    donor_id: int
    donor_name: str
    status: str
    completed_at: datetime
    unlock_rating: bool = True
    message: str
