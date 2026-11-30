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
