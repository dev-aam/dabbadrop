from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User
from src.auth.service import get_current_user
from src.compliance.schemas import (
    ConsentActionRequest,
    ConsentRecordResponse,
    DataExportResponse,
    DpdpNoticeResponse,
    EraseAccountResponse,
)
from src.compliance.service import (
    erase_user_account,
    export_user_data,
    get_dpdp_notice,
    grant_consent,
    list_user_consents,
    withdraw_consent,
)
from src.core.database import get_db

router = APIRouter(prefix="/api/compliance", tags=["compliance"])


@router.get("/notice", response_model=DpdpNoticeResponse)
async def dpdp_notice():
    return get_dpdp_notice()


@router.get("/consents", response_model=list[ConsentRecordResponse])
async def get_consents(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = await list_user_consents(db, user.id)
    return [ConsentRecordResponse.model_validate(r) for r in rows]


@router.post("/consent", response_model=ConsentRecordResponse)
async def give_consent(
    request: Request,
    payload: ConsentActionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    client_ip = request.client.host if request.client else "127.0.0.1"
    row = await grant_consent(db, user=user, purpose=payload.purpose, client_ip=client_ip)
    return ConsentRecordResponse.model_validate(row)


@router.post("/consent/withdraw", response_model=ConsentRecordResponse)
async def revoke_consent(
    payload: ConsentActionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    row = await withdraw_consent(db, user=user, purpose=payload.purpose)
    return ConsentRecordResponse.model_validate(row)


@router.get("/export", response_model=DataExportResponse)
async def export_my_data(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await export_user_data(db, user)


@router.post("/erase-account", response_model=EraseAccountResponse)
async def erase_my_account(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await erase_user_account(db, user)
