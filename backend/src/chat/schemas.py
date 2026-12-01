from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class CreateThreadRequest(BaseModel):
    ngo_org_id: int
    listing_id: Optional[int] = None


class ThreadResponse(BaseModel):
    id: int
    donor_id: int
    donor_name: str
    ngo_org_id: int
    ngo_name: str
    ngo_locality: str
    listing_id: Optional[int] = None
    city: str
    unread_count: int = 0
    last_message_at: datetime
    created_at: datetime


class MessageResponse(BaseModel):
    id: int
    thread_id: int
    sender_id: int
    sender_name: str
    sender_role: str
    body: str
    is_read: bool
    created_at: datetime


class SendMessageRequest(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
