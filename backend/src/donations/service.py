import hashlib
import hmac
import json
import random
import uuid

import httpx
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.geofence import CITIES
from src.core.security import utc_now
from src.donations.models import ThaliDonation, WebhookEvent
from src.donations.schemas import (
    CreateOrderRequest,
    CreateOrderResponse,
    DonationStatusResponse,
    ThaliDonationRequest,
    ThaliReceiptResponse,
)
from src.moderation.service import record_audit_log
from src.notifications.service import create_user_notification
from src.partners.models import PartnerOrganization


async def _generate_receipt_code(db: AsyncSession) -> str:
    code = f"DD-{random.randint(1000, 9999)}"
    while await db.scalar(select(ThaliDonation.id).where(ThaliDonation.receipt_code == code)):
        code = f"DD-{random.randint(1000, 9999)}"
    return code


async def _paid_thalis_total(db: AsyncSession) -> int:
    total = await db.scalar(
        select(func.coalesce(func.sum(ThaliDonation.thali_count), 0)).where(ThaliDonation.status == "paid")
    )
    return int(total or 0)


async def create_razorpay_order(db: AsyncSession, payload: CreateOrderRequest) -> CreateOrderResponse:
    ngo = await db.get(PartnerOrganization, payload.ngo_id)
    if (
        not ngo
        or ngo.partner_type != "ngo"
        or ngo.approval_status != "approved"
        or ngo.city != payload.city
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Verified recipient NGO not found in selected city",
        )

    amount_paise = payload.amount_inr * 100
    thali_count = max(1, payload.amount_inr // 50)
    receipt_code = await _generate_receipt_code(db)
    city_name = CITIES[ngo.city].name

    if settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://api.razorpay.com/v1/orders",
                auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET),
                json={
                    "amount": amount_paise,
                    "currency": "INR",
                    "receipt": receipt_code,
                    "notes": {"ngo_id": str(ngo.id), "city": ngo.city},
                },
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to create Razorpay order",
            )
        order_id = resp.json()["id"]
        key_id = settings.RAZORPAY_KEY_ID
        mode = "live"
    else:
        if settings.is_production:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Razorpay credentials are not configured",
            )
        order_id = f"order_mock_{uuid.uuid4().hex[:12]}"
        key_id = "rzp_test_dabbadrop_mock"
        mode = "mock"

    donation = ThaliDonation(
        donor_name=payload.donor_name.strip() or "Supporter",
        ngo_id=ngo.id,
        city=ngo.city,
        amount_inr=payload.amount_inr,
        thali_count=thali_count,
        status="created",
        razorpay_order_id=order_id,
        receipt_code=receipt_code,
    )
    db.add(donation)
    await db.commit()

    return CreateOrderResponse(
        order_id=order_id,
        amount_paise=amount_paise,
        currency="INR",
        key_id=key_id,
        mode=mode,
        receipt_code=receipt_code,
        ngo_name=ngo.name,
        city_name=city_name,
    )


async def process_razorpay_webhook(
    db: AsyncSession,
    *,
    raw_body: bytes,
    signature: str,
    event_id: str,
) -> dict:
    if not signature:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing X-Razorpay-Signature")

    expected_sig = hmac.new(
        settings.RAZORPAY_WEBHOOK_SECRET.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected_sig, signature.strip()):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Razorpay webhook signature")

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON webhook body") from exc

    resolved_event_id = event_id.strip() if event_id else hashlib.sha256(raw_body).hexdigest()
    existing_event = await db.scalar(select(WebhookEvent).where(WebhookEvent.event_id == resolved_event_id))
    if existing_event:
        return {"status": "duplicate_ignored", "event_id": resolved_event_id}

    event_type = str(payload.get("event") or "unknown")
    db.add(
        WebhookEvent(
            provider="razorpay",
            event_id=resolved_event_id,
            event_type=event_type,
        )
    )

    if event_type in ("payment.captured", "order.paid"):
        payment_entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
        order_entity = payload.get("payload", {}).get("order", {}).get("entity", {})
        order_id = payment_entity.get("order_id") or order_entity.get("id")
        payment_id = payment_entity.get("id") or f"pay_{uuid.uuid4().hex[:10]}"

        if order_id:
            donation = await db.scalar(
                select(ThaliDonation).where(ThaliDonation.razorpay_order_id == order_id)
            )
            if donation and donation.status != "paid":
                now = utc_now()
                donation.status = "paid"
                donation.razorpay_payment_id = payment_id
                donation.upi_ref_id = payment_id
                donation.paid_at = now
                suffix = donation.receipt_code.split("-")[-1]
                donation.receipt_number = f"DDR-{now.strftime('%Y%m%d')}-{suffix}"

                ngo = await db.get(PartnerOrganization, donation.ngo_id)
                city_name = CITIES[donation.city].name
                await record_audit_log(
                    db,
                    actor_id=None,
                    action="thali_payment_captured",
                    entity_type="thali_donation",
                    entity_id=donation.id,
                    message=f"Razorpay captured ₹{donation.amount_inr} ({donation.thali_count} thalis) for {ngo.name if ngo else donation.ngo_id} ({city_name}).",
                    extra={"order_id": order_id, "payment_id": payment_id},
                )
                await db.commit()

                if ngo:
                    await create_user_notification(
                        db,
                        user_id=ngo.owner_user_id,
                        notif_type="thali_sponsored",
                        title=f"{donation.thali_count} thalis sponsored!",
                        body=f"{donation.donor_name} funded ₹{donation.amount_inr} for {ngo.name} ({donation.receipt_number}).",
                        entity_id=donation.id,
                    )
                return {"status": "processed", "event_id": resolved_event_id, "receipt_number": donation.receipt_number}

    await db.commit()
    return {"status": "processed", "event_id": resolved_event_id}


async def get_donation_status(db: AsyncSession, order_id: str) -> DonationStatusResponse:
    donation = await db.scalar(select(ThaliDonation).where(ThaliDonation.razorpay_order_id == order_id))
    if not donation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation order not found")
    ngo = await db.get(PartnerOrganization, donation.ngo_id)
    total = await _paid_thalis_total(db)
    return DonationStatusResponse(
        order_id=order_id,
        status=donation.status,
        receipt_code=donation.receipt_code,
        receipt_number=donation.receipt_number,
        donor_name=donation.donor_name,
        ngo_id=donation.ngo_id,
        ngo_name=ngo.name if ngo else "Community Kitchen",
        city=donation.city,
        city_name=CITIES[donation.city].name,
        amount_inr=donation.amount_inr,
        thali_count=donation.thali_count,
        upi_ref_id=donation.upi_ref_id,
        thalis_total=total,
        paid_at=donation.paid_at,
    )


async def create_thali_donation(db: AsyncSession, payload: ThaliDonationRequest) -> ThaliReceiptResponse:
    ngo = await db.get(PartnerOrganization, payload.ngo_id)
    if not ngo or ngo.partner_type != "ngo" or ngo.approval_status != "approved":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verified recipient NGO not found")

    now = utc_now()
    thali_count = max(1, payload.amount_inr // 50)
    receipt_code = await _generate_receipt_code(db)
    receipt_number = f"DDR-{now.strftime('%Y%m%d')}-{receipt_code.split('-')[-1]}"

    upi_ref = payload.upi_ref_id.strip() if payload.upi_ref_id else f"UPI-{uuid.uuid4().hex[:10].upper()}"
    donation = ThaliDonation(
        donor_name=payload.donor_name.strip() or "Supporter",
        ngo_id=ngo.id,
        city=ngo.city,
        amount_inr=payload.amount_inr,
        thali_count=thali_count,
        status="paid",
        upi_ref_id=upi_ref,
        receipt_code=receipt_code,
        receipt_number=receipt_number,
        paid_at=now,
    )
    db.add(donation)
    await db.flush()

    city_name = CITIES[ngo.city].name
    await record_audit_log(
        db,
        actor_id=None,
        action="thali_sponsored",
        entity_type="thali_donation",
        entity_id=donation.id,
        message=f"{donation.donor_name} sponsored {thali_count} thalis (₹{payload.amount_inr}) at {ngo.name} ({city_name}).",
    )
    await db.commit()
    await db.refresh(donation)

    total = await _paid_thalis_total(db)
    return ThaliReceiptResponse(
        id=donation.id,
        receipt_code=donation.receipt_code,
        receipt_number=donation.receipt_number,
        status=donation.status,
        donor_name=donation.donor_name,
        ngo_id=ngo.id,
        ngo_name=ngo.name,
        city=ngo.city,
        city_name=city_name,
        amount_inr=donation.amount_inr,
        thali_count=donation.thali_count,
        upi_ref_id=donation.upi_ref_id,
        thalis_total=total,
        created_at=donation.created_at,
    )
