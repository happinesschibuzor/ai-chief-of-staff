
import asyncio
import hmac
import logging
from dataclasses import asdict

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status

from ai_chief_of_staff.config import get_settings
from ai_chief_of_staff.integrations.gmail import (
    GmailAPIError,
    GmailAuthenticationError,
    GmailIntegrationError,
    get_gmail_message,
    get_gmail_profile,
    list_inbox_messages,
)

logger = logging.getLogger(__name__)

router = APIRouter()

settings = get_settings()


async def require_gmail_api_key(
    api_key: str | None = Header(default=None, alias="X-Gmail-API-Key"),
) -> None:
    """Protect Gmail endpoints with a server-configured API key."""

    configured_key = settings.GMAIL_API_KEY

    if configured_key is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Gmail API authentication is not configured.",
        )

    if api_key is None or not hmac.compare_digest(
        api_key,
        configured_key.get_secret_value(),
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
        )


@router.get("/health", tags=["System"])
async def health():
    """Basic application health check."""

    return {
        "status": "ok",
        "application": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
    }


@router.get("/gmail/profile", tags=["Gmail"])
async def gmail_profile(
    _: None = Depends(require_gmail_api_key),
):
    """Retrieve the connected Gmail account profile."""

    try:
        return await asyncio.to_thread(get_gmail_profile)

    except GmailAuthenticationError:
        logger.exception("Gmail authentication failed.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Gmail authentication is unavailable. Reauthorization may be required.",
        ) from None

    except GmailAPIError:
        logger.exception("Gmail profile request failed.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to retrieve the Gmail profile.",
        ) from None

    except GmailIntegrationError:
        logger.exception("Gmail integration error.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gmail integration is currently unavailable.",
        ) from None


@router.get("/gmail/inbox", tags=["Gmail"])
async def gmail_inbox(
    max_results: int = Query(default=10, ge=1, le=100),
    query: str = Query(default="in:inbox", min_length=1, max_length=500),
    _: None = Depends(require_gmail_api_key),
):
    """Retrieve messages matching a Gmail search query."""

    try:
        messages = await asyncio.to_thread(
            list_inbox_messages,
            max_results,
            query,
        )

        return {
            "count": len(messages),
            "messages": [asdict(message) for message in messages],
        }

    except GmailAuthenticationError:
        logger.exception("Gmail authentication failed.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Gmail authentication is unavailable. Reauthorization may be required.",
        ) from None

    except GmailAPIError:
        logger.exception("Gmail inbox request failed.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to retrieve Gmail messages.",
        ) from None

    except GmailIntegrationError:
        logger.exception("Gmail integration error.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gmail integration is currently unavailable.",
        ) from None


@router.get("/gmail/messages/{message_id}", tags=["Gmail"])
async def gmail_message(
    message_id: str,
    _: None = Depends(require_gmail_api_key),
):
    """Retrieve one Gmail message by its ID."""

    try:
        message = await asyncio.to_thread(
            get_gmail_message,
            message_id,
        )

        return asdict(message)

    except GmailAuthenticationError:
        logger.exception("Gmail authentication failed.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Gmail authentication is unavailable. Reauthorization may be required.",
        ) from None

    except GmailAPIError:
        logger.exception("Gmail message request failed.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to retrieve the Gmail message.",
        ) from None

    except GmailIntegrationError:
        logger.exception("Gmail integration error.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gmail integration is currently unavailable.",
        ) from None
