"""Redirecionamento público `/{code}` (SPEC §2.5)."""

from fastapi import APIRouter, HTTPException, Request, Response

from app.codes import is_code

router = APIRouter()


# `def`, e não `async def`: o sqlite3 é bloqueante
@router.get("/{code}", status_code=302)
def redirect(code: str, request: Request) -> Response:
    # fora do formato ou reservado: responde sem consultar o banco
    link = request.app.state.storage.get_link(code) if is_code(code) else None
    if link is None:
        raise HTTPException(404, detail="not_found")
    # cabeçalho montado à mão: o `RedirectResponse` reescreveria a URL cadastrada
    return Response(
        status_code=302, headers={"Location": link.url, "Cache-Control": "no-store"}
    )
