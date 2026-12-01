from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


CityType = Literal["dehradun", "chandigarh", "bangalore"]


class ThaliDonationRequest(BaseModel):
    donor_name: str = Field(default="Aarav Rawat", min_length=1, max_length=120)
    ngo_id: int
    city: CityType
    amount_inr: int = Field(ge=50, le=100000)
    upi_ref_id: Optional[str] = Field(default=None, max_length=64)


class CreateOrderRequest(BaseModel):
    donor_name: str = Field(default="Aarav Rawat", min_length=1, max_length=120)
    ngo_id: int
    city: CityType
    amount_inr: int = Field(ge=50, le=100000)


class CreateOrderResponse(BaseModel):
    order_id: str
    amount_paise: int
    currency: str = "INR"
    key_id: str
    mode: Literal["live", "mock"]
    receipt_code: str
    ngo_name: str
    city_name: str


class DonationStatusResponse(BaseModel):
    order_id: str
    status: str
    receipt_code: str
    receipt_number: Optional[str] = None
    donor_name: str
    ngo_id: int
    ngo_name: str
    city: str
    city_name: str
    amount_inr: int
    thali_count: int
    upi_ref_id: Optional[str] = None
    thalis_total: int
    paid_at: Optional[datetime] = None


class ThaliReceiptResponse(BaseModel):
    id: int
    receipt_code: str
    receipt_number: Optional[str] = None
    status: str = "paid"
    donor_name: str
    ngo_id: int
    ngo_name: str
    city: str
    city_name: str
    amount_inr: int
    thali_count: int
    upi_ref_id: Optional[str] = None
    thalis_total: int
    created_at: datetime
