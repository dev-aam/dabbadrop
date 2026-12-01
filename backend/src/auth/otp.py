import json
import logging
import secrets
import time
from typing import Literal, Optional

import httpx
from fastapi import HTTPException, status

from src.core.config import settings
from src.core.redis_client import get_redis
from src.core.security import sha256_hex

logger = logging.getLogger("dabbadrop.otp")
OtpPurpose = Literal["register", "reset_password"]


class OtpStore:
    """
    Stores hashed 6-digit OTPs under key `otp:{purpose}:{identifier}` with 5-minute TTL
    and enforces max 5 failed verification attempts before lockout.
    Uses Redis when REDIS_URL is configured; falls back to in-memory TTL dict locally.
    """

    def __init__(self) -> None:
        self._mem: dict[str, tuple[float, str]] = {}

    def _key(self, purpose: str, identifier: str) -> str:
        return f"otp:{purpose}:{identifier.strip().lower()}"

    async def _get_record(self, key: str) -> Optional[dict]:
        redis = await get_redis()
        if redis is not None:
            raw = await redis.get(key)
            return json.loads(raw) if raw else None

        entry = self._mem.get(key)
        if not entry:
            return None
        expires_at, raw = entry
        if time.time() >= expires_at:
            self._mem.pop(key, None)
            return None
        return json.loads(raw)

    async def _set_record(self, key: str, payload: dict, ttl_seconds: int) -> None:
        raw = json.dumps(payload)
        redis = await get_redis()
        if redis is not None:
            await redis.set(key, raw, ex=ttl_seconds)
            return
        self._mem[key] = (time.time() + ttl_seconds, raw)

    async def _delete_record(self, key: str) -> None:
        redis = await get_redis()
        if redis is not None:
            await redis.delete(key)
            return
        self._mem.pop(key, None)

    async def create_and_send_otp(self, purpose: OtpPurpose, identifier: str) -> str:
        clean_id = identifier.strip().lower()
        code = f"{secrets.randbelow(900000) + 100000}"
        record = {
            "otp_hash": sha256_hex(f"{purpose}:{clean_id}:{code}"),
            "attempts": 0,
            "locked": False,
        }
        await self._set_record(self._key(purpose, clean_id), record, settings.OTP_TTL_SECONDS)
        await _dispatch_otp(clean_id, purpose, code)
        return code

    async def verify_otp(self, purpose: OtpPurpose, identifier: str, code: str, *, consume: bool = True) -> None:
        clean_id = identifier.strip().lower()
        key = self._key(purpose, clean_id)
        record = await self._get_record(key)
        if not record:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP expired or not requested")

        if record.get("locked") or record.get("attempts", 0) >= settings.OTP_MAX_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed OTP attempts. Request a new OTP.",
            )

        expected_hash = record["otp_hash"]
        actual_hash = sha256_hex(f"{purpose}:{clean_id}:{code.strip()}")
        if not secrets.compare_digest(expected_hash, actual_hash):
            attempts = int(record.get("attempts", 0)) + 1
            record["attempts"] = attempts
            if attempts >= settings.OTP_MAX_ATTEMPTS:
                record["locked"] = True
            await self._set_record(key, record, settings.OTP_TTL_SECONDS)
            if record["locked"]:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many failed OTP attempts. Account OTP locked for 5 minutes.",
                )
            remaining = settings.OTP_MAX_ATTEMPTS - attempts
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid OTP ({remaining} attempt(s) remaining).",
            )

        if consume:
            await self._delete_record(key)

    def clear_all(self) -> None:
        self._mem.clear()


async def _dispatch_otp(identifier: str, purpose: str, code: str) -> None:
    """Send OTP via Resend (email) or MSG91 (SMS) when configured; log cleanly in development."""
    if "@" in identifier and settings.RESEND_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(
                    "https://api.resend.com/emails",
                    headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                    json={
                        "from": settings.RESEND_FROM_EMAIL,
                        "to": [identifier],
                        "subject": "DabbaDrop Verification Code",
                        "text": f"Your DabbaDrop {purpose.replace('_', ' ')} OTP is {code}. Valid for 5 minutes.",
                    },
                )
            return
        except Exception as exc:
            logger.warning("Resend OTP delivery failed, falling back to log: %s", exc)

    if "@" not in identifier and settings.MSG91_AUTH_KEY:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(
                    "https://control.msg91.com/api/v5/otp",
                    headers={"authkey": settings.MSG91_AUTH_KEY},
                    json={"mobile": identifier, "otp": code, "template_id": settings.MSG91_TEMPLATE_ID},
                )
            return
        except Exception as exc:
            logger.warning("MSG91 OTP delivery failed, falling back to log: %s", exc)

    logger.info("[DEV OTP] purpose=%s identifier=%s code=%s", purpose, identifier, code)


otp_store = OtpStore()
