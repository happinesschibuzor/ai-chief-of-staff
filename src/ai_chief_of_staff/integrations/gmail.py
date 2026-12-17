
"""Read-only Gmail integration for AI Chief of Staff."""

import base64
import logging
from dataclasses import dataclass
from html.parser import HTMLParser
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

GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
SCOPES = [GMAIL_READONLY_SCOPE]


class GmailIntegrationError(Exception):
    """Base exception for Gmail integration errors."""


class GmailAuthenticationError(GmailIntegrationError):
    """Raised when Gmail authentication fails."""


class GmailAPIError(GmailIntegrationError):
    """Raised when a Gmail API request fails."""


@dataclass(slots=True)
class GmailMessage:
    """Normalized Gmail message."""

    id: str
    thread_id: str
    sender: str
    recipient: str
    subject: str
    date: str
    snippet: str
    body: str


class HTMLTextExtractor(HTMLParser):
    """Convert HTML email content into readable text."""

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        if tag in {"script", "style"}:
            self._skip_depth += 1
        elif tag in {"p", "div", "br", "tr", "li"} and not self._skip_depth:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._skip_depth:
            self._skip_depth -= 1
        elif tag in {"p", "div", "tr", "li"} and not self._skip_depth:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(data)

    def get_text(self) -> str:
        """Return extracted and normalized text."""
        lines = [line.strip() for line in "".join(self.parts).splitlines()]
        return "\n".join(line for line in lines if line)


def _project_path(path_value: str) -> Path:
    """Resolve a configured path relative to the project root."""
    path = Path(path_value).expanduser()

    if path.is_absolute():
        return path

    return Path.cwd() / path


def _save_credentials(
    credentials: Credentials,
    token_path: Path,
) -> None:
    """Persist OAuth credentials."""
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(credentials.to_json(), encoding="utf-8")


def get_gmail_service() -> Any:
    """
    Authenticate the user and return a Gmail API service.

    The first call opens a browser for Google OAuth consent.
    Subsequent calls reuse the saved token.
    """
    settings = get_settings()

    credentials_path = _project_path(settings.GOOGLE_CREDENTIALS_FILE)
    token_path = _project_path(settings.GOOGLE_TOKEN_FILE)

    if not credentials_path.is_file():
        raise GmailAuthenticationError(
            "Google OAuth credentials were not found at "
            f"'{credentials_path}'. Download your Desktop OAuth client "
            "JSON file and save it at this location."
        )

    credentials: Credentials | None = None

    try:
        if token_path.is_file():
            credentials = Credentials.from_authorized_user_file(
                str(token_path),
                SCOPES,
            )

            if not credentials.has_scopes(SCOPES):
                raise GmailAuthenticationError(
                    "The saved Gmail token does not include the required "
                    "read-only scope. Delete credentials/token.json and "
                    "authenticate again."
                )

        if credentials is None or not credentials.valid:
            if credentials and credentials.expired and credentials.refresh_token:
                credentials.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(credentials_path),
                    SCOPES,
                )
                credentials = flow.run_local_server(port=0)

            _save_credentials(credentials, token_path)

        return build(
            "gmail",
            "v1",
            credentials=credentials,
            cache_discovery=False,
        )

    except GmailAuthenticationError:
        raise
    except (GoogleAuthError, OSError, ValueError) as exc:
        raise GmailAuthenticationError(
            f"Gmail authentication failed: {exc}"
        ) from exc


def _decode_body(data: str, charset: str = "utf-8") -> str:
    """Decode Gmail's URL-safe base64 message content."""
    try:
        decoded = base64.urlsafe_b64decode(data.encode("ascii"))
        return decoded.decode(charset, errors="replace")
    except (ValueError, UnicodeEncodeError):
        return ""


def _extract_body(payload: dict[str, Any]) -> str:
    """Extract plain-text email content, falling back to HTML."""
    plain_text_parts: list[str] = []
    html_parts: list[str] = []

    def walk(part: dict[str, Any]) -> None:
        mime_type = part.get("mimeType", "")
        body_data = part.get("body", {}).get("data")

        if body_data:
            headers = {
                header.get("name", "").lower(): header.get("value", "")
                for header in part.get("headers", [])
            }
            charset = "utf-8"

            content_type = headers.get("content-type", "")
            if "charset=" in content_type.lower():
                charset = content_type.lower().split("charset=", 1)[1]
                charset = charset.split(";")[0].strip().strip('"')

            decoded = _decode_body(body_data, charset)

            if mime_type == "text/plain":
                plain_text_parts.append(decoded)
            elif mime_type == "text/html":
                html_parts.append(decoded)

        for child in part.get("parts", []):
            walk(child)

    walk(payload)

    if plain_text_parts:
        return "\n".join(plain_text_parts).strip()

    if html_parts:
        parser = HTMLTextExtractor()
        parser.feed("\n".join(html_parts))
        return parser.get_text()

    return ""


def _get_headers(payload: dict[str, Any]) -> dict[str, str]:
    """Return email headers as a case-insensitive dictionary."""
    return {
        header.get("name", "").lower(): header.get("value", "")
        for header in payload.get("headers", [])
    }


def _format_message(raw_message: dict[str, Any]) -> GmailMessage:
    """Convert a Gmail API message response into GmailMessage."""
    payload = raw_message.get("payload", {})
    headers = _get_headers(payload)

    return GmailMessage(
        id=raw_message.get("id", ""),
        thread_id=raw_message.get("threadId", ""),
        sender=headers.get("from", ""),
        recipient=headers.get("to", ""),
        subject=headers.get("subject", "(No subject)"),
        date=headers.get("date", ""),
        snippet=raw_message.get("snippet", ""),
        body=_extract_body(payload),
    )


def _execute_gmail_request(request: Any) -> dict[str, Any]:
    """Execute a Gmail API request and normalize API errors."""
    try:
        return request.execute()
    except HttpError as exc:
        status = getattr(exc.resp, "status", "unknown")
        logger.exception("Gmail API request failed with status %s", status)
        raise GmailAPIError(
            f"Gmail API request failed (HTTP {status})."
        ) from exc


def get_gmail_profile() -> dict[str, str]:
    """Return the authenticated Gmail account's profile."""
    service = get_gmail_service()

    profile = _execute_gmail_request(
        service.users().getProfile(userId="me")
    )

    return {
        "email_address": profile.get("emailAddress", ""),
        "messages_total": str(profile.get("messagesTotal", 0)),
        "threads_total": str(profile.get("threadsTotal", 0)),
    }


def list_inbox_messages(
    max_results: int = 10,
    query: str = "in:inbox",
) -> list[GmailMessage]:
    """
    List inbox messages and retrieve their full content.

    Args:
        max_results: Number of messages to retrieve (1–100).
        query: Gmail search query. Defaults to inbox messages.

    Returns:
        Messages ordered newest first.
    """
    if not 1 <= max_results <= 100:
        raise ValueError("max_results must be between 1 and 100.")

    service = get_gmail_service()

    response = _execute_gmail_request(
        service.users()
        .messages()
        .list(
            userId="me",
            q=query,
            maxResults=max_results,
        )
    )

    message_references = response.get("messages", [])
    messages: list[GmailMessage] = []

    for reference in message_references:
        message = get_gmail_message(reference["id"])
        messages.append(message)

    return messages


def get_gmail_message(message_id: str) -> GmailMessage:
    """Retrieve one Gmail message by its ID."""
    if not message_id.strip():
        raise ValueError("message_id cannot be empty.")

    service = get_gmail_service()

    raw_message = _execute_gmail_request(
        service.users()
        .messages()
        .get(
            userId="me",
            id=message_id,
            format="full",
        )
    )

    return _format_message(raw_message)
