from datetime import datetime
from typing import Optional
from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base
from src.core.security import utc_now


class FoodListing(Base):
    __tablename__ = "food_listings"
    __table_args__ = (
        Index("ix_food_listings_city_status_expires_at", "city", "status", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    batch_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    donor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    target_ngo_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("partner_organizations.id", ondelete="SET NULL"), nullable=True
    )
    city: Mapped[str] = mapped_column(
        Enum("dehradun", "chandigarh", "bangalore", name="listing_city_enum"),
        nullable=False,
        index=True,
    )
    pincode: Mapped[str] = mapped_column(String(6), nullable=False)
    locality: Mapped[str] = mapped_column(String(120), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    food_name: Mapped[str] = mapped_column(String(180), nullable=False)
    servings: Mapped[int] = mapped_column(Integer, nullable=False)
    dietary_type: Mapped[str] = mapped_column(
        Enum("veg", "non_veg", name="dietary_type_enum"),
        nullable=False,
        default="veg",
    )
    photo_url: Mapped[str] = mapped_column(String(500), nullable=False)
    exif_gps_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    exif_summary: Mapped[str] = mapped_column(String(255), nullable=False, default="Photo uploaded")
    hygiene_pledged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    hygiene_declaration_version: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    hygiene_pledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    hygiene_pledge_ip_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        Enum("available", "claimed", "picked_up", "completed", "expired", name="listing_status_enum"),
        nullable=False,
        default="available",
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    listing_id: Mapped[int] = mapped_column(
        ForeignKey("food_listings.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    ngo_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    pickup_pin_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    claimed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
