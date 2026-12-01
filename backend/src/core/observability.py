import json
import logging
import time
import uuid
from typing import Any, Optional

import jwt
import sentry_sdk
from fastapi import Request
from sentry_sdk.integrations.arq import ArqIntegration
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.starlette import StarletteIntegration

from src.core.config import settings
from src.core.security import decode_access_token, utc_now

SENSITIVE_KEYS = {
    "authorization",
    "cookie",
    "set-cookie",
    "x-razorpay-signature",
    "password",
    "new_password",
    "otp",
    "phone",
    "email",
    "kyc_reference_hash",
    "selfie_url",
    "share_phrase",
    "offline_xml",
    "refresh_token",
}


def _scrub_dict(obj: Any) -> Any:
    if isinstance(obj, dict):
        cleaned = {}
        for k, v in obj.items():
            if str(k).lower() in SENSITIVE_KEYS:
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = _scrub_dict(v)
        return cleaned
    if isinstance(obj, list):
        return [_scrub_dict(item) for item in obj]
    return obj


def scrub_sentry_event(event: dict[str, Any], _hint: dict[str, Any]) -> dict[str, Any]:
    """Strip Authorization headers, cookies, phone numbers, and KYC fields before sending to Sentry."""
    req = event.get("request")
    if isinstance(req, dict):
        if "headers" in req:
            req["headers"] = _scrub_dict(req["headers"])
        if "cookies" in req:
            req["cookies"] = "[REDACTED]"
        if "data" in req:
            req["data"] = _scrub_dict(req["data"])
    if "user" in event and isinstance(event["user"], dict):
        event["user"] = {"id": event["user"].get("id")}
    if "extra" in event:
        event["extra"] = _scrub_dict(event["extra"])
    return event


def init_sentry() -> bool:
    if not settings.SENTRY_DSN:
        return False
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.APP_ENV,
        traces_sample_rate=settings.SENTRY_TRACES_SAMPLE_RATE,
        send_default_pii=False,
        before_send=scrub_sentry_event,
        integrations=[
            StarletteIntegration(),
            FastApiIntegration(),
            ArqIntegration(),
        ],
    )
    return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": utc_now().isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for attr in ("request_id", "method", "path", "status_code", "latency_ms", "user_id"):
            val = getattr(record, attr, None)
            if val is not None:
                payload[attr] = val
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_json_logging() -> logging.Logger:
    logger = logging.getLogger("dabbadrop")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def extract_user_id_from_request(request: Request) -> Optional[str]:
    auth_header = request.headers.get("authorization", "")
    if not auth_header.lower().startswith("bearer "):
        return None
    token = auth_header.split(" ", 1)[1].strip()
    try:
        payload = decode_access_token(token)
        return str(payload.get("sub")) if payload.get("sub") else None
    except (jwt.PyJWTError, ValueError):
        return None


async def request_logging_middleware(request: Request, call_next, logger: logging.Logger):
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    request.state.request_id = request_id
    start = time.perf_counter()
    user_id = extract_user_id_from_request(request)

    response = await call_next(request)
    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    response.headers["X-Request-ID"] = request_id

    logger.info(
        "http_request",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "latency_ms": latency_ms,
            "user_id": user_id,
        },
    )
    return response
