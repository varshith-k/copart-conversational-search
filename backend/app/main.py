"""FastAPI application factory."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import Settings, get_settings
from app.conversation.state import InMemoryConversationStore
from app.nlu.factory import build_extractor
from app.search.sqlite_repository import SqliteVehicleRepository
from app.services.search_service import ConversationalSearchService

logger = logging.getLogger(__name__)


def build_repository(settings: Settings) -> SqliteVehicleRepository:
    if not settings.database_path.exists():
        raise RuntimeError(
            f"No inventory database at {settings.database_path}.\n"
            "Build it first:  python scripts/import_copart.py data/copart_sales.csv.gz"
        )
    return SqliteVehicleRepository(settings.database_path)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings
        app.state.repository = build_repository(settings)
        extractor = build_extractor(settings)
        app.state.search_service = ConversationalSearchService(
            repository=app.state.repository,
            extractor=extractor,
            store=InMemoryConversationStore(),
            page_size=settings.default_page_size,
        )
        logger.info(
            "inventory loaded: %d lots; extractor: %s",
            app.state.repository.total_inventory(),
            extractor.name,
        )
        yield
        app.state.repository.close()

    app = FastAPI(
        title="Copart Conversational Search",
        version="0.1.0",
        summary="Natural-language search and refinement over Copart auction inventory",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()
