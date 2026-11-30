"""Modelos de request e response (SPEC §1.3 e §2.1)."""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, field_serializer

from app.storage import Link


class LinkCreate(BaseModel):
    url: str


class LinkOut(BaseModel):
    code: str
    short_url: str
    url: str
    status: Literal["active", "disabled"]
    clicks: int
    created_at: datetime
    last_clicked_at: datetime | None

    @field_serializer("created_at", "last_clicked_at")
    def _format_date(self, value: datetime | None) -> str | None:
        if value is None:
            return None
        naive = value.astimezone(UTC).replace(tzinfo=None)
        return naive.isoformat(timespec="microseconds") + "Z"

    @classmethod
    def from_link(cls, link: Link, public_base_url: str) -> "LinkOut":
        return cls(
            code=link.code,
            short_url=f"{public_base_url}/{link.code}",
            url=link.url,
            status=link.status,
            clicks=link.clicks,
            created_at=link.created_at,
            last_clicked_at=link.last_clicked_at,
        )


class LinkList(BaseModel):
    items: list[LinkOut]
    total: int
    limit: int
    offset: int
