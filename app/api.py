"""Rotas de gestão `/api/links`."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response

from app.models import LinkCreate, LinkList, LinkOut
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


@router.get("/links")
def list_links(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> LinkList:
    state = request.app.state
    links, total = state.storage.list_links(limit, offset)
    base_url = state.settings.public_base_url
    return LinkList(
        items=[LinkOut.from_link(link, base_url) for link in links],
        total=total,
        limit=limit,
        offset=offset,
    )
