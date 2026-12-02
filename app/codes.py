"""Geração do código curto (SPEC §1.5)."""

import secrets
import string

_ALPHABET = string.digits + string.ascii_letters
_LENGTH = 7

RESERVED_NAMES = frozenset(
    {
        "api",
        "docs",
        "redoc",
        "openapi.json",
        "health",
        "metrics",
        "favicon.ico",
        "robots.txt",
    }
)


def generate_code() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(_LENGTH))


def is_code(value: str) -> bool:
    """Tem o formato de um código e não é um nome reservado."""
    return (
        len(value) == _LENGTH
        and all(character in _ALPHABET for character in value)
        and value not in RESERVED_NAMES
    )
