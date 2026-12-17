import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)

from ai_chief_of_staff.database.base import Base
from ai_chief_of_staff.database.models import (
    FeedbackEvent,
    UserPreference,
)
from ai_chief_of_staff.learning.service import (
    InvalidFeedbackError,
    InvalidPreferenceError,
    deactivate_preference,
    get_active_preferences,
    get_feedback_event,
    get_preference,
    list_feedback_events,
    record_feedback,
    record_preference_evidence,
    set_explicit_preference,
)


@pytest.fixture
async def db_session():
    """Create an isolated in-memory database for each test."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
    )

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine,
        expire_on_commit=False,
    )

    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest.mark.asyncio
async def test_record_feedback(db_session):
    event = await record_feedback(
        db_session,
        event_type="draft_edited",
        original_content="Hello, how are you?",
        revised_content="Hello, I hope you are doing well.",
        feedback_text="Use a more professional tone.",
    )

    assert event.id is not None
    assert event.event_type == "draft_edited"
    assert event.original_content == "Hello, how are you?"
    assert event.revised_content == (
        "Hello, I hope you are doing well."
    )
    assert event.feedback_text == (
        "Use a more professional tone."
    )


@pytest.mark.asyncio
async def test_feedback_requires_content(db_session):
    with pytest.raises(InvalidFeedbackError):
        await record_feedback(
            db_session,
            event_type="draft_edited",
        )


@pytest.mark.asyncio
async def test_get_feedback_event(db_session):
    created = await record_feedback(
        db_session,
        event_type="draft_approved",
        feedback_text="This version is good.",
    )

    retrieved = await get_feedback_event(
        db_session,
        created.id,
    )

    assert retrieved is not None
    assert retrieved.id == created.id


@pytest.mark.asyncio
async def test_list_feedback_events(db_session):
    await record_feedback(
        db_session,
        event_type="draft_approved",
        feedback_text="Approved.",
    )

    await record_feedback(
        db_session,
        event_type="draft_rejected",
        feedback_text="Too informal.",
    )

    events = await list_feedback_events(db_session)

    assert len(events) == 2


@pytest.mark.asyncio
async def test_filter_feedback_events_by_type(db_session):
    await record_feedback(
        db_session,
        event_type="draft_approved",
        feedback_text="Approved.",
    )

    await record_feedback(
        db_session,
        event_type="draft_rejected",
        feedback_text="Rejected.",
    )

    events = await list_feedback_events(
        db_session,
        event_type="draft_rejected",
    )

    assert len(events) == 1
    assert events[0].event_type == "draft_rejected"


@pytest.mark.asyncio
async def test_create_preference_from_feedback(db_session):
    preference = await record_preference_evidence(
        db_session,
        preference_key="email.tone",
        preference_value="professional",
    )

    assert preference.preference_key == "email.tone"
    assert preference.preference_value == "professional"
    assert preference.evidence_count == 1
    assert preference.confidence == 0.5
    assert preference.is_active is True


@pytest.mark.asyncio
async def test_repeated_preference_evidence_increases_confidence(
    db_session,
):
    first = await record_preference_evidence(
        db_session,
        preference_key="email.length",
        preference_value="concise",
    )

    first_confidence = first.confidence
    first_id = first.id

    second = await record_preference_evidence(
        db_session,
        preference_key="email.length",
        preference_value="concise",
    )

    assert second.id == first_id
    assert second.evidence_count == 2
    assert second.confidence > first_confidence


@pytest.mark.asyncio
async def test_conflicting_evidence_replaces_preference(
    db_session,
):
    await record_preference_evidence(
        db_session,
        preference_key="email.tone",
        preference_value="casual",
    )

    updated = await record_preference_evidence(
        db_session,
        preference_key="email.tone",
        preference_value="professional",
    )

    assert updated.preference_value == "professional"
    assert updated.evidence_count == 1
    assert updated.confidence == 0.5


@pytest.mark.asyncio
async def test_explicit_preference_overrides_learned_preference(
    db_session,
):
    await record_preference_evidence(
        db_session,
        preference_key="email.tone",
        preference_value="casual",
    )

    preference = await set_explicit_preference(
        db_session,
        preference_key="email.tone",
        preference_value="formal",
    )

    assert preference.preference_value == "formal"
    assert preference.confidence == 1.0
    assert preference.evidence_count == 1
    assert preference.source == "explicit_user"


@pytest.mark.asyncio
async def test_get_preference(db_session):
    await record_preference_evidence(
        db_session,
        preference_key="email.greeting",
        preference_value="Hello",
    )

    preference = await get_preference(
        db_session,
        "email.greeting",
    )

    assert preference is not None
    assert preference.preference_value == "Hello"


@pytest.mark.asyncio
async def test_get_active_preferences(db_session):
    await record_preference_evidence(
        db_session,
        preference_key="email.tone",
        preference_value="professional",
    )

    await record_preference_evidence(
        db_session,
        preference_key="email.length",
        preference_value="concise",
    )

    preferences = await get_active_preferences(db_session)

    assert len(preferences) == 2


@pytest.mark.asyncio
async def test_deactivate_preference(db_session):
    await record_preference_evidence(
        db_session,
        preference_key="email.tone",
        preference_value="professional",
    )

    preference = await deactivate_preference(
        db_session,
        "email.tone",
    )

    assert preference is not None
    assert preference.is_active is False

    active_preferences = await get_active_preferences(db_session)

    assert len(active_preferences) == 0


@pytest.mark.asyncio
async def test_deactivate_missing_preference(db_session):
    result = await deactivate_preference(
        db_session,
        "email.unknown",
    )

    assert result is None


@pytest.mark.asyncio
async def test_invalid_preference_value(db_session):
    with pytest.raises(InvalidPreferenceError):
        await record_preference_evidence(
            db_session,
            preference_key="email.tone",
            preference_value=" ",
        )


@pytest.mark.asyncio
async def test_preference_is_persisted(db_session):
    await record_preference_evidence(
        db_session,
        preference_key="email.signature",
        preference_value="Best regards",
    )

    result = await db_session.scalars(
        select(UserPreference).where(
            UserPreference.preference_key == "email.signature"
        )
    )

    preference = result.one()

    assert preference.preference_value == "Best regards"


@pytest.mark.asyncio
async def test_feedback_is_persisted(db_session):
    await record_feedback(
        db_session,
        event_type="explicit_feedback",
        feedback_text="Keep responses concise.",
    )

    result = await db_session.scalars(
        select(FeedbackEvent)
    )

    events = result.all()

    assert len(events) == 1
    assert events[0].feedback_text == "Keep responses concise."