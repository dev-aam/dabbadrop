from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User
from src.auth.service import get_current_user
from src.core.database import get_db
from src.core.security import sha256_hex, utc_now
from src.core.storage import media_storage
from src.kyc.models import KycVerification
from src.kyc.schemas import DigiLockerStartResponse, KycSubmitResponse
from src.kyc.service import (
    build_digilocker_start_url,
    exchange_digilocker_code,
    parse_and_verify_offline_kyc,
)
from src.moderation.service import record_audit_log

router = APIRouter(prefix="/api/kyc", tags=["kyc"])


@router.post("/submit", response_model=KycSubmitResponse)
async def submit_kyc(
    share_phrase: str = Form("1234"),
    demo_mode: bool = Form(False),
    offline_xml: Optional[UploadFile] = File(None),
    selfie: Optional[UploadFile] = File(None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role not in ("donor", "ngo", "restaurant", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not permitted to submit KYC")

    if selfie is not None:
        selfie_bytes = await selfie.read()
        selfie_url = f"private://{media_storage.store_private_image('kyc', selfie_bytes)}"
    elif demo_mode:
        selfie_url = f"/sample/selfie_user_{user.id}.jpg"
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Live selfie is required")

    extracted_name = user.full_name
    signature_verified = False

    if offline_xml is not None:
        raw_bytes = await offline_xml.read()
        parsed = parse_and_verify_offline_kyc(raw_bytes, share_phrase)
        ref_hash = parsed.kyc_reference_hash
        extracted_name = parsed.holder_name
        signature_verified = parsed.signature_verified
    elif demo_mode:
        ref_hash = sha256_hex(f"demo-ekyc-{user.id}-{share_phrase}-{utc_now().date().isoformat()}")
        signature_verified = True
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="UIDAI Offline e-KYC XML/ZIP file is required",
        )

    now = utc_now()
    record = KycVerification(
        user_id=user.id,
        kyc_method="offline_xml",
        kyc_reference_hash=ref_hash,
        selfie_url=selfie_url,
        status="verified",
        verified_by=user.id,
        verified_at=now,
    )
    db.add(record)
    user.kyc_status = "verified"

    await record_audit_log(
        db,
        actor_id=user.id,
        action="kyc_verified",
        entity_type="user",
        entity_id=user.id,
        message=f"Offline e-KYC verified for {user.full_name} ([Aadhaar Redacted]).",
        extra={"kyc_reference_hash": ref_hash, "kyc_method": "offline_xml"},
    )
    await db.commit()

    return KycSubmitResponse(
        kyc_status="verified",
        kyc_method="offline_xml",
        kyc_reference_hash=ref_hash,
        extracted_name=extracted_name,
        signature_verified=signature_verified,
        verified_at=now,
        message="Identity Verified ([Aadhaar Redacted]). Unlimited serving drops unlocked.",
    )


@router.get("/digilocker/start", response_model=DigiLockerStartResponse)
async def digilocker_start(user: User = Depends(get_current_user)):
    auth_url, state, mode = build_digilocker_start_url(user.id)
    return DigiLockerStartResponse(authorization_url=auth_url, state=state, mode=mode)


@router.get("/digilocker/callback", response_model=KycSubmitResponse)
async def digilocker_callback(
    code: str = Query(...),
    state: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    user_id, ref_hash, holder_name = await exchange_digilocker_code(code, state)
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    now = utc_now()
    record = KycVerification(
        user_id=user.id,
        kyc_method="digilocker",
        kyc_reference_hash=ref_hash,
        selfie_url=f"digilocker://verified/{user.id}",
        status="verified",
        verified_by=user.id,
        verified_at=now,
    )
    db.add(record)
    user.kyc_status = "verified"

    await record_audit_log(
        db,
        actor_id=user.id,
        action="kyc_verified",
        entity_type="user",
        entity_id=user.id,
        message=f"DigiLocker KYC verified for {user.full_name} ([Aadhaar Redacted]).",
        extra={"kyc_reference_hash": ref_hash, "kyc_method": "digilocker"},
    )
    await db.commit()

    return KycSubmitResponse(
        kyc_status="verified",
        kyc_method="digilocker",
        kyc_reference_hash=ref_hash,
        extracted_name=holder_name if holder_name else user.full_name,
        signature_verified=True,
        verified_at=now,
        message="DigiLocker Identity Verified ([Aadhaar Redacted]). Unlimited serving drops unlocked.",
    )
