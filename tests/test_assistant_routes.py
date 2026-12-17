import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from ai_chief_of_staff.agent.service import AssistantServiceError
from ai_chief_of_staff.api import routes

API_KEY = "test-api-key"
HEADERS = {"X-Gmail-API-Key": API_KEY}
TEST_CONTEXT = "Email: Complete the project report."
TEST_CONVERSATION_ID = uuid.UUID("12345678-1234-5678-1234-567812345678")


class FakeAssistantService:
    def __init__(self, response="Your assistant response."):
        self.response = response
        self.respond = AsyncMock(return_value=response)


@pytest.fixture
def configure_api_key(monkeypatch):
    monkeypatch.setattr(
        routes.settings,
        "GMAIL_API_KEY",
        SecretStr(API_KEY),
    )


@pytest.fixture
def mock_context_builder(monkeypatch):
    context_builder = AsyncMock(return_value=TEST_CONTEXT)

    monkeypatch.setattr(
        routes,
        "build_assistant_context",
        context_builder,
    )

    return context_builder


@pytest.fixture
def mock_conversation_store(monkeypatch):
    conversation = SimpleNamespace(
        id=TEST_CONVERSATION_ID,
    )

    get_history = AsyncMock(return_value=(conversation, []))
    save_exchange = AsyncMock()

    monkeypatch.setattr(
        routes,
        "get_conversation_history",
        get_history,
    )
    monkeypatch.setattr(
        routes,
        "save_conversation_exchange",
        save_exchange,
    )

    return {
        "conversation": conversation,
        "get_history": get_history,
        "save_exchange": save_exchange,
    }


def create_test_client(assistant_service=None):
    app = FastAPI()
    app.include_router(routes.router)
    app.state.assistant_service = assistant_service

    async def override_get_db():
        yield SimpleNamespace(
            rollback=AsyncMock(),
        )

    app.dependency_overrides[routes.get_db] = override_get_db

    return TestClient(app)


def test_assistant_chat_returns_response(
    configure_api_key,
    mock_context_builder,
    mock_conversation_store,
):
    assistant = FakeAssistantService()
    client = create_test_client(assistant)

    response = client.post(
        "/assistant/chat",
        headers=HEADERS,
        json={"message": "Summarize my priorities."},
    )

    assert response.status_code == 200
    assert response.json() == {
        "response": "Your assistant response.",
        "conversation_id": str(TEST_CONVERSATION_ID),
    }

    assistant.respond.assert_awaited_once_with(
        "Summarize my priorities.",
        context=TEST_CONTEXT,
        history=[],
    )

    mock_context_builder.assert_awaited_once()
    mock_conversation_store["get_history"].assert_awaited_once()
    mock_conversation_store["save_exchange"].assert_awaited_once()


def test_assistant_chat_rejects_missing_api_key(
    configure_api_key,
):
    client = create_test_client(FakeAssistantService())

    response = client.post(
        "/assistant/chat",
        json={"message": "Hello"},
    )

    assert response.status_code == 401


def test_assistant_chat_rejects_invalid_api_key(
    configure_api_key,
):
    client = create_test_client(FakeAssistantService())

    response = client.post(
        "/assistant/chat",
        headers={"X-Gmail-API-Key": "wrong-key"},
        json={"message": "Hello"},
    )

    assert response.status_code == 401


def test_assistant_chat_returns_503_when_service_missing(
    configure_api_key,
):
    client = create_test_client()

    response = client.post(
        "/assistant/chat",
        headers=HEADERS,
        json={"message": "Hello"},
    )

    assert response.status_code == 503


def test_assistant_chat_returns_502_on_service_error(
    configure_api_key,
    mock_context_builder,
    mock_conversation_store,
):
    assistant = FakeAssistantService()
    assistant.respond.side_effect = AssistantServiceError("OpenAI request failed.")

    client = create_test_client(assistant)

    response = client.post(
        "/assistant/chat",
        headers=HEADERS,
        json={"message": "Hello"},
    )

    assert response.status_code == 502

    assistant.respond.assert_awaited_once_with(
        "Hello",
        context=TEST_CONTEXT,
        history=[],
    )

    mock_conversation_store["save_exchange"].assert_not_awaited()


@pytest.mark.parametrize(
    "message",
    ["", "   "],
)
def test_assistant_chat_rejects_empty_message(
    configure_api_key,
    message,
):
    client = create_test_client(FakeAssistantService())

    response = client.post(
        "/assistant/chat",
        headers=HEADERS,
        json={"message": message},
    )

    assert response.status_code == 422


def test_assistant_chat_rejects_message_over_limit(
    configure_api_key,
):
    client = create_test_client(FakeAssistantService())

    response = client.post(
        "/assistant/chat",
        headers=HEADERS,
        json={"message": "a" * 10_001},
    )

    assert response.status_code == 422


def test_assistant_chat_rejects_invalid_conversation_id(
    configure_api_key,
):
    client = create_test_client(FakeAssistantService())

    response = client.post(
        "/assistant/chat",
        headers=HEADERS,
        json={
            "message": "Hello",
            "conversation_id": "not-a-valid-uuid",
        },
    )

    assert response.status_code == 422
