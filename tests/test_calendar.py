from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from ai_chief_of_staff.api import routes
from ai_chief_of_staff.integrations import calendar as calendar_module
from ai_chief_of_staff.integrations.calendar import (
    CalendarAPIError,
    CalendarAuthenticationError,
    CalendarEvent,
    _format_event,
    list_calendar_events,
)

# ---------------------------------------------------------------------
# Mock Google Calendar service
# ---------------------------------------------------------------------


class FakeCalendarRequest:
    """Mock Google Calendar API request."""

    def __init__(self, response: dict):
        self.response = response

    def execute(self):
        return self.response


class FakeEventsResource:
    """Mock Google Calendar events resource."""

    def __init__(self, response: dict):
        self.response = response
        self.request_params = None

    def list(self, **kwargs):
        self.request_params = kwargs
        return FakeCalendarRequest(self.response)


class FakeCalendarService:
    """Mock Google Calendar API service."""

    def __init__(self, response: dict):
        self.events_resource = FakeEventsResource(response)

    def events(self):
        return self.events_resource


# ---------------------------------------------------------------------
# Event formatting tests
# ---------------------------------------------------------------------


def test_format_timed_calendar_event():
    event = {
        "id": "event-123",
        "summary": "Team meeting",
        "description": "Discuss project progress",
        "location": "Lagos",
        "start": {
            "dateTime": "2026-12-20T10:00:00+01:00",
            "timeZone": "Africa/Lagos",
        },
        "end": {
            "dateTime": "2026-12-20T11:00:00+01:00",
            "timeZone": "Africa/Lagos",
        },
        "htmlLink": "https://calendar.google.com/event",
        "status": "confirmed",
    }

    result = _format_event(event)

    assert result.id == "event-123"
    assert result.summary == "Team meeting"
    assert result.description == "Discuss project progress"
    assert result.location == "Lagos"
    assert result.start == "2026-12-20T10:00:00+01:00"
    assert result.end == "2026-12-20T11:00:00+01:00"
    assert result.all_day is False
    assert result.timezone == "Africa/Lagos"
    assert result.html_link == "https://calendar.google.com/event"
    assert result.status == "confirmed"


def test_format_all_day_calendar_event():
    event = {
        "id": "event-456",
        "summary": "Public holiday",
        "start": {
            "date": "2026-12-25",
        },
        "end": {
            "date": "2026-12-26",
        },
    }

    result = _format_event(event)

    assert result.id == "event-456"
    assert result.summary == "Public holiday"
    assert result.start == "2026-12-25"
    assert result.end == "2026-12-26"
    assert result.all_day is True
    assert result.timezone is None


def test_format_event_with_missing_optional_fields():
    event = {
        "id": "event-789",
    }

    result = _format_event(event)

    assert result.id == "event-789"
    assert result.summary == "(No title)"
    assert result.description is None
    assert result.location is None
    assert result.start is None
    assert result.end is None
    assert result.all_day is False


# ---------------------------------------------------------------------
# Calendar event retrieval tests
# ---------------------------------------------------------------------


def test_list_calendar_events_returns_events(monkeypatch):
    response = {
        "items": [
            {
                "id": "event-123",
                "summary": "Team meeting",
                "start": {
                    "dateTime": "2026-12-20T10:00:00+01:00",
                    "timeZone": "Africa/Lagos",
                },
                "end": {
                    "dateTime": "2026-12-20T11:00:00+01:00",
                    "timeZone": "Africa/Lagos",
                },
            }
        ]
    }

    service = FakeCalendarService(response)

    monkeypatch.setattr(
        calendar_module,
        "get_calendar_service",
        lambda: service,
    )

    start = datetime(2026, 12, 20, 0, 0, tzinfo=UTC)
    end = datetime(2026, 12, 21, 0, 0, tzinfo=UTC)

    events = list_calendar_events(
        max_results=10,
        time_min=start,
        time_max=end,
    )

    assert len(events) == 1
    assert isinstance(events[0], CalendarEvent)
    assert events[0].summary == "Team meeting"

    params = service.events_resource.request_params

    assert params["calendarId"] == "primary"
    assert params["maxResults"] == 10
    assert params["singleEvents"] is True
    assert params["orderBy"] == "startTime"
    assert params["timeMin"] == start.isoformat()
    assert params["timeMax"] == end.isoformat()


def test_list_calendar_events_returns_empty_list(monkeypatch):
    service = FakeCalendarService({"items": []})

    monkeypatch.setattr(
        calendar_module,
        "get_calendar_service",
        lambda: service,
    )

    events = list_calendar_events(
        time_min=datetime(2026, 12, 20, tzinfo=UTC),
    )

    assert events == []


# ---------------------------------------------------------------------
# Input validation tests
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "max_results",
    [0, -1, 2501],
)
def test_list_calendar_events_rejects_invalid_max_results(
    max_results,
):
    with pytest.raises(ValueError, match="max_results"):
        list_calendar_events(max_results=max_results)


def test_list_calendar_events_rejects_naive_time_min():
    naive_datetime = datetime(2026, 12, 20, 10, 0)

    with pytest.raises(
        ValueError,
        match="time_min must be timezone-aware",
    ):
        list_calendar_events(time_min=naive_datetime)


def test_list_calendar_events_rejects_naive_time_max():
    start = datetime(2026, 12, 20, tzinfo=UTC)
    end = datetime(2026, 12, 21)

    with pytest.raises(
        ValueError,
        match="time_max must be timezone-aware",
    ):
        list_calendar_events(
            time_min=start,
            time_max=end,
        )


def test_list_calendar_events_rejects_invalid_date_range():
    start = datetime(2026, 12, 21, tzinfo=UTC)
    end = datetime(2026, 12, 20, tzinfo=UTC)

    with pytest.raises(
        ValueError,
        match="time_max must be later",
    ):
        list_calendar_events(
            time_min=start,
            time_max=end,
        )


# ---------------------------------------------------------------------
# FastAPI endpoint tests
# ---------------------------------------------------------------------


@pytest.fixture
def calendar_client(monkeypatch):
    """Create a test client with a configured API key."""

    monkeypatch.setattr(
        routes.settings,
        "GMAIL_API_KEY",
        SecretStr("calendar-test-key"),
    )

    app = FastAPI()
    app.include_router(routes.router)

    return TestClient(app)


def test_calendar_endpoint_returns_events(
    calendar_client,
    monkeypatch,
):
    events = [
        CalendarEvent(
            id="event-123",
            summary="Team meeting",
            description="Project discussion",
            location="Lagos",
            start="2026-12-20T10:00:00+01:00",
            end="2026-12-20T11:00:00+01:00",
            all_day=False,
            timezone="Africa/Lagos",
            html_link="https://calendar.google.com/event",
            status="confirmed",
        )
    ]

    mocked_function = Mock(return_value=events)

    monkeypatch.setattr(
        routes,
        "list_calendar_events",
        mocked_function,
    )

    response = calendar_client.get(
        "/calendar/events",
        headers={"X-Gmail-API-Key": "calendar-test-key"},
    )

    assert response.status_code == 200

    body = response.json()

    assert body["count"] == 1
    assert len(body["events"]) == 1
    assert body["events"][0]["id"] == "event-123"
    assert body["events"][0]["summary"] == "Team meeting"

    mocked_function.assert_called_once()


def test_calendar_endpoint_rejects_missing_api_key(
    calendar_client,
):
    response = calendar_client.get("/calendar/events")

    assert response.status_code == 401


def test_calendar_endpoint_rejects_invalid_api_key(
    calendar_client,
):
    response = calendar_client.get(
        "/calendar/events",
        headers={"X-Gmail-API-Key": "wrong-key"},
    )

    assert response.status_code == 401


def test_calendar_endpoint_returns_503_on_authentication_error(
    calendar_client,
    monkeypatch,
):
    def raise_authentication_error(*args, **kwargs):
        raise CalendarAuthenticationError("Authentication failed.")

    monkeypatch.setattr(
        routes,
        "list_calendar_events",
        raise_authentication_error,
    )

    response = calendar_client.get(
        "/calendar/events",
        headers={"X-Gmail-API-Key": "calendar-test-key"},
    )

    assert response.status_code == 503
    assert "Calendar authentication" in response.json()["detail"]


def test_calendar_endpoint_returns_502_on_api_error(
    calendar_client,
    monkeypatch,
):
    def raise_api_error(*args, **kwargs):
        raise CalendarAPIError("Google API failed.")

    monkeypatch.setattr(
        routes,
        "list_calendar_events",
        raise_api_error,
    )

    response = calendar_client.get(
        "/calendar/events",
        headers={"X-Gmail-API-Key": "calendar-test-key"},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == ("Unable to retrieve Google Calendar events.")


def test_calendar_endpoint_rejects_invalid_result_limit(
    calendar_client,
):
    response = calendar_client.get(
        "/calendar/events?max_results=3000",
        headers={"X-Gmail-API-Key": "calendar-test-key"},
    )

    assert response.status_code == 422


def test_calendar_endpoint_rejects_naive_datetime(
    calendar_client,
):
    response = calendar_client.get(
        "/calendar/events?time_min=2026-12-20T10:00:00",
        headers={"X-Gmail-API-Key": "calendar-test-key"},
    )

    assert response.status_code == 422
