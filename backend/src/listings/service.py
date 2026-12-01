import io
import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, status
from PIL import ExifTags, Image
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User
from src.core.config import settings
from src.core.database import is_sqlite_session
from src.core.geofence import CITIES, haversine_km, verify_serviceable_location
from src.core.security import hash_secret, sha256_hex, utc_now, verify_secret
from src.core.storage import media_storage
from src.listings.models import Claim, FoodListing
from src.listings.schemas import ClaimResponse, ListingResponse, VerifyPinResponse
from src.moderation.models import RatingAndReport
from src.moderation.service import record_audit_log
from src.partners.models import PartnerOrganization


def _dms_to_decimal(dms, ref: str) -> float:
    def _to_float(val) -> float:
        if hasattr(val, "numerator") and hasattr(val, "denominator"):
            return float(val.numerator) / float(val.denominator or 1)
        if isinstance(val, tuple) and len(val) == 2:
            return float(val[0]) / float(val[1] or 1)
        return float(val)

    deg = _to_float(dms[0])
    minutes = _to_float(dms[1])
    seconds = _to_float(dms[2])
    decimal = deg + (minutes / 60.0) + (seconds / 3600.0)
    if ref in ("S", "W"):
        decimal = -decimal
    return decimal


def inspect_food_photo_exif(
    image_bytes: bytes,
    pickup_lat: float,
    pickup_lng: float,
    city_name: str,
) -> tuple[bool, str]:
    """
    Parse EXIF metadata via Pillow:
      - Rejects images with EXIF timestamp older than 2 hours.
      - Sets exif_gps_verified=True if embedded GPS is within 500m of pickup address.
    """
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(image_bytes)) as img:
            exif = img.getexif()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid food evidence image file",
        ) from exc

    now = utc_now()
    dt_str = exif.get(36867) or exif.get(306)  # DateTimeOriginal or DateTime
    if dt_str:
        try:
            parsed_dt = datetime.strptime(str(dt_str), "%Y:%m:%d %H:%M:%S").replace(tzinfo=timezone.utc)
            age_seconds = abs((now - parsed_dt).total_seconds())
            if age_seconds > 7200:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Food photo EXIF timestamp is older than 2 hours. Please capture a fresh photo.",
                )
        except ValueError:
            pass

    gps_verified = False
    summary = f"Photo verified • {city_name}"
    gps_ifd = exif.get_ifd(34853) if hasattr(exif, "get_ifd") else None
    if gps_ifd and 2 in gps_ifd and 4 in gps_ifd:
        try:
            lat_ref = gps_ifd.get(1, "N")
            lng_ref = gps_ifd.get(3, "E")
            if isinstance(lat_ref, bytes):
                lat_ref = lat_ref.decode(errors="ignore")
            if isinstance(lng_ref, bytes):
                lng_ref = lng_ref.decode(errors="ignore")
            photo_lat = _dms_to_decimal(gps_ifd[2], lat_ref)
            photo_lng = _dms_to_decimal(gps_ifd[4], lng_ref)
            dist_meters = haversine_km(photo_lat, photo_lng, pickup_lat, pickup_lng) * 1000.0
            if dist_meters <= 500.0:
                gps_verified = True
                summary = f"EXIF Timestamp & GPS Verified ({int(dist_meters)}m from pickup)"
            else:
                summary = f"Photo EXIF GPS was {int(dist_meters)}m away (>500m threshold)"
        except Exception:
            gps_verified = False
    elif dt_str:
        summary = f"EXIF Timestamp verified (<2h) • {city_name}"

    return gps_verified, summary


async def expire_stale_listings(db: AsyncSession) -> int:
    now = utc_now()
    result = await db.execute(
        update(FoodListing)
        .where(FoodListing.status == "available", FoodListing.expires_at <= now)
        .values(status="expired")
    )
    if result.rowcount:
        await db.commit()
    return int(result.rowcount or 0)


async def create_food_listing(
    db: AsyncSession,
    *,
    donor: User,
    food_name: str,
    servings: int,
    dietary_type: str,
    pincode: str,
    city: Optional[str],
    lat: Optional[float],
    lng: Optional[float],
    locality: Optional[str],
    target_ngo_id: Optional[int],
    hygiene_pledged: bool,
    expiry_minutes: int,
    photo_bytes: Optional[bytes],
    photo_filename: Optional[str],
    photo_object_key: Optional[str] = None,
    sample_photo: bool = False,
    auto_assign_pin: bool = False,
    client_ip: str = "127.0.0.1",
) -> ListingResponse:
    if donor.role not in ("donor", "restaurant", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only donors or restaurants can post food")
    if donor.is_suspended:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Suspended users cannot post listings")
    if not hygiene_pledged:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Hygiene safety pledge must be checked")

    if donor.kyc_status != "verified" and servings > 15:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Unverified donors are limited to 15 servings per drop. Verify KYC to unlock unlimited drops.",
        )

    resolved_city, resolved_lat, resolved_lng = verify_serviceable_location(
        pincode=pincode,
        city=city,
        lat=lat,
        lng=lng,
    )
    city_cfg = CITIES[resolved_city]

    target_ngo: Optional[PartnerOrganization] = None
    if target_ngo_id is not None:
        target_ngo = await db.get(PartnerOrganization, target_ngo_id)
        if not target_ngo or target_ngo.partner_type != "ngo" or target_ngo.approval_status != "approved":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target approved NGO not found")
        if lat is None and lng is None:
            resolved_lat = target_ngo.lat
            resolved_lng = target_ngo.lng

    if photo_bytes is None and photo_object_key:
        photo_bytes = media_storage.get_bytes(photo_object_key)

    if photo_bytes is not None:
        if len(photo_bytes) > settings.MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"Food evidence photo exceeds {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit",
            )
        gps_verified, exif_summary = inspect_food_photo_exif(
            photo_bytes, resolved_lat, resolved_lng, city_cfg.name
        )
        # Strip unsafe payloads & compress before final storage
        _, photo_url = media_storage.store_sanitized_image("listings", photo_bytes)
    elif sample_photo:
        gps_verified = True
        exif_summary = f"Captured just now • GPS matched: {city_cfg.name}"
        photo_url = f"/sample/food-{resolved_city}.jpg"
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Mandatory food photo evidence is required")

    batch_code = f"DD-{random.randint(600, 999)}"
    while await db.scalar(select(FoodListing.id).where(FoodListing.batch_code == batch_code)):
        batch_code = f"DD-{random.randint(1000, 9999)}"

    resolved_locality = (
        locality.strip()
        if locality
        else (f"{target_ngo.locality}, {city_cfg.name}" if target_ngo else f"Pin {pincode}, {city_cfg.name}")
    )

    now = utc_now()
    listing = FoodListing(
        batch_code=batch_code,
        donor_id=donor.id,
        target_ngo_id=target_ngo.id if target_ngo else None,
        city=resolved_city,
        pincode=pincode.strip(),
        locality=resolved_locality,
        lat=resolved_lat,
        lng=resolved_lng,
        food_name=food_name.strip(),
        servings=servings,
        dietary_type=dietary_type,
        photo_url=photo_url,
        exif_gps_verified=gps_verified,
        exif_summary=exif_summary,
        hygiene_pledged=hygiene_pledged,
        hygiene_declaration_version=settings.FSSAI_HYGIENE_VERSION,
        hygiene_pledged_at=now,
        hygiene_pledge_ip_hash=sha256_hex(f"{settings.JWT_SECRET_KEY}:{client_ip}"),
        expires_at=now + timedelta(minutes=max(15, min(expiry_minutes, 360))),
        status="available",
    )
    db.add(listing)
    await db.flush()

    generated_pin: Optional[str] = None
    claim_id: Optional[int] = None
    if auto_assign_pin and target_ngo is not None:
        generated_pin = f"{random.randint(1000, 9999)}"
        claim = Claim(
            listing_id=listing.id,
            ngo_id=target_ngo.owner_user_id,
            pickup_pin_hash=hash_secret(generated_pin),
            claimed_at=now,
        )
        listing.status = "claimed"
        db.add(claim)
        await db.flush()
        claim_id = claim.id

    await record_audit_log(
        db,
        actor_id=donor.id,
        action="listing_created",
        entity_type="food_listing",
        entity_id=listing.id,
        message=f"{donor.full_name} posted {servings} servings ({listing.food_name}) in {city_cfg.name}.",
    )
    await db.commit()
    await db.refresh(listing)

    return ListingResponse(
        id=listing.id,
        batch_code=listing.batch_code,
        donor_id=listing.donor_id,
        donor_name=donor.full_name,
        target_ngo_id=listing.target_ngo_id,
        city=listing.city,
        pincode=listing.pincode,
        locality=listing.locality,
        lat=listing.lat,
        lng=listing.lng,
        food_name=listing.food_name,
        servings=listing.servings,
        dietary_type=listing.dietary_type,
        photo_url=listing.photo_url,
        exif_gps_verified=listing.exif_gps_verified,
        exif_summary=listing.exif_summary,
        hygiene_pledged=listing.hygiene_pledged,
        hygiene_declaration_version=listing.hygiene_declaration_version,
        hygiene_pledged_at=listing.hygiene_pledged_at,
        hygiene_pledge_ip_hash=listing.hygiene_pledge_ip_hash,
        expires_at=listing.expires_at,
        status=listing.status,
        claim_id=claim_id,
        rated=False,
        pickup_pin=generated_pin,
        created_at=listing.created_at,
    )


async def list_city_listings(
    db: AsyncSession,
    *,
    city: str,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    include_expired: bool = False,
) -> list[ListingResponse]:
    normalized = city.strip().lower()
    if normalized not in CITIES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="DabbaDrop is currently live only in Dehradun, Chandigarh & Bangalore",
        )

    # Read-time guard: auto-expire stale unpicked batches
    await expire_stale_listings(db)

    stmt = (
        select(FoodListing, User.full_name, Claim.id)
        .join(User, User.id == FoodListing.donor_id)
        .outerjoin(Claim, Claim.listing_id == FoodListing.id)
        .where(FoodListing.city == normalized)
    )
    if not include_expired:
        stmt = stmt.where(FoodListing.status != "expired")
    # Hide synthetic seeded historical rows (batch_code ending 99) from active rescue feed
    stmt = stmt.where(~FoodListing.batch_code.in_(["DD-499", "CH-199", "BL-799"]))

    rows = (await db.execute(stmt.order_by(FoodListing.expires_at.asc(), FoodListing.id.desc()))).all()

    claim_ids = [claim_id for _, _, claim_id in rows if claim_id is not None]
    rated_claims: set[int] = set()
    if claim_ids:
        rated_rows = (
            await db.scalars(
                select(RatingAndReport.claim_id).where(
                    RatingAndReport.claim_id.in_(claim_ids),
                    RatingAndReport.is_abuse_report.is_(False),
                )
            )
        ).all()
        rated_claims = {cid for cid in rated_rows if cid is not None}

    items: list[ListingResponse] = []
    for listing, donor_name, claim_id in rows:
        dist = round(haversine_km(lat, lng, listing.lat, listing.lng), 2) if (lat is not None and lng is not None) else None
        demo_hint = "4829" if listing.batch_code in ("DD-501", "CH-201", "BL-801") and listing.status == "claimed" else None
        items.append(
            ListingResponse(
                id=listing.id,
                batch_code=listing.batch_code,
                donor_id=listing.donor_id,
                donor_name=donor_name,
                target_ngo_id=listing.target_ngo_id,
                city=listing.city,
                pincode=listing.pincode,
                locality=listing.locality,
                lat=listing.lat,
                lng=listing.lng,
                food_name=listing.food_name,
                servings=listing.servings,
                dietary_type=listing.dietary_type,
                photo_url=listing.photo_url,
                exif_gps_verified=listing.exif_gps_verified,
                exif_summary=listing.exif_summary,
                hygiene_pledged=listing.hygiene_pledged,
                hygiene_declaration_version=listing.hygiene_declaration_version,
                hygiene_pledged_at=listing.hygiene_pledged_at,
                hygiene_pledge_ip_hash=listing.hygiene_pledge_ip_hash,
                expires_at=listing.expires_at,
                status=listing.status,
                distance_km=dist,
                claim_id=claim_id,
                rated=claim_id in rated_claims if claim_id else False,
                demo_pin_hint=demo_hint,
                created_at=listing.created_at,
            )
        )

    if lat is not None and lng is not None:
        items.sort(key=lambda x: (0 if x.status == "available" else 1, x.expires_at, x.distance_km or 0.0))

    return items


async def claim_listing_atomic(db: AsyncSession, listing_id: int, ngo_user: User) -> ClaimResponse:
    if ngo_user.role not in ("ngo", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only verified NGOs can claim surplus food")
    if ngo_user.kyc_status != "verified" and ngo_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="NGO must be KYC-verified to claim batches")

    if db.in_transaction():
        await db.commit()

    sqlite_mode = is_sqlite_session(db)
    try:
        if sqlite_mode:
            await db.execute(text("BEGIN IMMEDIATE"))
            stmt = select(FoodListing).where(FoodListing.id == listing_id)
        else:
            stmt = select(FoodListing).where(FoodListing.id == listing_id).with_for_update()

        listing = await db.scalar(stmt)
        if not listing:
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food listing not found")

        now = utc_now()
        exp = listing.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)

        if exp <= now:
            listing.status = "expired"
            await db.commit()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Food listing has expired")

        if listing.status != "available":
            current_status = listing.status
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Food listing is already {current_status}",
            )

        pin = f"{random.randint(1000, 9999)}"
        claim = Claim(
            listing_id=listing.id,
            ngo_id=ngo_user.id,
            pickup_pin_hash=hash_secret(pin),
            claimed_at=now,
        )
        listing.status = "claimed"
        db.add(claim)
        await db.flush()

        await record_audit_log(
            db,
            actor_id=ngo_user.id,
            action="listing_claimed",
            entity_type="food_listing",
            entity_id=listing.id,
            message=f"Batch {listing.batch_code} claimed in {CITIES[listing.city].name} by {ngo_user.full_name}.",
        )
        await db.commit()
        await db.refresh(claim)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Listing already claimed") from exc

    return ClaimResponse(
        claim_id=claim.id,
        listing_id=listing.id,
        batch_code=listing.batch_code,
        status=listing.status,
        pickup_pin=pin,
        claimed_at=claim.claimed_at,
        message=f"Batch {listing.batch_code} claimed! Handover PIN: {pin}.",
    )


async def verify_handover_pin(
    db: AsyncSession,
    *,
    listing_id: int,
    pin: str,
    actor: User,
) -> VerifyPinResponse:
    listing = await db.get(FoodListing, listing_id)
    if not listing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food listing not found")

    if actor.role != "admin" and listing.donor_id != actor.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the listing donor can verify handover PIN")

    if listing.status not in ("claimed", "picked_up"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot verify PIN when listing status is '{listing.status}'",
        )

    claim = await db.scalar(select(Claim).where(Claim.listing_id == listing.id))
    if not claim:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim record not found")

    if not verify_secret(pin.strip(), claim.pickup_pin_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Incorrect 4-digit Pickup PIN")

    now = utc_now()
    listing.status = "completed"
    claim.completed_at = now
    donor = await db.get(User, listing.donor_id)

    await record_audit_log(
        db,
        actor_id=actor.id,
        action="handover_completed",
        entity_type="food_listing",
        entity_id=listing.id,
        message=f"Handover PIN verified for {listing.batch_code} ({listing.servings} meals in {CITIES[listing.city].name}).",
    )
    await db.commit()

    return VerifyPinResponse(
        listing_id=listing.id,
        batch_code=listing.batch_code,
        claim_id=claim.id,
        donor_id=listing.donor_id,
        donor_name=donor.full_name if donor else "Donor",
        status=listing.status,
        completed_at=now,
        message=f"Handover completed for {listing.batch_code}! Rating unlocked.",
    )
