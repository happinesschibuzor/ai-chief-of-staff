import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from ai_chief_of_staff.config import get_settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------

CALENDAR_READONLY_SCOPE = "https://www.googleapis.com/auth/calendar.readonly"

CALENDAR_SCOPES = [CALENDAR_READONLY_SCOPE]

CALENDAR_TOKEN_FILE = "credentials/calendar_token.json"


# ---------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------


class CalendarIntegrationError(Exception):
    """Base exception for Google Calendar integration errors."""


class CalendarAuthenticationError(CalendarIntegrationError):
    """Raised when Google Calendar authentication fails."""


class CalendarAPIError(CalendarIntegrationError):
    """Raised when a Google Calendar API request fails."""


# ---------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------


@dataclass
class CalendarEvent:
    """Normalized Google Calendar event."""

    id: str
    summary: str
    description: str | None
    location: str | None
    start: str | None
    end: str | None
    all_day: bool
    timezone: str | None
    html_link: str | None
    status: str | None


# ---------------------------------------------------------------------
# Authentication and service initialization
# ---------------------------------------------------------------------


def get_calendar_service():
    """
    Authenticate with Google Calendar and return its API service.

    Uses a separate Calendar token so the existing Gmail token
    and authorization remain unchanged.
    """
    settings = get_settings()

    credentials_path = Path(settings.GOOGLE_CREDENTIALS_FILE)
    token_path = Path(CALENDAR_TOKEN_FILE)

    if not credentials_path.is_absolute():
        credentials_path = Path.cwd() / credentials_path

    if not token_path.is_absolute():
        token_path = Path.cwd() / token_path

    if not credentials_path.is_file():
        raise CalendarAuthenticationError(
            f"Google OAuth credentials file not found: {credentials_path}"
        )

    credentials = None

    try:
        # Load existing Calendar credentials.
        if token_path.is_file():
            credentials = Credentials.from_authorized_user_file(
                str(token_path),
                CALENDAR_SCOPES,
            )

            if not credentials.has_scopes(CALENDAR_SCOPES):
                raise CalendarAuthenticationError(
                    "The saved Calendar token does not have the "
                    "calendar.readonly permission. Remove "
                    "credentials/calendar_token.json and authorize again."
                )

        # Refresh expired credentials when possible.
        if credentials and credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())

        # Start OAuth authorization if no valid credentials exist.
        if not credentials or not credentials.valid:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(credentials_path),
                CALENDAR_SCOPES,
            )

            credentials = flow.run_local_server(port=0)

        # Persist Calendar credentials separately from Gmail.
        token_path.parent.mkdir(parents=True, exist_ok=True)

        token_path.write_text(
            credentials.to_json(),
            encoding="utf-8",
        )

        # Build Google Calendar API client.
        return build(
            "calendar",
            "v3",
            credentials=credentials,
            cache_discovery=False,
        )

    except CalendarAuthenticationError:
        raise

    except (GoogleAuthError, HttpError, OSError, ValueError) as exc:
        logger.exception("Google Calendar authentication failed.")

        raise CalendarAuthenticationError(
            "Unable to authenticate with Google Calendar."
        ) from exc


# ---------------------------------------------------------------------
# Event formatting
# ---------------------------------------------------------------------


def _format_event(event: dict[str, Any]) -> CalendarEvent:
    """
    Convert a Google Calendar API event into a normalized event.

    Google Calendar represents:
    - Timed events using dateTime.
    - All-day events using date.
    """
    start_data = event.get("start", {})
    end_data = event.get("end", {})

    start = start_data.get("dateTime") or start_data.get("date")

    end = end_data.get("dateTime") or end_data.get("date")

    return CalendarEvent(
        id=event.get("id", ""),
        summary=event.get("summary", "(No title)"),
        description=event.get("description"),
        location=event.get("location"),
        start=start,
        end=end,
        all_day="date" in start_data,
        timezone=(start_data.get("timeZone") or end_data.get("timeZone")),
        html_link=event.get("htmlLink"),
        status=event.get("status"),
    )


# ---------------------------------------------------------------------
# Calendar event retrieval
# ---------------------------------------------------------------------


def list_calendar_events(
    max_results: int = 50,
    time_min: datetime | None = None,
    time_max: datetime | None = None,
) -> list[CalendarEvent]:
    """
    Retrieve events from the user's primary Google Calendar.

    Args:
        max_results: Maximum number of events to retrieve (1–2500).
        time_min: Inclusive lower time boundary. Defaults to current UTC.
        time_max: Exclusive upper time boundary.

    Returns:
        A list of normalized CalendarEvent objects.

    Recurring events are expanded into individual occurrences.
    All-day events retain their date-only start and end values.
    """

    # Validate result limit.
    if not 1 <= max_results <= 2500:
        raise ValueError("max_results must be between 1 and 2500.")

    # Default to upcoming events.
    if time_min is None:
        time_min = datetime.now(UTC)

    # Google Calendar requires timezone-aware date-time values.
    if time_min.tzinfo is None or time_min.utcoffset() is None:
        raise ValueError("time_min must be timezone-aware.")

    if time_max is not None:
        if time_max.tzinfo is None or time_max.utcoffset() is None:
            raise ValueError("time_max must be timezone-aware.")

        if time_max <= time_min:
            raise ValueError("time_max must be later than time_min.")

    # Initialize Calendar API service.
    service = get_calendar_service()

    # Construct the Google Calendar API request.
    request_params = {
        "calendarId": "primary",
        "timeMin": time_min.isoformat(),
        "maxResults": max_results,
        "singleEvents": True,
        "orderBy": "startTime",
    }

    if time_max is not None:
        request_params["timeMax"] = time_max.isoformat()

    try:
        response = service.events().list(**request_params).execute()

        events = response.get("items", [])

        return [_format_event(event) for event in events]

    except HttpError as exc:
        logger.exception("Google Calendar events request failed.")

        raise CalendarAPIError("Unable to retrieve Google Calendar events.") from exc

    except (GoogleAuthError, OSError) as exc:
        logger.exception("Google Calendar event retrieval failed.")

        raise CalendarIntegrationError(
            "An error occurred while retrieving calendar events."
        ) from exc
