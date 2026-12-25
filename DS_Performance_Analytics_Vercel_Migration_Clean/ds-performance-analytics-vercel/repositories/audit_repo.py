"""Immutable audit log repository helpers."""

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from models import AuditLog


def log_audit_event(
    session: Session,
    *,
    actor_user_id: int | None,
    entity_type: str,
    entity_id: int,
    action: str,
    old_value: dict[str, Any] | None = None,
    new_value: dict[str, Any] | None = None,
    reason: str | None = None,
) -> AuditLog:
    """Insert an immutable audit trail entry inside the active transaction."""
    entry = AuditLog(
        actor_user_id=actor_user_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        old_value_json=json.dumps(old_value, default=str) if old_value is not None else None,
        new_value_json=json.dumps(new_value, default=str) if new_value is not None else None,
        reason=reason,
    )
    session.add(entry)
    session.flush()
    return entry


def list_audit_logs(session: Session, limit: int = 100) -> list[dict[str, Any]]:
    """Return recent audit log entries with actor username."""
    stmt = (
        select(AuditLog)
        .options(joinedload(AuditLog.actor))
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
    )
    rows = session.scalars(stmt).all()
    return [
        {
            "id": row.id,
            "timestamp": row.created_at.strftime("%Y-%m-%d %H:%M:%S") if row.created_at else "",
            "actor": row.actor.username if row.actor else "System",
            "entity_type": row.entity_type,
            "entity_id": row.entity_id,
            "action": row.action,
            "old_value": row.old_value_json or "—",
            "new_value": row.new_value_json or "—",
            "reason": row.reason or "—",
        }
        for row in rows
    ]
