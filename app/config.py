"""Configuração lida das variáveis de ambiente (SPEC §1.1)."""

import os
import re

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.validation import parse_origin

# sem userinfo, caminho, query ou fragmento; barra final tolerada
_ONLY_ORIGIN_RE = re.compile(r"[^/?#@]+//[^/?#@]+/?")


class Settings(BaseModel):
    # os valores recebidos não podem aparecer em mensagens de erro (nem em logs)
    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    api_key: SecretStr = Field(min_length=1)
    public_base_url: str
    db_path: str = Field(min_length=1)

    @field_validator("public_base_url")
    @classmethod
    def _check_base_url(cls, value: str) -> str:
        if parse_origin(value) is None or not _ONLY_ORIGIN_RE.fullmatch(value):
            raise ValueError("esperado http(s)://host[:porta]")
        return value.removesuffix("/")

    @classmethod
    def from_env(cls, db_path: str | None = None) -> "Settings":
        """Lê o ambiente; `db_path`, se informado, prevalece sobre a variável."""
        values = {
            "api_key": os.environ.get("LINKCURTO_API_KEY"),
            "public_base_url": os.environ.get("LINKCURTO_PUBLIC_BASE_URL"),
            "db_path": os.environ.get("LINKCURTO_DB_PATH")
            if db_path is None
            else db_path,
        }
        return cls.model_validate(
            {name: value for name, value in values.items() if value is not None}
        )
