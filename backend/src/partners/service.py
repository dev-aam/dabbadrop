from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User
from src.core.geofence import CITIES, verify_serviceable_location
from src.core.security import sha256_hex, utc_now
from src.core.storage import media_storage
from src.moderation.service import record_audit_log
from src.partners.models import PartnerOrganization
from src.partners.schemas import PartnerDocumentUrlResponse, PartnerOnboardRequest
from src.partners.verification import verification_client


async def onboard_partner(
    db: AsyncSession,
    user: User,
    payload: PartnerOnboardRequest,
) -> PartnerOrganization:
    resolved_city, lat, lng = verify_serviceable_location(
        pincode=payload.pincode,
        city=payload.city,
        lat=payload.lat,
        lng=payload.lng,
    )

    fssai_verified = False
    gstin_verified = False
    verification_provider = None
    verified_entity_name = None
    verified_at = None

    if payload.partner_type == "ngo":
        if not payload.darpan_id or len(payload.darpan_id.strip()) < 5:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Valid NGO Darpan ID is required",
            )
        if not payload.trust_reg_no or len(payload.trust_reg_no.strip()) < 4:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="12A / 80G or Trust Reg No. is required",
            )
    else:
        if not payload.fssai_license:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Valid 14-digit FSSAI license is required",
            )
        if not payload.gstin:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="GSTIN is required",
            )
        if not payload.hygiene_pledged:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="FSSAI Surplus Food Safety Pledge must be accepted",
            )

        fssai_res = await verification_client.verify_fssai(payload.fssai_license)
        gstin_res = await verification_client.verify_gstin(payload.gstin, city=resolved_city)
        fssai_verified = fssai_res.valid
        gstin_verified = gstin_res.valid
        verification_provider = gstin_res.provider
        verified_entity_name = gstin_res.entity_name or fssai_res.entity_name
        verified_at = utc_now()

    if not payload.ekyc_completed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Authorized signatory Offline e-KYC is required",
        )

    photo_url = payload.premise_photo_url or f"/sample/{payload.partner_type}-{resolved_city}.jpg"
    locality = (payload.locality or f"Pin {payload.pincode}").strip()
    capacity_label = payload.capacity_label or (
        "Open for 50 meals" if payload.partner_type == "ngo" else "Surplus Donor"
    )

    partner = PartnerOrganization(
        owner_user_id=user.id,
        partner_type=payload.partner_type,
        name=payload.name.strip(),
        locality=locality,
        capacity_label=capacity_label,
        city=resolved_city,
        pincode=payload.pincode.strip(),
        lat=lat,
        lng=lng,
        darpan_id=payload.darpan_id.strip() if payload.darpan_id else None,
        trust_reg_no=payload.trust_reg_no.strip() if payload.trust_reg_no else None,
        fssai_license=payload.fssai_license.strip() if payload.fssai_license else None,
        gstin=payload.gstin.strip().upper() if payload.gstin else None,
        fssai_verified=fssai_verified,
        gstin_verified=gstin_verified,
        verification_provider=verification_provider,
        verified_entity_name=verified_entity_name,
        verified_at=verified_at,
        premise_photo_url=photo_url,
        certificate_object_key=payload.certificate_object_key.strip() if payload.certificate_object_key else None,
        ekyc_reference_hash=sha256_hex(f"partner-ekyc-{user.id}-{payload.name.strip()}"),
        hygiene_pledged=payload.hygiene_pledged,
        approval_status="pending",
    )
    db.add(partner)
    await db.flush()

    city_name = CITIES[resolved_city].name
    await record_audit_log(
        db,
        actor_id=user.id,
        action="partner_submitted",
        entity_type="partner_organization",
        entity_id=partner.id,
        message=f"New {payload.partner_type.upper()} onboarding submitted: {partner.name} ({city_name} - {partner.pincode}).",
    )
    await db.commit()
    await db.refresh(partner)
    return partner


async def list_approved_ngos(db: AsyncSession, city: str, search: str | None = None) -> list[PartnerOrganization]:
    normalized = city.strip().lower()
    if normalized not in CITIES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="DabbaDrop is currently live only in Dehradun, Chandigarh & Bangalore",
        )

    stmt = (
        select(PartnerOrganization)
        .where(
            PartnerOrganization.partner_type == "ngo",
            PartnerOrganization.approval_status == "approved",
            PartnerOrganization.city == normalized,
        )
        .order_by(PartnerOrganization.id.desc())
    )
    rows = (await db.scalars(stmt)).all()
    if search:
        q = search.strip().lower()
        rows = [r for r in rows if q in r.name.lower() or q in r.locality.lower()]
    return list(rows)


async def get_partner_private_document_url(
    db: AsyncSession,
    *,
    partner_id: int,
    admin: User,
) -> PartnerDocumentUrlResponse:
    partner = await db.get(PartnerOrganization, partner_id)
    if not partner:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Partner organization not found")
    if not partner.certificate_object_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No private certificate document attached for this partner",
        )

    signed_url = media_storage.create_private_read_url(partner.certificate_object_key, expires_in=300)
    await record_audit_log(
        db,
        actor_id=admin.id,
        action="ADMIN_VIEWED_PRIVATE_DOC",
        entity_type="partner_organization",
        entity_id=partner.id,
        message=f"Admin {admin.full_name} generated 5-minute signed URL for {partner.name} certificate.",
        extra={"object_key": partner.certificate_object_key},
    )
    await db.commit()

    return PartnerDocumentUrlResponse(
        partner_id=partner.id,
        object_key=partner.certificate_object_key,
        signed_url=signed_url,
        expires_in_seconds=300,
    )
