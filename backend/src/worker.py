import asyncio
import logging

from arq import create_pool
from arq.connections import RedisSettings
from arq.cron import cron

from src.core import database
from src.core.config import settings
from src.core.observability import init_sentry
from src.listings.service import expire_stale_listings
from src.notifications.service import notify_nearby_ngos

init_sentry()
logger = logging.getLogger("dabbadrop.worker")


async def expire_stale_listings_job(_ctx: dict) -> int:
    async with database.AsyncSessionLocal() as db:
        count = await expire_stale_listings(db)
        if count:
            logger.info("[ARQ] Auto-expired %d stale food listing(s).", count)
        return count


async def notify_nearby_ngos_job(_ctx: dict, listing_id: int) -> int:
    async with database.AsyncSessionLocal() as db:
        notifications = await notify_nearby_ngos(db, listing_id)
        logger.info("[ARQ] Sent %d proximity alert(s) for listing %s.", len(notifications), listing_id)
        return len(notifications)


async def enqueue_nearby_ngo_alerts(listing_id: int) -> None:
    """
    Enqueue `notify_nearby_ngos_job` on ARQ/Redis when REDIS_URL is configured;
    fall back to running inline in the background locally when Redis is not used.
    """
    if settings.REDIS_URL:
        try:
            pool = await create_pool(RedisSettings.from_dsn(settings.REDIS_URL))
            await pool.enqueue_job("notify_nearby_ngos_job", listing_id)
            await pool.aclose()
            return
        except Exception as exc:
            logger.warning("Failed to enqueue ARQ job, executing inline fallback: %s", exc)

    async def _inline_run():
        try:
            async with database.AsyncSessionLocal() as db:
                await notify_nearby_ngos(db, listing_id)
        except Exception as exc:
            logger.warning("Inline proximity notification failed for listing %s: %s", listing_id, exc)

    asyncio.create_task(_inline_run())


class WorkerSettings:
    functions = [notify_nearby_ngos_job]
    cron_jobs = [cron(expire_stale_listings_job, second={0})]
    redis_settings = RedisSettings.from_dsn(settings.REDIS_URL or "redis://localhost:6379/0")
