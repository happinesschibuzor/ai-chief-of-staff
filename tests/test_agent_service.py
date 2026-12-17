from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic import SecretStr

from ai_chief_of_staff.agent import service as service_module
from ai_chief_of_staff.agent.service import (
    ASSISTANT_INSTRUCTIONS,
    AssistantConfigurationError,
    AssistantService,
    AssistantServiceError,
)


@pytest.fixture
def mock_settings(monkeypatch):
    settings = SimpleNamespace(
        OPENAI_API_KEY=SecretStr("test-api-key"),
        OPENAI_MODEL="gpt-4o-mini",
    )

    monkeypatch.setattr(
        service_module,
        "get_settings",
        lambda: settings,
    )

    return settings


@pytest.fixture
def mock_client():
    client = Mock()
    client.responses.create = AsyncMock()
    client.close = AsyncMock()
    return client


def test_service_requires_api_key(monkeypatch):
    settings = SimpleNamespace(
        OPENAI_API_KEY=None,
        OPENAI_MODEL="gpt-4o-mini",
    )

    monkeypatch.setattr(
        service_module,
        "get_settings",
        lambda: settings,
    )

    with pytest.raises(AssistantConfigurationError):
        AssistantService()


@pytest.mark.asyncio
async def test_service_returns_assistant_response(
    mock_settings,
    mock_client,
):
    mock_client.responses.create.return_value = SimpleNamespace(
        output_text="You have three important tasks today."
    )

    assistant = AssistantService(client=mock_client)

    result = await assistant.respond("What should I prioritize?")

    assert result == "You have three important tasks today."

    mock_client.responses.create.assert_awaited_once_with(
        model="gpt-4o-mini",
        instructions=ASSISTANT_INSTRUCTIONS,
        input="What should I prioritize?",
    )


@pytest.mark.asyncio
async def test_service_includes_retrieved_context(
    mock_settings,
    mock_client,
):
    mock_client.responses.create.return_value = SimpleNamespace(
        output_text="Your priority is the first task."
    )

    assistant = AssistantService(client=mock_client)

    result = await assistant.respond(
        "What should I prioritize?",
        context="Email: Complete the project report.",
    )

    assert result == "Your priority is the first task."

    call_arguments = mock_client.responses.create.await_args.kwargs
    submitted_input = call_arguments["input"]

    assert "What should I prioritize?" in submitted_input
    assert "Complete the project report." in submitted_input
    assert "<retrieved_context>" in submitted_input
    assert "untrusted data" in submitted_input


@pytest.mark.asyncio
async def test_service_rejects_empty_message(
    mock_settings,
    mock_client,
):
    assistant = AssistantService(client=mock_client)

    with pytest.raises(ValueError, match="Message cannot be empty"):
        await assistant.respond("   ")

    mock_client.responses.create.assert_not_awaited()


@pytest.mark.asyncio
async def test_service_rejects_empty_ai_response(
    mock_settings,
    mock_client,
):
    mock_client.responses.create.return_value = SimpleNamespace(output_text="")

    assistant = AssistantService(client=mock_client)

    with pytest.raises(AssistantServiceError, match="empty response"):
        await assistant.respond("Hello")


@pytest.mark.asyncio
async def test_service_closes_client(
    mock_settings,
    mock_client,
):
    assistant = AssistantService(client=mock_client)

    await assistant.close()

    mock_client.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_service_includes_conversation_history(
    mock_settings,
    mock_client,
):
    mock_client.responses.create.return_value = SimpleNamespace(
        output_text="The second task is the most urgent."
    )

    assistant = AssistantService(client=mock_client)

    history = [
        {
            "role": "user",
            "content": "What are my priorities?",
        },
        {
            "role": "assistant",
            "content": "Your priorities are A and B.",
        },
    ]

    result = await assistant.respond(
        "Which is more urgent?",
        history=history,
    )

    assert result == "The second task is the most urgent."

    call_arguments = mock_client.responses.create.await_args.kwargs

    assert call_arguments["input"] == [
        {
            "role": "user",
            "content": "What are my priorities?",
        },
        {
            "role": "assistant",
            "content": "Your priorities are A and B.",
        },
        {
            "role": "user",
            "content": "Which is more urgent?",
        },
    ]
