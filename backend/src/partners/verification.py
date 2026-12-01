import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Optional

import httpx
from fastapi import HTTPException, status

from src.core.config import settings
from src.core.redis_client import get_redis

logger = logging.getLogger("dabbadrop.partners.verification")

GSTIN_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
FSSAI_PATTERN = re.compile(r"^\d{14}$")

CITY_TO_STATE_CODE = {
    "dehradun": "05",    # Uttarakhand
    "chandigarh": "04",  # Chandigarh
    "bangalore": "29",   # Karnataka
}


@dataclass
class VerificationOutcome:
    valid: bool
    identifier: str
    provider: str
    entity_name: Optional[str]
    message: str
    cached: bool = False


def compute_gstin_check_digit(gstin_prefix14: str) -> str:
    total = 0
    for idx, ch in enumerate(gstin_prefix14.upper()):
        code_point = GSTIN_ALPHABET.index(ch)
        factor = 1 if idx % 2 == 0 else 2
        product = code_point * factor
        total += (product // 36) + (product % 36)
    checksum = (36 - (total % 36)) % 36
    return GSTIN_ALPHABET[checksum]


def validate_gstin_format_and_state(gstin: str, city: Optional[str] = None) -> str:
    clean = gstin.strip().upper()
    if not GSTIN_PATTERN.fullmatch(clean):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid 15-character GSTIN format.",
        )
    expected_check = compute_gstin_check_digit(clean[:14])
    if clean[14] != expected_check:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid GSTIN check digit (failed mod-36 checksum).",
        )
    if city:
        expected_state = CITY_TO_STATE_CODE.get(city.strip().lower())
        if expected_state and clean[:2] != expected_state:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"GSTIN state code '{clean[:2]}' does not match {city.title()} (expected '{expected_state}').",
            )
    return clean


class PartnerVerificationClient:
    """
    Adapter for Sandbox.co.in / Surepass live FSSAI & GSTIN verification
    with 24-hour Redis caching and local format/checksum guardrails.
    """

    def __init__(self) -> None:
        self._mem_cache: dict[str, tuple[float, str]] = {}

    async def _get_cached(self, key: str) -> Optional[dict]:
        redis = await get_redis()
        if redis is not None:
            raw = await redis.get(key)
            return json.loads(raw) if raw else None
        entry = self._mem_cache.get(key)
        if not entry:
            return None
        exp, raw = entry
        if time.time() >= exp:
            self._mem_cache.pop(key, None)
            return None
        return json.loads(raw)

    async def _set_cached(self, key: str, payload: dict) -> None:
        raw = json.dumps(payload)
        redis = await get_redis()
        if redis is not None:
            await redis.set(key, raw, ex=settings.VERIFICATION_CACHE_TTL_SECONDS)
            return
        self._mem_cache[key] = (time.time() + settings.VERIFICATION_CACHE_TTL_SECONDS, raw)

    def clear_cache(self) -> None:
        self._mem_cache.clear()

    async def _call_provider(self, kind: str, identifier: str) -> tuple[bool, Optional[str], str]:
        provider = settings.VERIFICATION_PROVIDER
        if provider == "mock" or not settings.VERIFICATION_API_KEY:
            return True, f"Verified {kind.upper()} Partner ({identifier[-4:]})", "mock"

        async with httpx.AsyncClient(timeout=8.0) as client:
            if provider == "sandbox":
                url = (
                    "https://api.sandbox.co.in/gst/compliance/public/gstin/search"
                    if kind == "gstin"
                    else "https://api.sandbox.co.in/foscos/fssai/verify"
                )
                resp = await client.post(
                    url,
                    headers={
                        "x-api-key": settings.VERIFICATION_API_KEY,
                        "x-api-secret": settings.VERIFICATION_API_SECRET or "",
                        "x-api-version": "1.0",
                    },
                    json={"gstin" if kind == "gstin" else "license_no": identifier},
                )
            else:  # surepass
                url = (
                    "https://kyc-api.surepass.io/api/v1/corporate/gstin"
                    if kind == "gstin"
                    else "https://kyc-api.surepass.io/api/v1/fssai/verify"
                )
                resp = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {settings.VERIFICATION_API_KEY}"},
                    json={"id_number": identifier},
                )

        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"{provider.title()} {kind.upper()} verification rejected ({resp.status_code}).",
            )
        body = resp.json()
        data = body.get("data") or {}
        valid = bool(data.get("active", True))
        entity_name = data.get("tradeNam") or data.get("legal_name") or data.get("company_name")
        return valid, entity_name, provider

    async def verify_fssai(self, fssai_license: str) -> VerificationOutcome:
        clean = fssai_license.strip()
        if not FSSAI_PATTERN.fullmatch(clean):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Enter a valid 14-digit numeric FSSAI license number.",
            )

        cache_key = f"verify:fssai:{clean}"
        cached = await self._get_cached(cache_key)
        if cached:
            return VerificationOutcome(
                valid=cached["valid"],
                identifier=clean,
                provider=cached["provider"],
                entity_name=cached.get("entity_name"),
                message=f"FoSCoS Validated: Active FSSAI License ({clean})",
                cached=True,
            )

        valid, entity_name, provider = await self._call_provider("fssai", clean)
        if not valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"FSSAI license {clean} is inactive or invalid.",
            )

        await self._set_cached(cache_key, {"valid": True, "provider": provider, "entity_name": entity_name})
        return VerificationOutcome(
            valid=True,
            identifier=clean,
            provider=provider,
            entity_name=entity_name,
            message=f"FoSCoS Validated: Active FSSAI License ({clean})",
            cached=False,
        )

    async def verify_gstin(self, gstin: str, city: Optional[str] = None) -> VerificationOutcome:
        clean = validate_gstin_format_and_state(gstin, city=city)
        cache_key = f"verify:gstin:{clean}"
        cached = await self._get_cached(cache_key)
        if cached:
            return VerificationOutcome(
                valid=cached["valid"],
                identifier=clean,
                provider=cached["provider"],
                entity_name=cached.get("entity_name"),
                message=f"GSTIN Verified ({clean})",
                cached=True,
            )

        valid, entity_name, provider = await self._call_provider("gstin", clean)
        if not valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"GSTIN {clean} is inactive or invalid.",
            )

        await self._set_cached(cache_key, {"valid": True, "provider": provider, "entity_name": entity_name})
        return VerificationOutcome(
            valid=True,
            identifier=clean,
            provider=provider,
            entity_name=entity_name,
            message=f"GSTIN Verified ({clean})",
            cached=False,
        )


verification_client = PartnerVerificationClient()
