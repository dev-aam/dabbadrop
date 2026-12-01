import json

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User
from src.auth.service import authenticate_jwt_string, get_current_user
from src.chat.schemas import CreateThreadRequest, MessageResponse, SendMessageRequest, ThreadResponse
from src.chat.service import (
    chat_manager,
    create_or_get_thread,
    get_thread_messages,
    list_user_threads,
    persist_chat_message,
    verify_thread_participant,
)
from src.core import database
from src.core.database import get_db

router = APIRouter(tags=["chat"])


@router.post("/api/chat/threads", response_model=ThreadResponse, status_code=status.HTTP_201_CREATED)
async def create_thread(
    payload: CreateThreadRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await create_or_get_thread(
        db,
        user=user,
        ngo_org_id=payload.ngo_org_id,
        listing_id=payload.listing_id,
    )


@router.get("/api/chat/threads", response_model=list[ThreadResponse])
async def get_threads(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await list_user_threads(db, user)


@router.get("/api/chat/threads/{thread_id}/messages", response_model=list[MessageResponse])
async def fetch_messages(
    thread_id: int,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await get_thread_messages(db, thread_id=thread_id, user=user, limit=limit, offset=offset)


@router.post("/api/chat/threads/{thread_id}/messages", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
async def post_message_rest(
    thread_id: int,
    payload: SendMessageRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    thread, _ = await verify_thread_participant(db, thread_id, user)
    msg_dto = await persist_chat_message(db, thread=thread, sender=user, body=payload.body)
    await chat_manager.publish_message(thread_id, msg_dto.model_dump(mode="json"))
    return msg_dto


@router.websocket("/ws/chat/{thread_id}")
async def chat_websocket(websocket: WebSocket, thread_id: int, token: str = Query("")):
    if not token:
        await websocket.close(code=4401)
        return

    async with database.AsyncSessionLocal() as db:
        try:
            user = await authenticate_jwt_string(db, token)
            thread, _ = await verify_thread_participant(db, thread_id, user)
        except HTTPException as exc:
            close_code = 4403 if exc.status_code == status.HTTP_403_FORBIDDEN else 4401
            await websocket.close(code=close_code)
            return

    await chat_manager.connect(thread_id, websocket)
    try:
        while True:
            raw_text = await websocket.receive_text()
            body = raw_text
            try:
                parsed = json.loads(raw_text)
                if isinstance(parsed, dict) and "body" in parsed:
                    body = str(parsed["body"])
            except json.JSONDecodeError:
                pass

            body = body.strip()
            if not body:
                continue

            async with database.AsyncSessionLocal() as db:
                fresh_user = await db.get(User, user.id)
                if not fresh_user or fresh_user.is_suspended or fresh_user.token_version != user.token_version:
                    await websocket.close(code=4403)
                    return
                fresh_thread, _ = await verify_thread_participant(db, thread_id, fresh_user)
                msg_dto = await persist_chat_message(db, thread=fresh_thread, sender=fresh_user, body=body)
            await chat_manager.publish_message(thread_id, msg_dto.model_dump(mode="json"))
    except WebSocketDisconnect:
        chat_manager.disconnect(thread_id, websocket)
