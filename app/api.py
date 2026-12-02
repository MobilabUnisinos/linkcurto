"""Rotas de gestão `/api/links`."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response

from app.codes import RESERVED_NAMES
from app.models import LinkCreate, LinkList, LinkOut
from app.storage import CodeCollision, Link, Storage
from app.validation import UrlRejected, validate_url

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

_MAX_CODE_ATTEMPTS = 10


def _insert_with_free_code(
    storage: Storage, generate: Callable[[], str], url: str
) -> Link:
    created_at = datetime.now(UTC)
    for _ in range(_MAX_CODE_ATTEMPTS):
        code = generate()
        if code in RESERVED_NAMES:
            continue
        try:
            return storage.insert_link(code, url, created_at)
        except CodeCollision:
            continue
    logger.error("nenhum código livre após %d tentativas", _MAX_CODE_ATTEMPTS)
    raise HTTPException(503, detail="storage_unavailable")


# `def`, e não `async def`: o sqlite3 é bloqueante
@router.post("/links", status_code=201)
def create_link(body: LinkCreate, request: Request, response: Response) -> LinkOut:
    state = request.app.state
    try:
        validate_url(body.url, state.settings.public_base_url)
    except UrlRejected as rejected:
        raise HTTPException(422, detail=rejected.code) from rejected
    link = _insert_with_free_code(state.storage, state.code_generator, body.url)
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


@router.get("/links/{code}")
def get_link(code: str, request: Request) -> LinkOut:
    state = request.app.state
    link = state.storage.get_link(code)
    if link is None:
        raise HTTPException(404, detail="not_found")
    return LinkOut.from_link(link, state.settings.public_base_url)
