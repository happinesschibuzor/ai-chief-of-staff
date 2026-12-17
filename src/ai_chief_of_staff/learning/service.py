import math
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_chief_of_staff.database.models import (
    FeedbackEvent,
    UserPreference,
)


class LearningServiceError(Exception):
    """Base exception for learning service errors."""


class InvalidFeedbackError(LearningServiceError):
    """Raised when feedback data is invalid."""


class InvalidPreferenceError(LearningServiceError):
    """Raised when preference data is invalid."""


def _validate_text(
    value: str | None,
    field_name: str,
    *,
    required: bool = False,
    max_length: int | None = None,
) -> str | None:
    """Validate and normalize a text field."""
    if value is None:
        if required:
            raise ValueError(f"{field_name} is required.")
        return None

    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be a string.")

    normalized = value.strip()

    if required and not normalized:
        raise ValueError(f"{field_name} cannot be empty.")

    if max_length is not None and len(normalized) > max_length:
        raise ValueError(
            f"{field_name} cannot exceed {max_length} characters."
        )

    return normalized or None


def _validate_confidence(confidence: float) -> float:
    """Validate a confidence value between zero and one."""
    if isinstance(confidence, bool) or not isinstance(
        confidence,
        (int, float),
    ):
        raise TypeError("Confidence must be a number.")

    confidence = float(confidence)

    if not math.isfinite(confidence) or not 0 <= confidence <= 1:
        raise ValueError("Confidence must be between 0 and 1.")

    return confidence


async def record_feedback(
    session: AsyncSession,
    *,
    event_type: str,
    original_content: str | None = None,
    revised_content: str | None = None,
    feedback_text: str | None = None,
) -> FeedbackEvent:
    """
    Store a user feedback event.

    Examples:
    - draft_edited
    - draft_approved
    - draft_rejected
    - explicit_feedback
    """
    try:
        event_type = _validate_text(
            event_type,
            "event_type",
            required=True,
            max_length=100,
        )

        original_content = _validate_text(
            original_content,
            "original_content",
        )

        revised_content = _validate_text(
            revised_content,
            "revised_content",
        )

        feedback_text = _validate_text(
            feedback_text,
            "feedback_text",
        )

        if not any(
            (
                original_content,
                revised_content,
                feedback_text,
            )
        ):
            raise ValueError(
                "At least one feedback content field is required."
            )

        event = FeedbackEvent(
            event_type=event_type,
            original_content=original_content,
            revised_content=revised_content,
            feedback_text=feedback_text,
        )

        session.add(event)
        await session.commit()
        await session.refresh(event)

        return event

    except (TypeError, ValueError) as exc:
        await session.rollback()
        raise InvalidFeedbackError(str(exc)) from exc

    except Exception:
        await session.rollback()
        raise


async def get_feedback_event(
    session: AsyncSession,
    event_id: Any,
) -> FeedbackEvent | None:
    """Retrieve one feedback event by its ID."""
    return await session.get(FeedbackEvent, event_id)


async def list_feedback_events(
    session: AsyncSession,
    *,
    limit: int = 50,
    offset: int = 0,
    event_type: str | None = None,
) -> list[FeedbackEvent]:
    """Retrieve feedback events, newest first."""
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise TypeError("limit must be an integer.")

    if isinstance(offset, bool) or not isinstance(offset, int):
        raise TypeError("offset must be an integer.")

    if not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200.")

    if offset < 0:
        raise ValueError("offset cannot be negative.")

    statement = select(FeedbackEvent)

    if event_type is not None:
        event_type = _validate_text(
            event_type,
            "event_type",
            required=True,
            max_length=100,
        )
        statement = statement.where(
            FeedbackEvent.event_type == event_type
        )

    statement = (
        statement
        .order_by(FeedbackEvent.created_at.desc())
        .offset(offset)
        .limit(limit)
    )

    result = await session.scalars(statement)
    return list(result.all())


async def record_preference_evidence(
    session: AsyncSession,
    *,
    preference_key: str,
    preference_value: str,
    source: str = "user_feedback",
) -> UserPreference:
    """
    Record evidence supporting a preference.

    Repeated evidence for the same value increases evidence_count
    and confidence.

    Conflicting evidence replaces the current value and resets
    the evidence count. It does not silently combine conflicting
    preferences.
    """
    try:
        preference_key = _validate_text(
            preference_key,
            "preference_key",
            required=True,
            max_length=150,
        )

        preference_value = _validate_text(
            preference_value,
            "preference_value",
            required=True,
        )

        source = _validate_text(
            source,
            "source",
            required=True,
            max_length=50,
        )

        statement = select(UserPreference).where(
            UserPreference.preference_key == preference_key
        )

        result = await session.scalars(statement)
        preference = result.one_or_none()

        if preference is None:
            preference = UserPreference(
                preference_key=preference_key,
                preference_value=preference_value,
                evidence_count=1,
                confidence=0.5,
                source=source,
                is_active=True,
            )
            session.add(preference)

        elif preference.preference_value == preference_value:
            preference.evidence_count += 1

            # Confidence increases with repeated consistent evidence.
            preference.confidence = min(
    0.95,
    0.5 + 0.45 * (
        1 - math.exp(-(preference.evidence_count - 1) / 3)
    ),
)

            preference.source = source
            preference.is_active = True

        else:
            # New conflicting evidence replaces the previous value.
            preference.preference_value = preference_value
            preference.evidence_count = 1
            preference.confidence = 0.5
            preference.source = source
            preference.is_active = True

        await session.commit()
        await session.refresh(preference)

        return preference

    except (TypeError, ValueError) as exc:
        await session.rollback()
        raise InvalidPreferenceError(str(exc)) from exc

    except Exception:
        await session.rollback()
        raise


async def set_explicit_preference(
    session: AsyncSession,
    *,
    preference_key: str,
    preference_value: str,
) -> UserPreference:
    """
    Save a preference explicitly supplied by the user.

    Explicit preferences receive confidence 1.0 and override
    feedback-derived values.
    """
    try:
        preference_key = _validate_text(
            preference_key,
            "preference_key",
            required=True,
            max_length=150,
        )

        preference_value = _validate_text(
            preference_value,
            "preference_value",
            required=True,
        )

        statement = select(UserPreference).where(
            UserPreference.preference_key == preference_key
        )

        result = await session.scalars(statement)
        preference = result.one_or_none()

        if preference is None:
            preference = UserPreference(
                preference_key=preference_key,
                preference_value=preference_value,
                evidence_count=1,
                confidence=1.0,
                source="explicit_user",
                is_active=True,
            )
            session.add(preference)

        else:
            preference.preference_value = preference_value
            preference.evidence_count = 1
            preference.confidence = 1.0
            preference.source = "explicit_user"
            preference.is_active = True

        await session.commit()
        await session.refresh(preference)

        return preference

    except (TypeError, ValueError) as exc:
        await session.rollback()
        raise InvalidPreferenceError(str(exc)) from exc

    except Exception:
        await session.rollback()
        raise


async def get_preference(
    session: AsyncSession,
    preference_key: str,
) -> UserPreference | None:
    """Retrieve a preference by key."""
    preference_key = _validate_text(
        preference_key,
        "preference_key",
        required=True,
        max_length=150,
    )

    statement = select(UserPreference).where(
        UserPreference.preference_key == preference_key
    )

    result = await session.scalars(statement)
    return result.one_or_none()


async def get_active_preferences(
    session: AsyncSession,
) -> list[UserPreference]:
    """Retrieve all active preferences."""
    statement = (
        select(UserPreference)
        .where(UserPreference.is_active.is_(True))
        .order_by(UserPreference.preference_key.asc())
    )

    result = await session.scalars(statement)
    return list(result.all())


async def deactivate_preference(
    session: AsyncSession,
    preference_key: str,
) -> UserPreference | None:
    """Deactivate a preference without deleting its history."""
    try:
        preference_key = _validate_text(
            preference_key,
            "preference_key",
            required=True,
            max_length=150,
        )

        statement = select(UserPreference).where(
            UserPreference.preference_key == preference_key
        )

        result = await session.scalars(statement)
        preference = result.one_or_none()

        if preference is None:
            return None

        preference.is_active = False

        await session.commit()
        await session.refresh(preference)

        return preference

    except (TypeError, ValueError) as exc:
        await session.rollback()
        raise InvalidPreferenceError(str(exc)) from exc

    except Exception:
        await session.rollback()
        raise