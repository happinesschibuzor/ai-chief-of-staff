from contextlib import asynccontextmanager

from fastapi import FastAPI

from ai_chief_of_staff.agent.service import AssistantService
from ai_chief_of_staff.api.routes import router
from ai_chief_of_staff.config import get_settings
from ai_chief_of_staff.database.session import engine

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application startup and shutdown."""

    app.state.assistant_service = None

    if settings.OPENAI_API_KEY is not None:
        app.state.assistant_service = AssistantService()

    try:
        yield
    finally:
        assistant_service = app.state.assistant_service

        if assistant_service is not None:
            await assistant_service.close()

        await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    description="An approval-first AI executive assistant.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(router)
