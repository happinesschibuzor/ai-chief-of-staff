
import os

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ai_chief_of_staff.main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest_asyncio.fixture
async def conversation_db():
    """Provide an isolated PostgreSQL session for integration tests."""

    database_url = os.getenv("TEST_DATABASE_URL")

    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured.")

    parsed_url = make_url(database_url)

    if not parsed_url.database or not parsed_url.database.endswith("_test"):
        pytest.fail(
            "Integration tests require a dedicated database "
            "whose name ends with '_test'."
        )

    test_engine = create_async_engine(
        database_url,
        pool_pre_ping=True,
    )

    session_factory = async_sessionmaker(
        bind=test_engine,
        expire_on_commit=False,
    )

    async def clear_conversations():
        async with test_engine.begin() as connection:
            await connection.execute(
                text(
                    "TRUNCATE TABLE "
                    "conversation_messages, conversations CASCADE"
                )
            )

    try:
        await clear_conversations()

        async with session_factory() as session:
            yield session

        await clear_conversations()

    finally:
        await test_engine.dispose()
