"""Rotas de gestão `/api/links`."""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request, Response

from app.models import LinkCreate, LinkOut
from app.validation import UrlRejected, validate_url

router = APIRouter(prefix="/api")


# `def`, e não `async def`: o sqlite3 é bloqueante
@router.post("/links", status_code=201)
def create_link(body: LinkCreate, request: Request, response: Response) -> LinkOut:
    state = request.app.state
    try:
        validate_url(body.url, state.settings.public_base_url)
    except UrlRejected as rejected:
        raise HTTPException(422, detail=rejected.code) from rejected
    link = state.storage.insert_link(
        state.code_generator(), body.url, datetime.now(UTC)
    )
    response.headers["Location"] = f"/api/links/{link.code}"
    return LinkOut.from_link(link, state.settings.public_base_url)
