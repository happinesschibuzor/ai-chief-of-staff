
import asyncio
import hmac
import logging
import uuid
from dataclasses import asdict
from datetime import datetime
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from ai_chief_of_staff.agent.service import AssistantServiceError
from ai_chief_of_staff.api.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationDetailResponse,
    ConversationListResponse,
    RenameConversationRequest,
)
from ai_chief_of_staff.config import get_settings
from ai_chief_of_staff.context.builder import build_assistant_context
from ai_chief_of_staff.conversations.service import (
    ConversationNotFoundError,
    delete_conversation,
    get_conversation_history,
    get_conversation_with_messages,
    list_conversations,
    rename_conversation,
    save_conversation_exchange,
)
from ai_chief_of_staff.database.session import get_db
from ai_chief_of_staff.integrations.calendar import (
    CalendarAPIError,
    CalendarAuthenticationError,
    CalendarIntegrationError,
    list_calendar_events,
)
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
    """Protect integration endpoints with a server-configured API key."""

    configured_key = settings.GMAIL_API_KEY

    if configured_key is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="API authentication is not configured.",
        )

    if api_key is None or not hmac.compare_digest(
        api_key,
        configured_key.get_secret_value(),
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
        )


# ---------------------------------------------------------------------
# System endpoints
# ---------------------------------------------------------------------


@router.get("/health", tags=["System"])
async def health():
    """Basic application health check."""

    return {
        "status": "ok",
        "application": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
    }


# ---------------------------------------------------------------------
# AI Assistant endpoints
# ---------------------------------------------------------------------


@router.post(
    "/assistant/chat",
    response_model=ChatResponse,
    tags=["Assistant"],
)
async def assistant_chat(
    payload: ChatRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: None = Depends(require_gmail_api_key),
):
    """Send a message and persist the successful conversation exchange."""

    assistant_service = getattr(
        request.app.state,
        "assistant_service",
        None,
    )

    if assistant_service is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The AI assistant is not configured.",
        )

    try:
        context = await build_assistant_context(db)

        conversation, history = await get_conversation_history(
            db,
            payload.conversation_id,
        )

        answer = await assistant_service.respond(
            payload.message,
            context=context,
            history=history,
        )

        await save_conversation_exchange(
            db,
            conversation,
            payload.message,
            answer,
        )

        return ChatResponse(
            response=answer,
            conversation_id=conversation.id,
        )

    except ConversationNotFoundError as exc:
        await db.rollback()

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None

    except ValueError as exc:
        await db.rollback()

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from None

    except AssistantServiceError:
        await db.rollback()
        logger.exception("AI assistant request failed.")

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The AI assistant could not process your request.",
        ) from None


# ---------------------------------------------------------------------
# Conversation management endpoints
# ---------------------------------------------------------------------


@router.get(
    "/conversations",
    response_model=ConversationListResponse,
    tags=["Conversations"],
)
async def get_conversations(
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    _: None = Depends(require_gmail_api_key),
):
    """List conversations, newest activity first."""

    conversations, total = await list_conversations(
        db,
        limit=limit,
        offset=offset,
    )

    return ConversationListResponse(
        conversations=conversations,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
    tags=["Conversations"],
)
async def get_conversation(
    conversation_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: None = Depends(require_gmail_api_key),
):
    """Retrieve a conversation and its messages."""

    result = await get_conversation_with_messages(
        db,
        conversation_id,
    )

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The requested conversation does not exist.",
        )

    conversation, messages = result

    return ConversationDetailResponse(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=messages,
    )


@router.patch(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
    tags=["Conversations"],
)
async def update_conversation(
    conversation_id: uuid.UUID,
    payload: RenameConversationRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: None = Depends(require_gmail_api_key),
):
    """Rename a conversation."""

    conversation = await rename_conversation(
        db,
        conversation_id,
        payload.title,
    )

    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The requested conversation does not exist.",
        )

    result = await get_conversation_with_messages(
        db,
        conversation_id,
    )

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The requested conversation does not exist.",
        )

    conversation, messages = result

    return ConversationDetailResponse(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=messages,
    )


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Conversations"],
)
async def remove_conversation(
    conversation_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: None = Depends(require_gmail_api_key),
):
    """Delete a conversation and its associated messages."""

    deleted = await delete_conversation(
        db,
        conversation_id,
    )

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The requested conversation does not exist.",
        )

    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------
# Gmail endpoints
# ---------------------------------------------------------------------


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
            detail=(
                "Gmail authentication is unavailable. Reauthorization may be required."
            ),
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
            detail=(
                "Gmail authentication is unavailable. Reauthorization may be required."
            ),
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
            detail=(
                "Gmail authentication is unavailable. Reauthorization may be required."
            ),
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


# ---------------------------------------------------------------------
# Google Calendar endpoints
# ---------------------------------------------------------------------


@router.get("/calendar/events", tags=["Calendar"])
async def calendar_events(
    max_results: Annotated[int, Query(ge=1, le=2500)] = 50,
    time_min: Annotated[datetime | None, Query()] = None,
    time_max: Annotated[datetime | None, Query()] = None,
    _: None = Depends(require_gmail_api_key),
):
    """Retrieve events from the connected Google Calendar."""

    try:
        events = await asyncio.to_thread(
            list_calendar_events,
            max_results,
            time_min,
            time_max,
        )

        return {
            "count": len(events),
            "events": [asdict(event) for event in events],
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from None

    except CalendarAuthenticationError:
        logger.exception("Google Calendar authentication failed.")

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Google Calendar authentication is unavailable. "
                "Reauthorization may be required."
            ),
        ) from None

    except CalendarAPIError:
        logger.exception("Google Calendar API request failed.")

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to retrieve Google Calendar events.",
        ) from None

    except CalendarIntegrationError:
        logger.exception("Google Calendar integration error.")

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Google Calendar integration is currently unavailable.",
        ) from None
