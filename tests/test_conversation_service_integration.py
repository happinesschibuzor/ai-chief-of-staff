
import uuid

import pytest
from sqlalchemy import func, select

from ai_chief_of_staff.conversations.service import (
    MAX_HISTORY_MESSAGES,
    ConversationNotFoundError,
    delete_conversation,
    get_conversation_history,
    get_conversation_with_messages,
    list_conversations,
    rename_conversation,
    save_conversation_exchange,
)
from ai_chief_of_staff.database.models import (
    Conversation,
    ConversationMessage,
)


@pytest.mark.asyncio
async def test_create_and_persist_conversation(conversation_db):
    conversation, history = await get_conversation_history(
        conversation_db,
        None,
    )

    assert isinstance(conversation.id, uuid.UUID)
    assert history == []

    await save_conversation_exchange(
        conversation_db,
        conversation,
        "Remember my project name",
        "Your project is AI Chief of Staff.",
    )

    result = await conversation_db.execute(
        select(Conversation).where(
            Conversation.id == conversation.id
        )
    )
    saved = result.scalar_one()

    assert saved.title == "Remember my project name"

    message_result = await conversation_db.execute(
        select(ConversationMessage)
        .where(
            ConversationMessage.conversation_id == conversation.id
        )
        .order_by(ConversationMessage.created_at.asc())
    )

    messages = list(message_result.scalars().all())

    assert len(messages) == 2
    assert messages[0].role == "user"
    assert messages[0].content == "Remember my project name"
    assert messages[1].role == "assistant"
    assert messages[1].content == "Your project is AI Chief of Staff."


@pytest.mark.asyncio
async def test_retrieve_conversation_history(conversation_db):
    conversation, _ = await get_conversation_history(
        conversation_db,
        None,
    )

    await save_conversation_exchange(
        conversation_db,
        conversation,
        "First question",
        "First answer",
    )

    await save_conversation_exchange(
        conversation_db,
        conversation,
        "Second question",
        "Second answer",
    )

    retrieved_conversation, history = await get_conversation_history(
        conversation_db,
        conversation.id,
    )

    assert retrieved_conversation.id == conversation.id
    assert len(history) == 4

    assert history[0] == {
        "role": "user",
        "content": "First question",
    }
    assert history[1] == {
        "role": "assistant",
        "content": "First answer",
    }
    assert history[2] == {
        "role": "user",
        "content": "Second question",
    }
    assert history[3] == {
        "role": "assistant",
        "content": "Second answer",
    }


@pytest.mark.asyncio
async def test_history_respects_maximum_message_limit(conversation_db):
    conversation, _ = await get_conversation_history(
        conversation_db,
        None,
    )

    for index in range(15):
        await save_conversation_exchange(
            conversation_db,
            conversation,
            f"Question {index}",
            f"Answer {index}",
        )

    _, history = await get_conversation_history(
        conversation_db,
        conversation.id,
    )

    assert len(history) == MAX_HISTORY_MESSAGES


@pytest.mark.asyncio
async def test_list_conversations(conversation_db):
    first, _ = await get_conversation_history(conversation_db, None)
    second, _ = await get_conversation_history(conversation_db, None)

    await conversation_db.commit()

    conversations, total = await list_conversations(
        conversation_db,
        limit=10,
        offset=0,
    )

    returned_ids = {item.id for item in conversations}

    assert total == 2
    assert first.id in returned_ids
    assert second.id in returned_ids


@pytest.mark.asyncio
async def test_get_conversation_with_messages(conversation_db):
    conversation, _ = await get_conversation_history(
        conversation_db,
        None,
    )

    await save_conversation_exchange(
        conversation_db,
        conversation,
        "Hello",
        "Hello, how can I help?",
    )

    result = await get_conversation_with_messages(
        conversation_db,
        conversation.id,
    )

    assert result is not None

    retrieved, messages = result

    assert retrieved.id == conversation.id
    assert len(messages) == 2
    assert messages[0].role == "user"
    assert messages[1].role == "assistant"


@pytest.mark.asyncio
async def test_rename_conversation(conversation_db):
    conversation, _ = await get_conversation_history(
        conversation_db,
        None,
    )

    await conversation_db.commit()

    renamed = await rename_conversation(
        conversation_db,
        conversation.id,
        "  My renamed conversation  ",
    )

    assert renamed is not None
    assert renamed.title == "My renamed conversation"


@pytest.mark.asyncio
async def test_delete_conversation_and_messages(conversation_db):
    conversation, _ = await get_conversation_history(
        conversation_db,
        None,
    )

    await save_conversation_exchange(
        conversation_db,
        conversation,
        "Delete this conversation",
        "This conversation will be deleted.",
    )

    conversation_id = conversation.id

    deleted = await delete_conversation(
        conversation_db,
        conversation_id,
    )

    assert deleted is True

    result = await conversation_db.execute(
        select(func.count())
        .select_from(Conversation)
        .where(Conversation.id == conversation_id)
    )

    assert result.scalar_one() == 0

    message_result = await conversation_db.execute(
        select(func.count())
        .select_from(ConversationMessage)
        .where(
            ConversationMessage.conversation_id == conversation_id
        )
    )

    assert message_result.scalar_one() == 0


@pytest.mark.asyncio
async def test_nonexistent_conversation_raises_error(conversation_db):
    with pytest.raises(ConversationNotFoundError):
        await get_conversation_history(
            conversation_db,
            uuid.uuid4(),
        )


@pytest.mark.asyncio
async def test_rename_nonexistent_conversation_returns_none(
    conversation_db,
):
    result = await rename_conversation(
        conversation_db,
        uuid.uuid4(),
        "Does not exist",
    )

    assert result is None


@pytest.mark.asyncio
async def test_delete_nonexistent_conversation_returns_false(
    conversation_db,
):
    result = await delete_conversation(
        conversation_db,
        uuid.uuid4(),
    )

    assert result is False
