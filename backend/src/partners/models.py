from datetime import datetime
from typing import Optional
from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base
from src.core.security import utc_now


class PartnerOrganization(Base):
    __tablename__ = "partner_organizations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    partner_type: Mapped[str] = mapped_column(
        Enum("ngo", "restaurant", name="partner_type_enum"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    locality: Mapped[str] = mapped_column(String(120), nullable=False)
    capacity_label: Mapped[str] = mapped_column(String(80), nullable=False, default="Open for 50 meals")
    city: Mapped[str] = mapped_column(
        Enum("dehradun", "chandigarh", "bangalore", name="partner_city_enum"),
        nullable=False,
        index=True,
    )
    pincode: Mapped[str] = mapped_column(String(6), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    darpan_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    trust_reg_no: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    fssai_license: Mapped[Optional[str]] = mapped_column(String(14), nullable=True)
    gstin: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    fssai_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    gstin_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verification_provider: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    verified_entity_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    premise_photo_url: Mapped[str] = mapped_column(String(500), nullable=False)
    certificate_object_key: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    ekyc_reference_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    hygiene_pledged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    approval_status: Mapped[str] = mapped_column(
        Enum("pending", "approved", "rejected", name="approval_status_enum"),
        nullable=False,
        default="pending",
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
