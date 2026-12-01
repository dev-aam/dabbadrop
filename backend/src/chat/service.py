import asyncio
import json
import logging
from collections import defaultdict
from typing import Optional

from fastapi import HTTPException, WebSocket, status
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User
from src.chat.models import ChatMessage, ChatThread
from src.chat.schemas import MessageResponse, ThreadResponse
from src.core.redis_client import get_redis
from src.core.security import utc_now
from src.partners.models import PartnerOrganization

logger = logging.getLogger("dabbadrop.chat")


class ChatConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)
        self._pubsub_tasks: dict[int, asyncio.Task] = {}

    async def connect(self, thread_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections[thread_id].add(websocket)
        await self._ensure_redis_subscriber(thread_id)

    def disconnect(self, thread_id: int, websocket: WebSocket) -> None:
        conns = self._connections.get(thread_id)
        if conns:
            conns.discard(websocket)
            if not conns:
                self._connections.pop(thread_id, None)
                task = self._pubsub_tasks.pop(thread_id, None)
                if task:
                    task.cancel()

    async def _ensure_redis_subscriber(self, thread_id: int) -> None:
        if thread_id in self._pubsub_tasks:
            return
        redis = await get_redis()
        if redis is None:
            return

        async def _reader():
            pubsub = redis.pubsub()
            channel = f"chat:thread:{thread_id}"
            await pubsub.subscribe(channel)
            try:
                async for message in pubsub.listen():
                    if message.get("type") == "message":
                        await self._broadcast_local(thread_id, message["data"])
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                logger.warning("Redis chat pubsub error on thread %s: %s", thread_id, exc)
            finally:
                await pubsub.unsubscribe(channel)
                await pubsub.aclose()

        self._pubsub_tasks[thread_id] = asyncio.create_task(_reader())

    async def _broadcast_local(self, thread_id: int, raw_json: str) -> None:
        dead: list[WebSocket] = []
        for ws in list(self._connections.get(thread_id, set())):
            try:
                await ws.send_text(raw_json)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(thread_id, ws)

    async def publish_message(self, thread_id: int, payload: dict) -> None:
        raw = json.dumps(payload, default=str)
        redis = await get_redis()
        if redis is not None:
            try:
                await redis.publish(f"chat:thread:{thread_id}", raw)
                return
            except Exception as exc:
                logger.warning("Redis publish failed, falling back to local broadcast: %s", exc)
        await self._broadcast_local(thread_id, raw)


chat_manager = ChatConnectionManager()


async def verify_thread_participant(db: AsyncSession, thread_id: int, user: User) -> tuple[ChatThread, PartnerOrganization]:
    thread = await db.get(ChatThread, thread_id)
    if not thread:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat thread not found")
    ngo_org = await db.get(PartnerOrganization, thread.ngo_org_id)
    if not ngo_org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="NGO organization not found")

    if user.role != "admin" and thread.donor_id != user.id and ngo_org.owner_user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a participant in this chat thread")
    return thread, ngo_org


async def create_or_get_thread(
    db: AsyncSession,
    *,
    user: User,
    ngo_org_id: int,
    listing_id: Optional[int] = None,
) -> ThreadResponse:
    ngo_org = await db.get(PartnerOrganization, ngo_org_id)
    if not ngo_org or ngo_org.partner_type != "ngo" or ngo_org.approval_status != "approved":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approved NGO not found")

    # Enforce same-city outreach between donor and NGO (admins can inspect any)
    if user.role != "admin" and user.city != ngo_org.city and user.role == "ngo":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chat is restricted to the NGO's active city",
        )

    existing = await db.scalar(
        select(ChatThread).where(
            ChatThread.donor_id == user.id,
            ChatThread.ngo_org_id == ngo_org.id,
        )
    )
    if existing:
        donor = await db.get(User, existing.donor_id)
        return ThreadResponse(
            id=existing.id,
            donor_id=existing.donor_id,
            donor_name=donor.full_name if donor else user.full_name,
            ngo_org_id=ngo_org.id,
            ngo_name=ngo_org.name,
            ngo_locality=ngo_org.locality,
            listing_id=existing.listing_id,
            city=existing.city,
            unread_count=0,
            last_message_at=existing.last_message_at,
            created_at=existing.created_at,
        )

    thread = ChatThread(
        donor_id=user.id,
        ngo_org_id=ngo_org.id,
        listing_id=listing_id,
        city=ngo_org.city,
    )
    db.add(thread)
    await db.flush()

    # Seed initial welcome message from NGO coordinator
    welcome = ChatMessage(
        thread_id=thread.id,
        sender_id=ngo_org.owner_user_id,
        body=f"Namaste! {ngo_org.name} ({ngo_org.locality}) is online. Tap a quick message or type below.",
        is_read=True,
    )
    db.add(welcome)
    await db.commit()
    await db.refresh(thread)

    return ThreadResponse(
        id=thread.id,
        donor_id=thread.donor_id,
        donor_name=user.full_name,
        ngo_org_id=ngo_org.id,
        ngo_name=ngo_org.name,
        ngo_locality=ngo_org.locality,
        listing_id=thread.listing_id,
        city=thread.city,
        unread_count=0,
        last_message_at=thread.last_message_at,
        created_at=thread.created_at,
    )


async def list_user_threads(db: AsyncSession, user: User) -> list[ThreadResponse]:
    stmt = (
        select(ChatThread, PartnerOrganization, User.full_name)
        .join(PartnerOrganization, PartnerOrganization.id == ChatThread.ngo_org_id)
        .join(User, User.id == ChatThread.donor_id)
    )
    if user.role != "admin":
        stmt = stmt.where(
            or_(
                ChatThread.donor_id == user.id,
                PartnerOrganization.owner_user_id == user.id,
            )
        )
    rows = (await db.execute(stmt.order_by(ChatThread.last_message_at.desc()))).all()

    results: list[ThreadResponse] = []
    for thread, ngo_org, donor_name in rows:
        unread = await db.scalar(
            select(func.count(ChatMessage.id)).where(
                ChatMessage.thread_id == thread.id,
                ChatMessage.sender_id != user.id,
                ChatMessage.is_read.is_(False),
            )
        )
        results.append(
            ThreadResponse(
                id=thread.id,
                donor_id=thread.donor_id,
                donor_name=donor_name,
                ngo_org_id=ngo_org.id,
                ngo_name=ngo_org.name,
                ngo_locality=ngo_org.locality,
                listing_id=thread.listing_id,
                city=thread.city,
                unread_count=int(unread or 0),
                last_message_at=thread.last_message_at,
                created_at=thread.created_at,
            )
        )
    return results


async def get_thread_messages(
    db: AsyncSession,
    *,
    thread_id: int,
    user: User,
    limit: int = 50,
    offset: int = 0,
) -> list[MessageResponse]:
    await verify_thread_participant(db, thread_id, user)

    # Mark incoming messages as read
    await db.execute(
        update(ChatMessage)
        .where(
            and_(
                ChatMessage.thread_id == thread_id,
                ChatMessage.sender_id != user.id,
                ChatMessage.is_read.is_(False),
            )
        )
        .values(is_read=True)
    )
    await db.commit()

    rows = (
        await db.execute(
            select(ChatMessage, User.full_name, User.role)
            .join(User, User.id == ChatMessage.sender_id)
            .where(ChatMessage.thread_id == thread_id)
            .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
            .offset(offset)
            .limit(limit)
        )
    ).all()

    return [
        MessageResponse(
            id=msg.id,
            thread_id=msg.thread_id,
            sender_id=msg.sender_id,
            sender_name=sender_name,
            sender_role=sender_role,
            body=msg.body,
            is_read=msg.is_read,
            created_at=msg.created_at,
        )
        for msg, sender_name, sender_role in rows
    ]


async def persist_chat_message(
    db: AsyncSession,
    *,
    thread: ChatThread,
    sender: User,
    body: str,
) -> MessageResponse:
    now = utc_now()
    msg = ChatMessage(
        thread_id=thread.id,
        sender_id=sender.id,
        body=body.strip(),
        is_read=False,
        created_at=now,
    )
    thread.last_message_at = now
    db.add(msg)
    await db.commit()
    await db.refresh(msg)

    return MessageResponse(
        id=msg.id,
        thread_id=msg.thread_id,
        sender_id=msg.sender_id,
        sender_name=sender.full_name,
        sender_role=sender.role,
        body=msg.body,
        is_read=msg.is_read,
        created_at=msg.created_at,
    )
