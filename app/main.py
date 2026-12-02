"""Montagem da aplicação."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app import api, redirect
from app.auth import ApiKeyMiddleware
from app.codes import generate_code
from app.config import Settings
from app.storage import Storage, StorageError

logger = logging.getLogger(__name__)


def _storage_unavailable(_request: Request, error: Exception) -> JSONResponse:
    logger.error("armazenamento indisponível: %s", error)
    return JSONResponse({"detail": "storage_unavailable"}, status_code=503)


async def _invalid_request(request: Request, error: RequestValidationError) -> Response:
    try:
        return await request_validation_exception_handler(request, error)
    except (ValueError, RecursionError):
        # o formato padrão devolve o valor recebido, que nem sempre é serializável
        # (NaN, infinito, surrogate isolado, aninhamento profundo)
        detail = [{k: e[k] for k in ("type", "loc", "msg")} for e in error.errors()]
        return JSONResponse({"detail": detail}, status_code=422)


async def _http_error(request: Request, error: HTTPException) -> Response:
    # o FastAPI só usa 400 aqui para corpo ilegível, que a SPEC §1.4 trata como 422
    if error.status_code == 400:
        detail = [{"type": "json_invalid", "loc": ["body"], "msg": "JSON decode error"}]
        return JSONResponse({"detail": detail}, status_code=422)
    return await http_exception_handler(request, error)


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
    app.add_exception_handler(RequestValidationError, _invalid_request)
    app.add_exception_handler(HTTPException, _http_error)
    app.include_router(api.router)
    # por último: `/{code}` não pode capturar as demais rotas
    app.include_router(redirect.router)
    return app


app = create_app()
