import uuid

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import RefreshToken, User
from src.compliance.models import UserConsent
from src.compliance.schemas import (
    ConsentRecordResponse,
    DataExportResponse,
    DpdpNoticeItem,
    DpdpNoticeResponse,
    EraseAccountResponse,
)
from src.core.config import settings
from src.core.security import sha256_hex, utc_now
from src.core.storage import media_storage
from src.donations.models import ThaliDonation
from src.kyc.models import KycVerification
from src.listings.models import FoodListing
from src.moderation.service import record_audit_log


def get_dpdp_notice() -> DpdpNoticeResponse:
    return DpdpNoticeResponse(
        policy_version=settings.PRIVACY_POLICY_VERSION,
        statute="Digital Personal Data Protection Act, 2023 & DPDP Rules, 2025 (G.S.R. 846(E), Rule 3)",
        data_fiduciary="DabbaDrop Food Rescue Foundation (Dehradun, Chandigarh & Bangalore)",
        grievance_officer_email="grievance@dabbadrop.in",
        dpb_complaint_note=(
            "You may withdraw consent or request erasure at any time in Profile -> Privacy & Data Controls. "
            "If unresolved, you may escalate to the Data Protection Board of India."
        ),
        items=[
            DpdpNoticeItem(
                purpose="account_profile",
                data_items=["Full name", "Email address", "Optional phone number", "Operating city"],
                description="Used to authenticate your DabbaDrop account, enforce 3-strike safety, and coordinate pickups.",
            ),
            DpdpNoticeItem(
                purpose="kyc_verification",
                data_items=["One-way SHA-256 reference hash", "Private-vault verification selfie"],
                description="Used to verify donor/signatory identity without storing raw Aadhaar digits.",
            ),
            DpdpNoticeItem(
                purpose="location_matching",
                data_items=["Pickup pincode", "City-bounded latitude/longitude", "Food photo EXIF GPS check"],
                description="Used to enforce 3-city geo-fencing (248xxx, 160xxx, 560xxx) and Haversine rescue sorting.",
            ),
            DpdpNoticeItem(
                purpose="proximity_alerts",
                data_items=["Approved NGO coordinator email / notification channel"],
                description="Used to alert verified NGOs within 5 km when urgent surplus food is posted.",
            ),
        ],
    )


async def grant_consent(db: AsyncSession, *, user: User, purpose: str, client_ip: str) -> UserConsent:
    ip_hash = sha256_hex(f"{settings.JWT_SECRET_KEY}:{client_ip}")
    existing = await db.scalar(
        select(UserConsent)
        .where(
            UserConsent.user_id == user.id,
            UserConsent.purpose == purpose,
            UserConsent.withdrawn_at.is_(None),
        )
        .order_by(UserConsent.id.desc())
    )
    if existing:
        return existing

    row = UserConsent(
        user_id=user.id,
        purpose=purpose,
        policy_version=settings.PRIVACY_POLICY_VERSION,
        ip_hash=ip_hash,
        granted_at=utc_now(),
        withdrawn_at=None,
    )
    db.add(row)
    await record_audit_log(
        db,
        actor_id=user.id,
        action="consent_granted",
        entity_type="user_consent",
        entity_id=purpose,
        message=f"User #{user.id} granted DPDP consent for {purpose}.",
    )
    await db.commit()
    await db.refresh(row)
    return row


async def withdraw_consent(db: AsyncSession, *, user: User, purpose: str) -> UserConsent:
    row = await db.scalar(
        select(UserConsent)
        .where(
            UserConsent.user_id == user.id,
            UserConsent.purpose == purpose,
            UserConsent.withdrawn_at.is_(None),
        )
        .order_by(UserConsent.id.desc())
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No active consent found for purpose '{purpose}'",
        )

    row.withdrawn_at = utc_now()
    await record_audit_log(
        db,
        actor_id=user.id,
        action="consent_withdrawn",
        entity_type="user_consent",
        entity_id=row.id,
        message=f"User #{user.id} withdrew DPDP consent for {purpose}.",
    )
    await db.commit()
    await db.refresh(row)
    return row


async def list_user_consents(db: AsyncSession, user_id: int) -> list[UserConsent]:
    rows = (
        await db.scalars(
            select(UserConsent)
            .where(UserConsent.user_id == user_id)
            .order_by(UserConsent.granted_at.desc(), UserConsent.id.desc())
        )
    ).all()
    return list(rows)


async def export_user_data(db: AsyncSession, user: User) -> DataExportResponse:
    consents = await list_user_consents(db, user.id)
    kyc_rows = (await db.scalars(select(KycVerification).where(KycVerification.user_id == user.id))).all()
    listings = (await db.scalars(select(FoodListing).where(FoodListing.donor_id == user.id))).all()
    donations = (
        await db.scalars(select(ThaliDonation).where(ThaliDonation.donor_name == user.full_name))
    ).all()

    return DataExportResponse(
        exported_at=utc_now(),
        policy_version=settings.PRIVACY_POLICY_VERSION,
        profile={
            "id": user.id,
            "email": user.email,
            "phone": user.phone,
            "full_name": user.full_name,
            "role": user.role,
            "city": user.city,
            "is_verified": user.is_verified,
            "kyc_status": user.kyc_status,
            "trust_rating": float(user.trust_rating),
            "strike_count": user.strike_count,
            "created_at": user.created_at.isoformat(),
        },
        consents=[ConsentRecordResponse.model_validate(c) for c in consents],
        kyc_records=[
            {
                "id": k.id,
                "kyc_method": k.kyc_method,
                "status": k.status,
                "verified_at": k.verified_at.isoformat() if k.verified_at else None,
            }
            for k in kyc_rows
        ],
        listings=[
            {
                "id": lst.id,
                "batch_code": lst.batch_code,
                "food_name": lst.food_name,
                "servings": lst.servings,
                "city": lst.city,
                "status": lst.status,
                "created_at": lst.created_at.isoformat(),
            }
            for lst in listings
        ],
        donations=[
            {
                "id": d.id,
                "receipt_code": d.receipt_code,
                "receipt_number": d.receipt_number,
                "amount_inr": d.amount_inr,
                "thali_count": d.thali_count,
                "status": d.status,
                "created_at": d.created_at.isoformat(),
            }
            for d in donations
        ],
    )


async def erase_user_account(db: AsyncSession, user: User) -> EraseAccountResponse:
    now = utc_now()

    # Delete private KYC selfie objects if stored in local/S3 private vault
    kyc_rows = (await db.scalars(select(KycVerification).where(KycVerification.user_id == user.id))).all()
    for k in kyc_rows:
        if k.selfie_url.startswith("private://"):
            obj_key = k.selfie_url.removeprefix("private://")
            if settings.STORAGE_BACKEND == "local":
                path = (settings.PRIVATE_UPLOAD_DIR / obj_key).resolve()
                if str(path).startswith(str(settings.PRIVATE_UPLOAD_DIR.resolve())) and path.is_file():
                    path.unlink(missing_ok=True)
            elif settings.STORAGE_BACKEND == "s3":
                try:
                    media_storage._get_s3_client().delete_object(
                        Bucket=media_storage.private_bucket,
                        Key=obj_key,
                    )
                except Exception:
                    pass
        k.selfie_url = "erased://dpdp"

    # Anonymize PII while preserving statutory audit & financial records
    user.full_name = f"Deleted User #{user.id}"
    user.email = f"erased-{user.id}-{uuid.uuid4().hex[:8]}@anonymized.dabbadrop.in"
    user.phone = None
    user.password_hash = "ERASED"
    user.is_verified = False
    user.is_suspended = True
    user.token_version += 1

    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await db.execute(
        update(UserConsent)
        .where(UserConsent.user_id == user.id, UserConsent.withdrawn_at.is_(None))
        .values(withdrawn_at=now)
    )

    await record_audit_log(
        db,
        actor_id=user.id,
        action="ACCOUNT_ERASED",
        entity_type="user",
        entity_id=user.id,
        message=f"DPDP account erasure completed for user #{user.id} (PII scrubbed; statutory audit retained).",
    )
    await db.commit()

    return EraseAccountResponse(
        status="erased",
        anonymized_user_id=user.id,
        audit_logs_retained=True,
        message="Personal data erased and active sessions revoked.",
    )
