from datetime import datetime
from typing import Optional
from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base
from src.core.security import utc_now


class ThaliDonation(Base):
    __tablename__ = "thali_donations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    donor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    ngo_id: Mapped[int] = mapped_column(ForeignKey("partner_organizations.id", ondelete="CASCADE"), nullable=False)
    city: Mapped[str] = mapped_column(
        Enum("dehradun", "chandigarh", "bangalore", name="donation_city_enum"),
        nullable=False,
        index=True,
    )
    amount_inr: Mapped[int] = mapped_column(Integer, nullable=False)
    thali_count: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        Enum("created", "paid", "failed", name="donation_status_enum"),
        nullable=False,
        default="paid",
        index=True,
    )
    razorpay_order_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, unique=True)
    razorpay_payment_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, unique=True)
    upi_ref_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, unique=True)
    receipt_code: Mapped[str] = mapped_column(String(24), nullable=False, unique=True)
    receipt_number: Mapped[Optional[str]] = mapped_column(String(40), nullable=True, unique=True)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class WebhookEvent(Base):
    __tablename__ = "webhook_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    event_id: Mapped[str] = mapped_column(String(120), nullable=False, unique=True, index=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
