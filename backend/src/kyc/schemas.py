from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel


class KycSubmitResponse(BaseModel):
    kyc_status: str
    kyc_method: str = "offline_xml"
    kyc_reference_hash: str
    redacted_label: str = "[Aadhaar Redacted]"
    extracted_name: Optional[str] = None
    signature_verified: bool
    verified_at: Optional[datetime] = None
    message: str


class DigiLockerStartResponse(BaseModel):
    authorization_url: str
    state: str
    mode: Literal["live", "mock"]
