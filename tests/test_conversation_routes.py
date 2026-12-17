
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import ANY, AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from ai_chief_of_staff.api import routes

API_KEY = "test-api-key"
HEADERS = {"X-Gmail-API-Key": API_KEY}

CONVERSATION_ID = uuid.UUID(
    "12345678-1234-5678-1234-567812345678"
)

NOW = datetime.now(UTC)


@pytest.fixture
def configure_api_key(monkeypatch):
    monkeypatch.setattr(
        routes.settings,
        "GMAIL_API_KEY",
        SecretStr(API_KEY),
    )


@pytest.fixture
def sample_conversation():
    return SimpleNamespace(
        id=CONVERSATION_ID,
        title="Project planning",
        created_at=NOW,
        updated_at=NOW,
    )


@pytest.fixture
def sample_messages():
    return [
        SimpleNamespace(
            id=uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"),
            role="user",
            content="What are my priorities?",
            created_at=NOW,
        ),
        SimpleNamespace(
            id=uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"),
            role="assistant",
            content="Your priorities are the project report.",
            created_at=NOW,
        ),
    ]


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)

    async def override_get_db():
        yield SimpleNamespace(
            rollback=AsyncMock(),
        )

    app.dependency_overrides[routes.get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client


def test_list_conversations(
    client,
    configure_api_key,
    monkeypatch,
    sample_conversation,
):
    list_mock = AsyncMock(
        return_value=([sample_conversation], 1)
    )

    monkeypatch.setattr(
        routes,
        "list_conversations",
        list_mock,
    )

    response = client.get(
        "/conversations",
        headers=HEADERS,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 1
    assert data["limit"] == 20
    assert data["offset"] == 0
    assert len(data["conversations"]) == 1
    assert data["conversations"][0]["id"] == str(CONVERSATION_ID)
    assert data["conversations"][0]["title"] == "Project planning"

    list_mock.assert_awaited_once()


def test_list_conversations_supports_pagination(
    client,
    configure_api_key,
    monkeypatch,
):
    list_mock = AsyncMock(return_value=([], 50))

    monkeypatch.setattr(
        routes,
        "list_conversations",
        list_mock,
    )

    response = client.get(
        "/conversations?limit=10&offset=20",
        headers=HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["limit"] == 10
    assert response.json()["offset"] == 20
    assert response.json()["total"] == 50

    list_mock.assert_awaited_once()
    assert list_mock.await_args.kwargs == {
        "limit": 10,
        "offset": 20,
    }


def test_get_conversation(
    client,
    configure_api_key,
    monkeypatch,
    sample_conversation,
    sample_messages,
):
    get_mock = AsyncMock(
        return_value=(sample_conversation, sample_messages)
    )

    monkeypatch.setattr(
        routes,
        "get_conversation_with_messages",
        get_mock,
    )

    response = client.get(
        f"/conversations/{CONVERSATION_ID}",
        headers=HEADERS,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == str(CONVERSATION_ID)
    assert data["title"] == "Project planning"
    assert len(data["messages"]) == 2
    assert data["messages"][0]["role"] == "user"
    assert data["messages"][1]["role"] == "assistant"

    get_mock.assert_awaited_once()


def test_get_missing_conversation_returns_404(
    client,
    configure_api_key,
    monkeypatch,
):
    get_mock = AsyncMock(return_value=None)

    monkeypatch.setattr(
        routes,
        "get_conversation_with_messages",
        get_mock,
    )

    response = client.get(
        f"/conversations/{CONVERSATION_ID}",
        headers=HEADERS,
    )

    assert response.status_code == 404


def test_rename_conversation(
    client,
    configure_api_key,
    monkeypatch,
    sample_conversation,
    sample_messages,
):
    renamed = SimpleNamespace(
        **{
            **vars(sample_conversation),
            "title": "Updated project planning",
        }
    )

    rename_mock = AsyncMock(return_value=renamed)
    get_mock = AsyncMock(
        return_value=(renamed, sample_messages)
    )

    monkeypatch.setattr(
        routes,
        "rename_conversation",
        rename_mock,
    )
    monkeypatch.setattr(
        routes,
        "get_conversation_with_messages",
        get_mock,
    )

    response = client.patch(
        f"/conversations/{CONVERSATION_ID}",
        headers=HEADERS,
        json={"title": "Updated project planning"},
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Updated project planning"

    rename_mock.assert_awaited_once_with(
        ANY,
        CONVERSATION_ID,
        "Updated project planning",
    )


def test_rename_rejects_empty_title(
    client,
    configure_api_key,
):
    response = client.patch(
        f"/conversations/{CONVERSATION_ID}",
        headers=HEADERS,
        json={"title": "   "},
    )

    assert response.status_code == 422


def test_rename_missing_conversation_returns_404(
    client,
    configure_api_key,
    monkeypatch,
):
    rename_mock = AsyncMock(return_value=None)

    monkeypatch.setattr(
        routes,
        "rename_conversation",
        rename_mock,
    )

    response = client.patch(
        f"/conversations/{CONVERSATION_ID}",
        headers=HEADERS,
        json={"title": "New title"},
    )

    assert response.status_code == 404


def test_delete_conversation(
    client,
    configure_api_key,
    monkeypatch,
):
    delete_mock = AsyncMock(return_value=True)

    monkeypatch.setattr(
        routes,
        "delete_conversation",
        delete_mock,
    )

    response = client.delete(
        f"/conversations/{CONVERSATION_ID}",
        headers=HEADERS,
    )

    assert response.status_code == 204
    assert response.content == b""

    delete_mock.assert_awaited_once()


def test_delete_missing_conversation_returns_404(
    client,
    configure_api_key,
    monkeypatch,
):
    delete_mock = AsyncMock(return_value=False)

    monkeypatch.setattr(
        routes,
        "delete_conversation",
        delete_mock,
    )

    response = client.delete(
        f"/conversations/{CONVERSATION_ID}",
        headers=HEADERS,
    )

    assert response.status_code == 404


def test_conversation_endpoints_require_api_key(
    client,
    configure_api_key,
):
    response = client.get("/conversations")

    assert response.status_code == 401
