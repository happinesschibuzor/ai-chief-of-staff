from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from ai_chief_of_staff.context.builder import build_assistant_context
from ai_chief_of_staff.integrations import calendar as calendar_integration
from ai_chief_of_staff.integrations import gmail as gmail_integration
from ai_chief_of_staff.learning import service as learning_service


@pytest.mark.asyncio
async def test_build_assistant_context_includes_all_sources(monkeypatch):
    email = SimpleNamespace(
        sender="alice@example.com",
        recipient="user@example.com",
        subject="Project update",
        date="2026-12-17",
        snippet="Project progress",
        body="The project is progressing well.",
    )

    event = SimpleNamespace(
        summary="Team meeting",
        start="2026-12-18T10:00:00+01:00",
        end="2026-12-18T11:00:00+01:00",
        timezone="Africa/Lagos",
        location="Lagos",
        description="Discuss project progress.",
        all_day=False,
        status="confirmed",
    )

    preference = SimpleNamespace(
        preference_key="communication_style",
        preference_value="Concise responses",
        confidence=0.85,
        evidence_count=4,
        source="explicit",
    )

    gmail_mock = Mock(return_value=[email])
    calendar_mock = Mock(return_value=[event])
    preferences_mock = AsyncMock(return_value=[preference])

    monkeypatch.setattr(
        gmail_integration,
        "list_inbox_messages",
        gmail_mock,
    )
    monkeypatch.setattr(
        calendar_integration,
        "list_calendar_events",
        calendar_mock,
    )
    monkeypatch.setattr(
        learning_service,
        "get_active_preferences",
        preferences_mock,
    )

    context = await build_assistant_context(session=object())

    assert "Recent Emails" in context
    assert "alice@example.com" in context
    assert "Project update" in context
    assert "The project is progressing well." in context

    assert "Upcoming Calendar Events" in context
    assert "Team meeting" in context
    assert "Discuss project progress." in context

    assert "Active User Preferences" in context
    assert "communication_style" in context
    assert "Concise responses" in context

    assert "untrusted data" in context.lower()

    gmail_mock.assert_called_once_with(max_results=10)

    calendar_mock.assert_called_once()
    calendar_kwargs = calendar_mock.call_args.kwargs

    assert calendar_kwargs["max_results"] == 50
    assert calendar_kwargs["time_max"] - calendar_kwargs["time_min"] == timedelta(
        days=7
    )

    preferences_mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_build_assistant_context_handles_empty_sources(monkeypatch):
    monkeypatch.setattr(
        gmail_integration,
        "list_inbox_messages",
        Mock(return_value=[]),
    )
    monkeypatch.setattr(
        calendar_integration,
        "list_calendar_events",
        Mock(return_value=[]),
    )
    monkeypatch.setattr(
        learning_service,
        "get_active_preferences",
        AsyncMock(return_value=[]),
    )

    context = await build_assistant_context(session=object())

    assert "No email context is currently available." in context
    assert "No upcoming calendar events are currently available." in context
    assert "No active user preferences are currently available." in context


@pytest.mark.asyncio
async def test_build_assistant_context_survives_source_failures(monkeypatch):
    gmail_mock = Mock(side_effect=RuntimeError("Gmail unavailable"))
    calendar_mock = Mock(side_effect=RuntimeError("Calendar unavailable"))
    preferences_mock = AsyncMock(side_effect=RuntimeError("Database unavailable"))

    monkeypatch.setattr(
        gmail_integration,
        "list_inbox_messages",
        gmail_mock,
    )
    monkeypatch.setattr(
        calendar_integration,
        "list_calendar_events",
        calendar_mock,
    )
    monkeypatch.setattr(
        learning_service,
        "get_active_preferences",
        preferences_mock,
    )

    context = await build_assistant_context(session=object())

    assert "Assistant Context" in context
    assert "No email context is currently available." in context
    assert "No upcoming calendar events are currently available." in context
    assert "No active user preferences are currently available." in context


@pytest.mark.asyncio
async def test_build_assistant_context_limits_email_and_event_text(monkeypatch):
    email = SimpleNamespace(
        sender="alice@example.com",
        recipient="user@example.com",
        subject="Long email",
        date="2026-12-17",
        snippet="Long message",
        body="A" * 4_000,
    )

    event = SimpleNamespace(
        summary="Long event",
        start="2026-12-18T10:00:00+01:00",
        end="2026-12-18T11:00:00+01:00",
        timezone="Africa/Lagos",
        location="Lagos",
        description="B" * 2_000,
        all_day=False,
        status="confirmed",
    )

    monkeypatch.setattr(
        gmail_integration,
        "list_inbox_messages",
        Mock(return_value=[email]),
    )
    monkeypatch.setattr(
        calendar_integration,
        "list_calendar_events",
        Mock(return_value=[event]),
    )
    monkeypatch.setattr(
        learning_service,
        "get_active_preferences",
        AsyncMock(return_value=[]),
    )

    context = await build_assistant_context(session=object())

    assert f"Body: {'A' * 3_000}..." in context
    assert f"Description: {'B' * 1_500}..." in context
