from contextlib import asynccontextmanager

from fastapi import FastAPI

from ai_chief_of_staff.api.routes import router
from ai_chief_of_staff.config import get_settings
from ai_chief_of_staff.database.session import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application startup and shutdown."""
    yield
    await engine.dispose()

settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    description="An approval-first AI executive assistant.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(router)