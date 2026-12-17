
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ai_chief_of_staff.approvals.service import (
    ActionExpiredError,
    InvalidActionStateError,
    PayloadIntegrityError,
    approve_action,
    calculate_payload_hash,
    claim_action_for_execution,
    create_approval_action,
    mark_action_executed,
    reject_action,
)
from ai_chief_of_staff.database.base import Base
from ai_chief_of_staff.database.models import ApprovalAction


@pytest.fixture
async def db_session():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:"
    )

    async with engine.begin() as connection:
        await connection.run_sync(
            lambda sync_connection: Base.metadata.create_all(
                sync_connection,
                tables=[ApprovalAction.__table__],
            )
        )

    session_factory = async_sessionmaker(
        engine,
        expire_on_commit=False,
    )

    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest.mark.asyncio
async def test_payload_hash_is_deterministic():
    first = {"subject": "Meeting", "recipient": "test@example.com"}
    second = {"recipient": "test@example.com", "subject": "Meeting"}

    assert calculate_payload_hash(first) == calculate_payload_hash(second)


@pytest.mark.asyncio
async def test_create_approval_action(db_session):
    action = await create_approval_action(
        db_session,
        action_type="gmail.create_draft",
        payload={"recipient": "test@example.com"},
    )

    assert action.status == "pending"
    assert len(action.payload_sha256) == 64
    assert action.expires_at > action.created_at


@pytest.mark.asyncio
async def test_approve_action(db_session):
    action = await create_approval_action(
        db_session,
        action_type="gmail.create_draft",
        payload={"recipient": "test@example.com"},
    )

    approved = await approve_action(db_session, action.id)

    assert approved.status == "approved"
    assert approved.decided_at is not None


@pytest.mark.asyncio
async def test_reject_action(db_session):
    action = await create_approval_action(
        db_session,
        action_type="gmail.create_draft",
        payload={"recipient": "test@example.com"},
    )

    rejected = await reject_action(db_session, action.id)

    assert rejected.status == "rejected"
    assert rejected.decided_at is not None


@pytest.mark.asyncio
async def test_expired_action_cannot_be_approved(db_session):
    action = await create_approval_action(
        db_session,
        action_type="gmail.create_draft",
        payload={"recipient": "test@example.com"},
    )

    action.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db_session.commit()

    with pytest.raises(ActionExpiredError):
        await approve_action(db_session, action.id)

    await db_session.refresh(action)
    assert action.status == "expired"


@pytest.mark.asyncio
async def test_modified_payload_cannot_be_approved(db_session):
    action = await create_approval_action(
        db_session,
        action_type="gmail.create_draft",
        payload={"recipient": "test@example.com"},
    )

    action.payload["recipient"] = "attacker@example.com"
    await db_session.commit()

    with pytest.raises(PayloadIntegrityError):
        await approve_action(db_session, action.id)

    await db_session.refresh(action)
    assert action.status == "rejected"


@pytest.mark.asyncio
async def test_approved_action_can_be_claimed_and_completed(db_session):
    action = await create_approval_action(
        db_session,
        action_type="gmail.create_draft",
        payload={"recipient": "test@example.com"},
    )

    await approve_action(db_session, action.id)

    claimed = await claim_action_for_execution(
        db_session,
        action.id,
    )

    assert claimed.status == "executing"
    assert claimed.execution_started_at is not None

    completed = await mark_action_executed(
        db_session,
        action.id,
    )

    assert completed.status == "executed"
    assert completed.executed_at is not None


@pytest.mark.asyncio
async def test_pending_action_cannot_be_claimed(db_session):
    action = await create_approval_action(
        db_session,
        action_type="gmail.create_draft",
        payload={"recipient": "test@example.com"},
    )

    with pytest.raises(InvalidActionStateError):
        await claim_action_for_execution(db_session, action.id)


@pytest.mark.asyncio
async def test_action_cannot_be_claimed_twice(db_session):
    action = await create_approval_action(
        db_session,
        action_type="gmail.create_draft",
        payload={"recipient": "test@example.com"},
    )

    await approve_action(db_session, action.id)
    await claim_action_for_execution(db_session, action.id)

    with pytest.raises(InvalidActionStateError):
        await claim_action_for_execution(db_session, action.id)
