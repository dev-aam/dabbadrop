from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User
from src.auth.service import get_current_user, require_roles
from src.core.database import get_db
from src.partners.schemas import (
    FssaiVerifyRequest,
    FssaiVerifyResponse,
    GstinVerifyRequest,
    GstinVerifyResponse,
    PartnerDocumentUrlResponse,
    PartnerOnboardRequest,
    PartnerResponse,
)
from src.partners.service import (
    get_partner_private_document_url,
    list_approved_ngos,
    onboard_partner,
)
from src.partners.verification import verification_client

router = APIRouter(prefix="/api/partners", tags=["partners"])
admin_partners_router = APIRouter(prefix="/api/admin/partners", tags=["admin-partners"])


@router.post("/onboard", response_model=PartnerResponse, status_code=status.HTTP_201_CREATED)
async def onboard(
    payload: PartnerOnboardRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    partner = await onboard_partner(db, user, payload)
    return PartnerResponse.model_validate(partner)


@router.get("/ngos", response_model=list[PartnerResponse])
async def get_city_ngos(
    city: str = Query("dehradun"),
    q: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    ngos = await list_approved_ngos(db, city=city, search=q)
    return [PartnerResponse.model_validate(n) for n in ngos]


@router.post("/verify-fssai", response_model=FssaiVerifyResponse)
async def verify_fssai(payload: FssaiVerifyRequest):
    outcome = await verification_client.verify_fssai(payload.fssai_license)
    return FssaiVerifyResponse(
        valid=outcome.valid,
        fssai_license=outcome.identifier,
        provider=outcome.provider,
        entity_name=outcome.entity_name,
        cached=outcome.cached,
        message=outcome.message,
    )


@router.post("/verify-gstin", response_model=GstinVerifyResponse)
async def verify_gstin(payload: GstinVerifyRequest):
    outcome = await verification_client.verify_gstin(payload.gstin, city=payload.city)
    return GstinVerifyResponse(
        valid=outcome.valid,
        gstin=outcome.identifier,
        provider=outcome.provider,
        entity_name=outcome.entity_name,
        cached=outcome.cached,
        message=outcome.message,
    )


@admin_partners_router.get("/{partner_id}/document-url", response_model=PartnerDocumentUrlResponse)
async def get_partner_document_url(
    partner_id: int,
    admin: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    return await get_partner_private_document_url(db, partner_id=partner_id, admin=admin)
