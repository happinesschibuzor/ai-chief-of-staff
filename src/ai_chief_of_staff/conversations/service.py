
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_chief_of_staff.database.models import (
    Conversation,
    ConversationMessage,
    utc_now,
)

MAX_HISTORY_MESSAGES = 20


class ConversationNotFoundError(Exception):
    """Raised when a requested conversation does not exist."""


async def get_conversation_history(
    session: AsyncSession,
    conversation_id: uuid.UUID | None,
) -> tuple[Conversation, list[dict[str, str]]]:
    """Create or retrieve a conversation and its recent message history."""

    if conversation_id is None:
        conversation = Conversation()
        session.add(conversation)
        await session.flush()

        return conversation, []

    result = await session.execute(
        select(Conversation).where(Conversation.id == conversation_id)
    )
    conversation = result.scalar_one_or_none()

    if conversation is None:
        raise ConversationNotFoundError(
            "The requested conversation does not exist."
        )

    result = await session.execute(
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == conversation.id)
        .order_by(
            ConversationMessage.created_at.desc(),
            ConversationMessage.id.desc(),
        )
        .limit(MAX_HISTORY_MESSAGES)
    )

    messages = list(result.scalars().all())
    messages.reverse()

    history = [
        {
            "role": message.role,
            "content": message.content,
        }
        for message in messages
    ]

    return conversation, history


async def save_conversation_exchange(
    session: AsyncSession,
    conversation: Conversation,
    user_message: str,
    assistant_message: str,
) -> None:
    """Persist a successful user and assistant message exchange."""

    if conversation.title is None:
        conversation.title = user_message[:200]

    session.add_all(
        [
            ConversationMessage(
                conversation_id=conversation.id,
                role="user",
                content=user_message,
            ),
            ConversationMessage(
                conversation_id=conversation.id,
                role="assistant",
                content=assistant_message,
            ),
        ]
    )

    conversation.updated_at = utc_now()

    await session.commit()


async def list_conversations(
    session: AsyncSession,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Conversation], int]:
    """Return conversations ordered by most recently updated."""

    total_result = await session.execute(
        select(func.count()).select_from(Conversation)
    )
    total = total_result.scalar_one()

    result = await session.execute(
        select(Conversation)
        .order_by(
            Conversation.updated_at.desc(),
            Conversation.created_at.desc(),
        )
        .offset(offset)
        .limit(limit)
    )

    conversations = list(result.scalars().all())

    return conversations, total


async def get_conversation_with_messages(
    session: AsyncSession,
    conversation_id: uuid.UUID,
) -> tuple[Conversation, list[ConversationMessage]] | None:
    """Retrieve one conversation and all its messages in chronological order."""

    result = await session.execute(
        select(Conversation).where(Conversation.id == conversation_id)
    )
    conversation = result.scalar_one_or_none()

    if conversation is None:
        return None

    message_result = await session.execute(
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == conversation_id)
        .order_by(
            ConversationMessage.created_at.asc(),
            ConversationMessage.id.asc(),
        )
    )

    messages = list(message_result.scalars().all())

    return conversation, messages


async def rename_conversation(
    session: AsyncSession,
    conversation_id: uuid.UUID,
    title: str,
) -> Conversation | None:
    """Update a conversation title."""

    result = await session.execute(
        select(Conversation).where(Conversation.id == conversation_id)
    )
    conversation = result.scalar_one_or_none()

    if conversation is None:
        return None

    conversation.title = title.strip()
    conversation.updated_at = utc_now()

    await session.commit()
    await session.refresh(conversation)

    return conversation


async def delete_conversation(
    session: AsyncSession,
    conversation_id: uuid.UUID,
) -> bool:
    """Delete a conversation and its messages."""

    result = await session.execute(
        select(Conversation).where(Conversation.id == conversation_id)
    )
    conversation = result.scalar_one_or_none()

    if conversation is None:
        return False

    await session.delete(conversation)
    await session.commit()

    return True
