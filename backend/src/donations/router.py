from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db
from src.donations.schemas import (
    CreateOrderRequest,
    CreateOrderResponse,
    DonationStatusResponse,
    ThaliDonationRequest,
    ThaliReceiptResponse,
)
from src.donations.service import (
    create_razorpay_order,
    create_thali_donation,
    get_donation_status,
    process_razorpay_webhook,
)

router = APIRouter(prefix="/api/donations", tags=["donations"])
webhooks_router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


@router.post("/create-order", response_model=CreateOrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(payload: CreateOrderRequest, db: AsyncSession = Depends(get_db)):
    return await create_razorpay_order(db, payload)


@router.get("/{order_id}/status", response_model=DonationStatusResponse)
async def donation_status(order_id: str, db: AsyncSession = Depends(get_db)):
    return await get_donation_status(db, order_id)


@router.post("/thali", response_model=ThaliReceiptResponse, status_code=status.HTTP_201_CREATED)
async def sponsor_thali(payload: ThaliDonationRequest, db: AsyncSession = Depends(get_db)):
    return await create_thali_donation(db, payload)


@webhooks_router.post("/razorpay")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header(default=""),
    x_razorpay_event_id: str = Header(default=""),
    db: AsyncSession = Depends(get_db),
):
    raw_body = await request.body()
    return await process_razorpay_webhook(
        db,
        raw_body=raw_body,
        signature=x_razorpay_signature,
        event_id=x_razorpay_event_id,
    )
