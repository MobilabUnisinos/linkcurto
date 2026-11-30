"""Autenticação das rotas de gestão (SPEC §1.2).

É um middleware porque o FastAPI interpreta o corpo antes de resolver
dependências, e a autenticação precisa preceder o parse.
"""

import hmac

from starlette._utils import get_route_path
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

_PROTECTED_PREFIX = "/api/"


class ApiKeyMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # o mesmo caminho que o roteador casa, isto é, sem o `root_path`
        if scope["type"] == "http" and get_route_path(scope).startswith(
            _PROTECTED_PREFIX
        ):
            expected = scope["app"].state.settings.api_key.get_secret_value()
            # o Starlette decodifica headers como latin-1: volta aos bytes originais
            received = Headers(scope=scope).get("x-api-key", "").encode("latin-1")
            if not hmac.compare_digest(received, expected.encode()):
                response = JSONResponse({"detail": "unauthorized"}, status_code=401)
                await response(scope, receive, send)
                return
        await self._app(scope, receive, send)
