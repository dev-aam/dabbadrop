import json
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from src.moderation.models import AuditLog


async def record_audit_log(
    db: AsyncSession,
    *,
    actor_id: Optional[int],
    action: str,
    entity_type: str,
    entity_id: str | int,
    message: str,
    extra: Optional[dict[str, Any]] = None,
) -> AuditLog:
    payload = {"message": message}
    if extra:
        payload.update(extra)
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        metadata_json=json.dumps(payload),
    )
    db.add(entry)
    return entry
