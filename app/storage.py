"""Único acesso ao SQLite (ADR 0001). Não conhece HTTP."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime

_SCHEMA_VERSION = 1
_BUSY_TIMEOUT_SECONDS = 1.0
_MAX_INTEGER = 2**63 - 1
_COLUMNS = "code, url, status, clicks, created_at, last_clicked_at"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS links (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    url TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    clicks INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    last_clicked_at TEXT
)
"""


class StorageError(Exception):
    """Falha de leitura ou escrita no banco."""


class CodeCollision(Exception):
    """O código já pertence a um link."""


@dataclass(frozen=True)
class Link:
    code: str
    url: str
    status: str
    clicks: int
    created_at: datetime
    last_clicked_at: datetime | None


def _to_text(value: datetime) -> str:
    # largura fixa em UTC: a ordem do texto é a ordem cronológica
    return value.astimezone(UTC).isoformat(timespec="microseconds")


def _to_link(row: tuple) -> Link:
    """Converte uma linha com as colunas de `_COLUMNS`, na mesma ordem."""
    code, url, status, clicks, created_at, last_clicked_at = row
    return Link(
        code=code,
        url=url,
        status=status,
        clicks=clicks,
        created_at=datetime.fromisoformat(created_at),
        last_clicked_at=None
        if last_clicked_at is None
        else datetime.fromisoformat(last_clicked_at),
    )


class Storage:
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """Conexão exclusiva da operação, com commit ou rollback ao sair."""
        try:
            with closing(
                sqlite3.connect(self._db_path, timeout=_BUSY_TIMEOUT_SECONDS)
            ) as connection:
                connection.execute("PRAGMA synchronous = FULL")
                with connection:
                    yield connection
        except sqlite3.Error as error:
            raise StorageError(str(error)) from error

    def init_schema(self) -> None:
        with self._transaction() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(_SCHEMA)
            connection.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")

    def insert_link(self, code: str, url: str, created_at: datetime) -> Link:
        with self._transaction() as connection:
            try:
                connection.execute(
                    "INSERT INTO links (code, url, created_at) VALUES (?, ?, ?)",
                    (code, url, _to_text(created_at)),
                )
            except sqlite3.IntegrityError as error:
                if error.sqlite_errorname != "SQLITE_CONSTRAINT_UNIQUE":
                    raise
                raise CodeCollision(code) from error
        return Link(code, url, "active", 0, created_at.astimezone(UTC), None)

    def get_link(self, code: str) -> Link | None:
        with self._transaction() as connection:
            return self._select(connection, code)

    def list_links(self, limit: int, offset: int) -> tuple[list[Link], int]:
        """Página do mais recente ao mais antigo e o total de links."""
        with self._transaction() as connection:
            # leitura explícita: total e itens vêm do mesmo estado do banco
            connection.execute("BEGIN")
            (total,) = connection.execute("SELECT COUNT(*) FROM links").fetchone()
            rows = connection.execute(
                f"SELECT {_COLUMNS} FROM links "
                "ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                # o SQLite só aceita inteiros de 64 bits
                (limit, min(offset, _MAX_INTEGER)),
            ).fetchall()
        return [_to_link(row) for row in rows], total

    def disable_link(self, code: str) -> Link | None:
        with self._transaction() as connection:
            connection.execute(
                "UPDATE links SET status = 'disabled' WHERE code = ?", (code,)
            )
            return self._select(connection, code)

    @staticmethod
    def _select(connection: sqlite3.Connection, code: str) -> Link | None:
        row = connection.execute(
            f"SELECT {_COLUMNS} FROM links WHERE code = ?", (code,)
        ).fetchone()
        return None if row is None else _to_link(row)
