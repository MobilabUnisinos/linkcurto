"""Montagem da aplicação."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import api
from app.auth import ApiKeyMiddleware
from app.codes import generate_code
from app.config import Settings
from app.storage import Storage, StorageError

logger = logging.getLogger(__name__)


def _storage_unavailable(_request: Request, error: Exception) -> JSONResponse:
    logger.error("armazenamento indisponível: %s", error)
    return JSONResponse({"detail": "storage_unavailable"}, status_code=503)


def create_app(db_path: str | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # o ambiente só é lido aqui: importar o módulo não exige variáveis
        settings = Settings.from_env(db_path)
        storage = Storage(settings.db_path)
        storage.init_schema()
        app.state.settings = settings
        app.state.storage = storage
        yield

    app = FastAPI(title="linkcurto", lifespan=lifespan)
    # o nome é resolvido neste módulo a cada chamada, o que permite substituí-lo
    app.state.code_generator = lambda: generate_code()
    app.add_middleware(ApiKeyMiddleware)
    app.add_exception_handler(StorageError, _storage_unavailable)
    app.include_router(api.router)
    return app


app = create_app()
