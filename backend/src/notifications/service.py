import asyncio
import json
import logging
from collections import defaultdict
from typing import Optional

import httpx
from fastapi import WebSocket
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User
from src.core.config import settings
from src.core.geofence import CITIES, haversine_km
from src.core.redis_client import get_redis
from src.listings.models import FoodListing
from src.notifications.models import Notification
from src.notifications.schemas import NotificationResponse
from src.partners.models import PartnerOrganization

logger = logging.getLogger("dabbadrop.notifications")


class NotificationConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)
        self._pubsub_tasks: dict[int, asyncio.Task] = {}

    async def connect(self, user_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections[user_id].add(websocket)
        await self._ensure_redis_subscriber(user_id)

    def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        conns = self._connections.get(user_id)
        if conns:
            conns.discard(websocket)
            if not conns:
                self._connections.pop(user_id, None)
                task = self._pubsub_tasks.pop(user_id, None)
                if task:
                    task.cancel()

    async def _ensure_redis_subscriber(self, user_id: int) -> None:
        if user_id in self._pubsub_tasks:
            return
        redis = await get_redis()
        if redis is None:
            return

        async def _reader():
            pubsub = redis.pubsub()
            channel = f"notify:user:{user_id}"
            await pubsub.subscribe(channel)
            try:
                async for message in pubsub.listen():
                    if message.get("type") == "message":
                        await self._send_local(user_id, message["data"])
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                logger.warning("Redis notification pubsub error for user %s: %s", user_id, exc)
            finally:
                await pubsub.unsubscribe(channel)
                await pubsub.aclose()

        self._pubsub_tasks[user_id] = asyncio.create_task(_reader())

    async def _send_local(self, user_id: int, raw_json: str) -> None:
        dead: list[WebSocket] = []
        for ws in list(self._connections.get(user_id, set())):
            try:
                await ws.send_text(raw_json)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(user_id, ws)

    async def push_to_user(self, user_id: int, payload: dict) -> None:
        raw = json.dumps(payload, default=str)
        redis = await get_redis()
        if redis is not None:
            try:
                await redis.publish(f"notify:user:{user_id}", raw)
                return
            except Exception as exc:
                logger.warning("Redis notification publish failed: %s", exc)
        await self._send_local(user_id, raw)


notification_manager = NotificationConnectionManager()


async def _dispatch_external_alert(email: Optional[str], title: str, body: str, city_name: str, listing_id: int) -> None:
    if email and settings.RESEND_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(
                    "https://api.resend.com/emails",
                    headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                    json={
                        "from": settings.RESEND_FROM_EMAIL,
                        "to": [email],
                        "subject": f"[DabbaDrop {city_name}] {title}",
                        "text": body,
                    },
                )
        except Exception as exc:
            logger.warning("Resend alert dispatch failed: %s", exc)

    if settings.WHATSAPP_WEBHOOK_URL:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(
                    settings.WHATSAPP_WEBHOOK_URL,
                    json={
                        "event": "nearby_surplus_drop",
                        "city": city_name,
                        "listing_id": listing_id,
                        "title": title,
                        "body": body,
                    },
                )
        except Exception as exc:
            logger.warning("WhatsApp webhook dispatch failed: %s", exc)


async def notify_nearby_ngos(db: AsyncSession, listing_id: int, radius_km: float = 5.0) -> list[Notification]:
    """
    Find approved NGOs in the same city within `radius_km` (default 5 km) of the listing,
    create in-app Notification rows, push over WebSocket, and trigger email/WhatsApp dispatch.
    """
    listing = await db.get(FoodListing, listing_id)
    if not listing or listing.status == "expired":
        return []

    stmt = select(PartnerOrganization).where(
        PartnerOrganization.partner_type == "ngo",
        PartnerOrganization.approval_status == "approved",
        PartnerOrganization.city == listing.city,
    )
    ngos = (await db.scalars(stmt)).all()

    # Keep closest approved NGO per owner_user_id within 5 km
    closest_by_user: dict[int, tuple[PartnerOrganization, float]] = {}
    for ngo in ngos:
        dist_km = haversine_km(listing.lat, listing.lng, ngo.lat, ngo.lng)
        if dist_km <= radius_km:
            prev = closest_by_user.get(ngo.owner_user_id)
            if prev is None or dist_km < prev[1]:
                closest_by_user[ngo.owner_user_id] = (ngo, dist_km)

    if not closest_by_user:
        return []

    city_name = CITIES[listing.city].name
    created: list[Notification] = []
    for owner_user_id, (ngo, dist_km) in closest_by_user.items():
        title = f"{listing.servings} servings nearby ({dist_km:.1f} km)"
        body = f"{listing.food_name} at {listing.locality} ({city_name}) — nearest shelter: {ngo.name}."
        notif = Notification(
            user_id=owner_user_id,
            type="nearby_food_drop",
            title=title,
            body=body,
            entity_id=listing.id,
        )
        db.add(notif)
        created.append(notif)

    await db.commit()
    for notif in created:
        await db.refresh(notif)
        dto = NotificationResponse.model_validate(notif)
        await notification_manager.push_to_user(notif.user_id, dto.model_dump(mode="json"))
        owner = await db.get(User, notif.user_id)
        await _dispatch_external_alert(
            owner.email if owner else None,
            notif.title,
            notif.body,
            city_name,
            listing.id,
        )

    return created


async def create_user_notification(
    db: AsyncSession,
    *,
    user_id: int,
    notif_type: str,
    title: str,
    body: str,
    entity_id: Optional[int] = None,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        type=notif_type,
        title=title,
        body=body,
        entity_id=entity_id,
    )
    db.add(notif)
    await db.commit()
    await db.refresh(notif)
    await notification_manager.push_to_user(
        user_id, NotificationResponse.model_validate(notif).model_dump(mode="json")
    )
    return notif


async def list_user_notifications(db: AsyncSession, user_id: int, limit: int = 25) -> tuple[list[Notification], int]:
    items = (
        await db.scalars(
            select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
            .limit(limit)
        )
    ).all()
    unread = await db.scalar(
        select(func.count(Notification.id)).where(
            Notification.user_id == user_id,
            Notification.is_read.is_(False),
        )
    )
    return list(items), int(unread or 0)


async def mark_notification_read(db: AsyncSession, notification_id: int, user_id: int) -> Optional[Notification]:
    notif = await db.get(Notification, notification_id)
    if not notif or notif.user_id != user_id:
        return None
    notif.is_read = True
    await db.commit()
    await db.refresh(notif)
    return notif


async def mark_all_notifications_read(db: AsyncSession, user_id: int) -> int:
    res = await db.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.is_read.is_(False))
        .values(is_read=True)
    )
    await db.commit()
    return int(res.rowcount or 0)
