from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User
from src.auth.service import get_current_user, require_roles
from src.core.database import get_db
from src.core.ratelimit import limiter
from src.listings.schemas import (
    ClaimResponse,
    DietType,
    ListingResponse,
    VerifyPinRequest,
    VerifyPinResponse,
)
from src.listings.service import (
    claim_listing_atomic,
    create_food_listing,
    list_city_listings,
    verify_handover_pin,
)
from src.notifications.service import create_user_notification
from src.worker import enqueue_nearby_ngo_alerts

router = APIRouter(prefix="/api/listings", tags=["listings"])


@router.post("", response_model=ListingResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("15/minute")
async def create_listing(
    request: Request,
    food_name: str = Form(...),
    servings: int = Form(..., ge=1, le=500),
    dietary_type: DietType = Form("veg"),
    pincode: str = Form(...),
    city: Optional[str] = Form(None),
    lat: Optional[float] = Form(None),
    lng: Optional[float] = Form(None),
    locality: Optional[str] = Form(None),
    target_ngo_id: Optional[int] = Form(None),
    hygiene_pledged: bool = Form(False),
    expiry_minutes: int = Form(120),
    photo_object_key: Optional[str] = Form(None),
    sample_photo: bool = Form(False),
    auto_assign_pin: bool = Form(False),
    photo: Optional[UploadFile] = File(None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    photo_bytes = await photo.read() if photo is not None else None
    created = await create_food_listing(
        db,
        donor=user,
        food_name=food_name,
        servings=servings,
        dietary_type=dietary_type,
        pincode=pincode,
        city=city,
        lat=lat,
        lng=lng,
        locality=locality,
        target_ngo_id=target_ngo_id,
        hygiene_pledged=hygiene_pledged,
        expiry_minutes=expiry_minutes,
        photo_bytes=photo_bytes,
        photo_filename=photo.filename if photo else None,
        photo_object_key=photo_object_key,
        sample_photo=sample_photo,
        auto_assign_pin=auto_assign_pin,
        client_ip=request.client.host if request.client else "127.0.0.1",
    )
    await enqueue_nearby_ngo_alerts(created.id)
    return created


@router.get("", response_model=list[ListingResponse])
async def get_listings(
    city: str = Query("dehradun"),
    lat: Optional[float] = Query(None),
    lng: Optional[float] = Query(None),
    include_expired: bool = Query(False),
    db: AsyncSession = Depends(get_db),
):
    return await list_city_listings(
        db,
        city=city,
        lat=lat,
        lng=lng,
        include_expired=include_expired,
    )


@router.post("/{listing_id}/claim", response_model=ClaimResponse)
async def claim_listing(
    listing_id: int,
    ngo_user: User = Depends(require_roles("ngo", "admin")),
    db: AsyncSession = Depends(get_db),
):
    return await claim_listing_atomic(db, listing_id, ngo_user)


@router.post("/{listing_id}/verify-pin", response_model=VerifyPinResponse)
async def verify_pin(
    listing_id: int,
    payload: VerifyPinRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await verify_handover_pin(db, listing_id=listing_id, pin=payload.pin, actor=user)
    await create_user_notification(
        db,
        user_id=result.donor_id,
        notif_type="handover_completed",
        title=f"Handover verified ({result.batch_code})",
        body=f"4-digit PIN handover completed for {result.batch_code}. NGO rating unlocked.",
        entity_id=result.listing_id,
    )
    return result
