from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


RoleType = Literal["donor", "ngo", "restaurant", "admin"]
CityType = Literal["dehradun", "chandigarh", "bangalore"]
OtpPurposeType = Literal["register", "reset_password"]


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=20)
    role: Literal["donor", "ngo", "restaurant"] = "donor"
    city: CityType = "dehradun"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class DemoSwitchRequest(BaseModel):
    role: RoleType = "donor"
    city: CityType = "dehradun"


class OtpRequestPayload(BaseModel):
    purpose: OtpPurposeType
    identifier: str = Field(min_length=3, max_length=255)


class OtpRequestResponse(BaseModel):
    message: str
    expires_in_seconds: int
    dev_otp: Optional[str] = None


class OtpVerifyPayload(BaseModel):
    purpose: Literal["register"] = "register"
    identifier: str = Field(min_length=3, max_length=255)
    otp: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class PasswordResetPayload(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)
    otp: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    new_password: str = Field(min_length=6, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    phone: Optional[str] = None
    full_name: str
    role: str
    city: str
    is_verified: bool
    kyc_status: str
    trust_rating: Decimal
    strike_count: int
    is_suspended: bool


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class ReviewResponse(BaseModel):
    id: int
    ngo: str
    score: int
    comment: Optional[str] = None
    created_at: str


class ProfileSummaryResponse(BaseModel):
    user: UserResponse
    reviews: list[ReviewResponse]
