
import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_chief_of_staff.database.models import ApprovalAction


class ApprovalError(Exception):
    """Base exception for approval workflow errors."""


class ActionNotFoundError(ApprovalError):
    """Raised when an approval action does not exist."""


class InvalidActionStateError(ApprovalError):
    """Raised when an action cannot transition to the requested state."""


class ActionExpiredError(ApprovalError):
    """Raised when an approval action has expired."""


class PayloadIntegrityError(ApprovalError):
    """Raised when an action payload has changed."""


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def normalize_utc(value: datetime) -> datetime:
    """
    Normalize a datetime to timezone-aware UTC.

    SQLite may return naive datetimes even when the SQLAlchemy
    column is configured with timezone=True. In that case,
    the stored value is interpreted as UTC.
    """
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)

    return value.astimezone(UTC)


def calculate_payload_hash(payload: dict[str, Any]) -> str:
    """Generate a deterministic SHA-256 hash for a JSON payload."""
    if not isinstance(payload, dict):
        raise TypeError("Payload must be a dictionary.")

    try:
        canonical_payload = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "Payload must contain valid JSON data."
        ) from exc

    return hashlib.sha256(
        canonical_payload.encode("utf-8")
    ).hexdigest()


async def create_approval_action(
    session: AsyncSession,
    action_type: str,
    payload: dict[str, Any],
    ttl_minutes: int = 30,
) -> ApprovalAction:
    """Create a pending action that requires user approval."""
    if not isinstance(action_type, str) or not action_type.strip():
        raise ValueError("Action type cannot be empty.")

    if not isinstance(payload, dict):
        raise TypeError("Payload must be a dictionary.")

    if isinstance(ttl_minutes, bool) or not isinstance(ttl_minutes, int):
        raise TypeError("TTL must be an integer.")

    if ttl_minutes <= 0:
        raise ValueError("TTL must be greater than zero.")

    payload_hash = calculate_payload_hash(payload)
    now = utc_now()

    action = ApprovalAction(
        action_type=action_type.strip(),
        payload=payload,
        payload_sha256=payload_hash,
        status="pending",
        created_at=now,
        expires_at=now + timedelta(minutes=ttl_minutes),
    )

    session.add(action)
    await session.commit()
    await session.refresh(action)

    return action


async def get_approval_action(
    session: AsyncSession,
    action_id: uuid.UUID,
) -> ApprovalAction:
    """Retrieve an approval action by its UUID."""
    action = await session.get(ApprovalAction, action_id)

    if action is None:
        raise ActionNotFoundError(
            f"Approval action {action_id} was not found."
        )

    return action


async def approve_action(
    session: AsyncSession,
    action_id: uuid.UUID,
) -> ApprovalAction:
    """Approve a pending action if it has not expired or changed."""
    result = await session.execute(
        select(ApprovalAction)
        .where(ApprovalAction.id == action_id)
        .with_for_update()
    )

    action = result.scalar_one_or_none()

    if action is None:
        raise ActionNotFoundError(
            f"Approval action {action_id} was not found."
        )

    if action.status != "pending":
        raise InvalidActionStateError(
            f"Cannot approve an action with status '{action.status}'."
        )

    now = utc_now()
    expires_at = normalize_utc(action.expires_at)

    if expires_at <= now:
        action.status = "expired"
        await session.commit()

        raise ActionExpiredError(
            "This approval request has expired."
        )

    actual_hash = calculate_payload_hash(action.payload)

    if actual_hash != action.payload_sha256:
        action.status = "rejected"
        action.decided_at = now
        await session.commit()

        raise PayloadIntegrityError(
            "The action payload has changed. Approval was blocked."
        )

    action.status = "approved"
    action.decided_at = now

    await session.commit()
    await session.refresh(action)

    return action


async def reject_action(
    session: AsyncSession,
    action_id: uuid.UUID,
) -> ApprovalAction:
    """Reject a pending or approved action."""
    result = await session.execute(
        select(ApprovalAction)
        .where(ApprovalAction.id == action_id)
        .with_for_update()
    )

    action = result.scalar_one_or_none()

    if action is None:
        raise ActionNotFoundError(
            f"Approval action {action_id} was not found."
        )

    if action.status not in {"pending", "approved"}:
        raise InvalidActionStateError(
            f"Cannot reject an action with status '{action.status}'."
        )

    action.status = "rejected"
    action.decided_at = utc_now()

    await session.commit()
    await session.refresh(action)

    return action


async def claim_action_for_execution(
    session: AsyncSession,
    action_id: uuid.UUID,
) -> ApprovalAction:
    """
    Atomically claim an approved action before external execution.

    The executing status prevents another request from claiming
    the same action while the first request is processing it.
    """
    result = await session.execute(
        select(ApprovalAction)
        .where(ApprovalAction.id == action_id)
        .with_for_update()
    )

    action = result.scalar_one_or_none()

    if action is None:
        raise ActionNotFoundError(
            f"Approval action {action_id} was not found."
        )

    if action.status != "approved":
        raise InvalidActionStateError(
            f"Cannot execute an action with status '{action.status}'."
        )

    now = utc_now()
    expires_at = normalize_utc(action.expires_at)

    if expires_at <= now:
        action.status = "expired"
        await session.commit()

        raise ActionExpiredError(
            "This approval request has expired."
        )

    actual_hash = calculate_payload_hash(action.payload)

    if actual_hash != action.payload_sha256:
        action.status = "rejected"
        action.decided_at = now
        await session.commit()

        raise PayloadIntegrityError(
            "The action payload has changed. Execution was blocked."
        )

    action.status = "executing"
    action.execution_started_at = now

    await session.commit()
    await session.refresh(action)

    return action


async def mark_action_executed(
    session: AsyncSession,
    action_id: uuid.UUID,
) -> ApprovalAction:
    """Mark a successfully completed external action as executed."""
    result = await session.execute(
        select(ApprovalAction)
        .where(ApprovalAction.id == action_id)
        .with_for_update()
    )

    action = result.scalar_one_or_none()

    if action is None:
        raise ActionNotFoundError(
            f"Approval action {action_id} was not found."
        )

    if action.status != "executing":
        raise InvalidActionStateError(
            f"Cannot complete an action with status '{action.status}'."
        )

    action.status = "executed"
    action.executed_at = utc_now()

    await session.commit()
    await session.refresh(action)

    return action
