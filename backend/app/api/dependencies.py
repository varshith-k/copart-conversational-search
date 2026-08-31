"""Wiring for request handlers.

Long-lived collaborators (the repository, the extractor, the conversation store)
are built once at startup and handed to handlers by `Depends`, so tests can swap
any of them by overriding a single dependency.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.config import Settings, get_settings
from app.search.repository import VehicleRepository
from app.services.search_service import ConversationalSearchService


def get_repository(request: Request) -> VehicleRepository:
    repository: VehicleRepository = request.app.state.repository
    return repository


def get_search_service(request: Request) -> ConversationalSearchService:
    service: ConversationalSearchService = request.app.state.search_service
    return service


SettingsDep = Annotated[Settings, Depends(get_settings)]
RepositoryDep = Annotated[VehicleRepository, Depends(get_repository)]
SearchServiceDep = Annotated[ConversationalSearchService, Depends(get_search_service)]
