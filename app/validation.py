"""Validação da URL de destino (SPEC §1.6). Funções puras, sem acesso à rede."""

import ipaddress
import re
from dataclasses import dataclass

MAX_URL_LENGTH = 2048

_DEFAULT_PORTS = {"http": 80, "https": 443}
# ASCII imprimível sem espaço e sem < > " { } | \ ^ `
_ALLOWED_CHARS_RE = re.compile(r"[!#-;=?-\[\]_a-z~]+")
_BROKEN_PERCENT_RE = re.compile(r"%(?![0-9A-Fa-f]{2})")
_URL_RE = re.compile(
    r"(?P<scheme>(?i:https?))://(?P<authority>[^/?#]*)(?:[/?#].*)?",
)
_HOST_PORT_RE = re.compile(
    r"(?:\[(?P<ipv6>[0-9A-Fa-f:.]+)\]"
    r"|(?P<name>[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*\.?))"
    r"(?::(?P<port>[0-9]+))?"
)


class UrlRejected(Exception):
    """URL recusada; `code` é o erro de negócio devolvido pela API."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Origin:
    """Host e porta normalizados para a comparação de auto-referência."""

    host: str
    port: int | None  # None quando ausente ou igual à padrão do esquema


def parse_origin(url: str) -> Origin | None:
    """Origem da URL, ou `None` se a sintaxe for inválida."""
    if not _ALLOWED_CHARS_RE.fullmatch(url) or _BROKEN_PERCENT_RE.search(url):
        return None
    parts = _URL_RE.fullmatch(url)
    if parts is None:
        return None
    host_port = parts.group("authority").rpartition("@")[2]
    match = _HOST_PORT_RE.fullmatch(host_port)
    if match is None:
        return None

    ipv6, name, port_text = match.group("ipv6", "name", "port")
    if ipv6 is not None:
        try:
            ipaddress.IPv6Address(ipv6)
        except ValueError:
            return None
        host = ipv6
    else:
        host = name.removesuffix(".")

    port = None
    if port_text is not None:
        port = int(port_text)
        if not 1 <= port <= 65535:
            return None
        if port == _DEFAULT_PORTS[parts.group("scheme").lower()]:
            port = None
    return Origin(host.lower(), port)


def validate_url(url: str, public_base_url: str) -> None:
    """Levanta `UrlRejected` na primeira regra violada: tamanho, sintaxe, destino."""
    if len(url) > MAX_URL_LENGTH:
        raise UrlRejected("url_too_long")
    origin = parse_origin(url)
    if origin is None:
        raise UrlRejected("invalid_url")
    if origin == parse_origin(public_base_url):
        raise UrlRejected("self_referencing_url")
