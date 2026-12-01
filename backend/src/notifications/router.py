from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User
from src.auth.service import authenticate_jwt_string, get_current_user
from src.core import database
from src.core.database import get_db
from src.notifications.schemas import NotificationListResponse, NotificationResponse
from src.notifications.service import (
    list_user_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    notification_manager,
)

router = APIRouter(tags=["notifications"])


@router.get("/api/notifications", response_model=NotificationListResponse)
async def get_notifications(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items, unread = await list_user_notifications(db, user.id)
    return NotificationListResponse(
        items=[NotificationResponse.model_validate(i) for i in items],
        unread_count=unread,
    )


@router.patch("/api/notifications/{notification_id}/read", response_model=NotificationResponse)
async def read_notification(
    notification_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    notif = await mark_notification_read(db, notification_id, user.id)
    if not notif:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    return NotificationResponse.model_validate(notif)


@router.post("/api/notifications/read-all")
async def read_all_notifications(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    updated = await mark_all_notifications_read(db, user.id)
    return {"updated": updated}


@router.websocket("/ws/notifications")
async def notifications_websocket(websocket: WebSocket, token: str = Query("")):
    if not token:
        await websocket.close(code=4401)
        return

    async with database.AsyncSessionLocal() as db:
        try:
            user = await authenticate_jwt_string(db, token)
        except HTTPException:
            await websocket.close(code=4401)
            return

    await notification_manager.connect(user.id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        notification_manager.disconnect(user.id, websocket)
