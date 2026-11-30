"""Critérios de aceite de docs/SPEC.md §4, um teste por CA.

Contrato assumido da aplicação:

- `app.main.create_app(db_path)`; chave e URL pública base vêm do ambiente.
- `app.main` importa `generate_code` de `app.codes` e o resolve no próprio módulo.
- `app.storage.Storage(db_path)` e `StorageError`, conforme PLAN §1.1.

Os módulos de `app` são importados dentro dos testes para que cada CA falhe
individualmente, em vez de um único erro de coleta.
"""

import ast
import contextlib
import importlib
import logging
import os
import re
import socket
import sqlite3
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]

API_KEY = "test-key"
BASE_URL = "https://sho.rt"
AUTH = {"X-API-Key": API_KEY}
DEST = "https://example.com/pagina?x=1"

DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z")
CODE_RE = re.compile(r"[0-9A-Za-z]{7}")
LINK_FIELDS = {
    "code",
    "short_url",
    "url",
    "status",
    "clicks",
    "created_at",
    "last_clicked_at",
}

Link = dict[str, Any]


# --------------------------------------------------------------------------- apoio


def load(module: str) -> Any:
    return importlib.import_module(module)


def build_app(db_path: str | None) -> FastAPI:
    return load("app.main").create_app(db_path)


def storage_error() -> type[Exception]:
    return load("app.storage").StorageError


def parse_date(value: str) -> datetime:
    assert DATE_RE.fullmatch(value), value
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)


class Api:
    """Aplicação sobre o banco temporário, iniciada no primeiro uso."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._client: TestClient | None = None

    def start(self, **client_options: Any) -> TestClient:
        assert self._client is None, "aplicação já iniciada"
        client = TestClient(
            build_app(self.db_path), follow_redirects=False, **client_options
        )
        client.__enter__()
        self._client = client
        return client

    def stop(self) -> None:
        if self._client is not None:
            client, self._client = self._client, None
            client.__exit__(None, None, None)

    @property
    def client(self) -> TestClient:
        return self._client or self.start()

    @property
    def storage(self) -> Any:
        self.client  # noqa: B018 - garante o schema criado
        return load("app.storage").Storage(self.db_path)

    def post(self, url: str) -> httpx.Response:
        return self.client.post("/api/links", json={"url": url}, headers=AUTH)

    def create(self, url: str = DEST) -> Link:
        response = self.post(url)
        assert response.status_code == 201, response.text
        return response.json()

    def show(self, code: str) -> Link:
        response = self.client.get(f"/api/links/{code}", headers=AUTH)
        assert response.status_code == 200, response.text
        return response.json()

    def listing(self, **params: int) -> dict[str, Any]:
        response = self.client.get("/api/links", params=params, headers=AUTH)
        assert response.status_code == 200, response.text
        return response.json()

    def total(self) -> int:
        return self.listing()["total"]

    def deactivate(self, code: str) -> Link:
        response = self.client.post(f"/api/links/{code}/deactivate", headers=AUTH)
        assert response.status_code == 200, response.text
        return response.json()

    def hit(self, code: str, **headers: str) -> httpx.Response:
        return self.client.get(f"/{code}", headers=headers)


@pytest.fixture
def db_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    path = str(tmp_path / "links.db")
    monkeypatch.setenv("LINKCURTO_API_KEY", API_KEY)
    monkeypatch.setenv("LINKCURTO_PUBLIC_BASE_URL", BASE_URL)
    monkeypatch.setenv("LINKCURTO_DB_PATH", path)
    return path


@pytest.fixture
def api(db_path: str) -> Iterator[Api]:
    instance = Api(db_path)
    yield instance
    instance.stop()


def fake_generator(monkeypatch: pytest.MonkeyPatch, *codes: str) -> list[str]:
    """Substitui o gerador; o último código se repete. Devolve os já entregues.

    Deve ser chamado antes de a aplicação ser iniciada.
    """
    main = load("app.main")
    delivered: list[str] = []

    def generate(*_args: object, **_kwargs: object) -> str:
        code = codes[min(len(delivered), len(codes) - 1)]
        delivered.append(code)
        return code

    monkeypatch.setattr(main, "generate_code", generate)
    return delivered


def break_storage(monkeypatch: pytest.MonkeyPatch, *methods: str) -> None:
    storage = load("app.storage")
    error = storage_error()

    def fail(*_args: object, **_kwargs: object) -> None:
        raise error("falha simulada")

    for method in methods:
        monkeypatch.setattr(storage.Storage, method, fail)


def spy_clicks(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    """Registra o instante que a aplicação passa a cada gravação de clique."""
    storage = load("app.storage")
    original: Callable[..., Any] = storage.Storage.record_click
    instants: list[datetime] = []

    def record_click(self: Any, code: str, at: datetime) -> Any:
        instants.append(at)
        return original(self, code, at)

    monkeypatch.setattr(storage.Storage, "record_click", record_click)
    return instants


def management_calls(
    client: TestClient, code: str, headers: dict[str, str]
) -> list[httpx.Response]:
    return [
        client.post("/api/links", json={"url": DEST}, headers=headers),
        client.get("/api/links", headers=headers),
        client.get(f"/api/links/{code}", headers=headers),
        client.post(f"/api/links/{code}/deactivate", headers=headers),
    ]


def assert_error(response: httpx.Response, status: int, detail: str) -> None:
    assert response.status_code == status, response.text
    assert response.json() == {"detail": detail}


def assert_rejected(api: Api, urls: list[str], detail: str) -> None:
    for url in urls:
        response = api.post(url)
        assert response.status_code == 422, f"{url!r}: {response.text}"
        assert response.json() == {"detail": detail}, repr(url)
    assert api.total() == 0


def assert_accepted(api: Api, urls: list[str]) -> None:
    for url in urls:
        response = api.post(url)
        assert response.status_code == 201, f"{url!r}: {response.text}"
        assert response.json()["url"] == url


def assert_startup_fails(db_path: str | None, case: str) -> None:
    load("app.main")  # falha de import não pode contar como falha de inicialização
    started = False
    with contextlib.suppress(Exception, SystemExit), TestClient(build_app(db_path)):
        started = True
    assert not started, f"a aplicação iniciou com {case}"


def assert_startup_succeeds(db_path: str) -> None:
    with TestClient(build_app(db_path)):
        pass


# ------------------------------------------------------ configuração e autenticação


def test_ca01_inicializacao_falha_sem_variavel_obrigatoria(
    db_path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert_startup_succeeds(db_path)  # controle: a configuração completa inicia

    for name in ("LINKCURTO_API_KEY", "LINKCURTO_PUBLIC_BASE_URL"):
        with monkeypatch.context() as patch:
            patch.delenv(name)
            assert_startup_fails(db_path, f"{name} ausente")

    with monkeypatch.context() as patch:
        patch.setenv("LINKCURTO_API_KEY", "")
        assert_startup_fails(db_path, "chave vazia")

    with monkeypatch.context() as patch:
        patch.delenv("LINKCURTO_DB_PATH")
        assert_startup_fails(None, "caminho do banco ausente")


def test_ca02_inicializacao_falha_com_url_base_invalida(
    db_path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    for valid in (BASE_URL, f"{BASE_URL}/", "http://localhost:8000"):
        monkeypatch.setenv("LINKCURTO_PUBLIC_BASE_URL", valid)
        assert_startup_succeeds(db_path)

    for invalid in (
        "ftp://sho.rt",
        "sho.rt",
        "https://",
        "https://:443",
        "https://sho.rt/caminho",
        "https://sho.rt?x=1",
        "https://sho.rt#frag",
        "https://user@sho.rt",
        "https://user:senha@sho.rt",
    ):
        monkeypatch.setenv("LINKCURTO_PUBLIC_BASE_URL", invalid)
        assert_startup_fails(db_path, f"URL base {invalid!r}")


def test_ca03_rotas_de_gestao_sem_chave_respondem_401(api: Api) -> None:
    link = api.create()
    before = api.listing()

    for response in management_calls(api.client, link["code"], {}):
        assert_error(response, 401, "unauthorized")

    assert api.listing() == before


def test_ca04_rotas_de_gestao_com_chave_errada_respondem_401(api: Api) -> None:
    link = api.create()
    before = api.listing()

    for key in ("", "errada", API_KEY[:-1], API_KEY.upper()):
        for response in management_calls(api.client, link["code"], {"X-API-Key": key}):
            assert_error(response, 401, "unauthorized")

    assert api.listing() == before


def test_ca05_autenticacao_precede_validacao_do_corpo(api: Api) -> None:
    for body in (b'{"url":', b"{}", b'{"url": "nao-e-url"}'):
        response = api.client.post(
            "/api/links", content=body, headers={"Content-Type": "application/json"}
        )
        assert_error(response, 401, "unauthorized")

    assert api.total() == 0


def test_ca06_get_e_head_do_redirect_sao_publicos(api: Api) -> None:
    code = api.create()["code"]

    assert api.client.get(f"/{code}").status_code == 302
    assert api.client.head(f"/{code}").status_code == 302


# ------------------------------------------------------------------------- criação


def test_ca07_criacao_devolve_link_completo(api: Api) -> None:
    url = "https://Example.com/Pagina?x=1"
    response = api.post(url)

    assert response.status_code == 201, response.text
    link = response.json()
    assert set(link) == LINK_FIELDS
    assert CODE_RE.fullmatch(link["code"])
    assert link["status"] == "active"
    assert link["clicks"] == 0
    assert link["last_clicked_at"] is None
    assert link["url"] == url
    assert link["short_url"] == f"{BASE_URL}/{link['code']}"
    parse_date(link["created_at"])
    assert response.headers["location"] == f"/api/links/{link['code']}"


def test_ca08_urls_validas_sao_aceitas_sem_normalizacao(api: Api) -> None:
    assert_accepted(
        api,
        [
            "http://example.com",
            "HTTPS://example.com/x",
            "https://example.com:8080/x",
            "https://example.com/?a=1&b=2",
            "https://example.com/pagina#secao",
            "https://example.com/a%20b%C3%A7",
            "http://93.184.216.34/x",
            "http://[2001:db8::1]:8080/x",
            "http://localhost/x",
            "http://192.168.0.10/x",
            "https://usuario:senha@example.com/x",
            "https://xn--exmplo-cua.com/x",
        ],
    )


def test_ca09_urls_sintaticamente_invalidas_sao_recusadas(api: Api) -> None:
    forbidden = ["<", ">", '"', "{", "}", "|", "\\", "^", "`"]
    assert_rejected(
        api,
        [
            "",
            "apenas texto",
            "texto",
            "//example.com",
            "http:example.com",
            "http://",
            "http://:80",
            "http://example.com:0",
            "http://example.com:65536",
            "http://example.com:abc",
            "http://example..com",
            "http://.example.com",
            "http://[2001:db8::1",
            " https://example.com",
            "https://exa mple.com",
            "https://example.com/a b",
            "https://example.com ",
            "https://example.com/\nx",
            "https://example.com/\n",
            *[f"https://example.com/{char}" for char in forbidden],
            "https://exémplo.com",
            "https://example.com/ação",
            "https://example.com/%zz",
            "https://example.com/%a",
            "https://example.com/%",
        ],
        "invalid_url",
    )


def test_ca10_esquemas_nao_http_sao_recusados(api: Api) -> None:
    assert_rejected(
        api,
        [
            "ftp://example.com/arquivo",
            "javascript:alert(1)",
            "data:text/plain,oi",
            "file:///etc/passwd",
            "mailto:alguem@example.com",
        ],
        "invalid_url",
    )


def test_ca11_limite_de_tamanho_da_url(api: Api) -> None:
    prefix = "https://example.com/"
    longest = prefix + "a" * (2048 - len(prefix))
    too_long = longest + "a"
    assert (len(longest), len(too_long)) == (2048, 2049)

    assert_accepted(api, [longest])
    assert_error(api.post(too_long), 422, "url_too_long")
    assert api.total() == 1


def test_ca12_auto_referencia_e_recusada(api: Api) -> None:
    assert_rejected(
        api,
        [
            "https://sho.rt",
            "https://SHO.rt/abc",
            "https://sho.rt:443/x",
            "http://sho.rt/x",
            "http://sho.rt:80",
            "https://sho.rt./x",
            "https://u:p@sho.rt/x",
        ],
        "self_referencing_url",
    )


def test_ca13_hosts_e_portas_diferentes_nao_sao_auto_referencia(api: Api) -> None:
    assert_accepted(
        api,
        [
            "https://sub.sho.rt",
            "https://sho.rt.example.com",
            "https://sho.rt:8443",
            "http://sho.rt:443",
            "https://example.com/?u=https://sho.rt",
        ],
    )


def test_ca14_auto_referencia_considera_porta_da_base(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LINKCURTO_PUBLIC_BASE_URL", "http://localhost:8000")

    assert_error(api.post("http://LOCALHOST:8000/x"), 422, "self_referencing_url")
    assert_accepted(api, ["http://localhost/x"])


def test_ca15_erro_estrutural_usa_formato_padrao(api: Api) -> None:
    for body in (b'{"url":', b"{}", b'{"url": null}', b'{"url": 123}'):
        response = api.client.post(
            "/api/links",
            content=body,
            headers={**AUTH, "Content-Type": "application/json"},
        )
        assert response.status_code == 422, f"{body!r}: {response.text}"
        assert isinstance(response.json()["detail"], list), body

    assert api.total() == 0


def test_ca16_criacao_nao_acessa_o_destino(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    api.start()  # o event loop usa sockets locais; bloquear só depois de iniciar
    attempts: list[object] = []

    def refuse(*args: object, **_kwargs: object) -> None:
        attempts.append(args)
        raise OSError("conexão de saída bloqueada no teste")

    with monkeypatch.context() as patch:
        patch.setattr(socket.socket, "connect", refuse)
        patch.setattr(socket.socket, "connect_ex", refuse)
        patch.setattr(socket, "create_connection", refuse)
        patch.setattr(socket, "getaddrinfo", refuse)
        response = api.post("https://destino-que-nao-resolve.invalid/x")

    assert response.status_code == 201, response.text
    assert attempts == []


# -------------------------------------------------------------------- código curto


def test_ca17_codigos_gerados_tem_formato_e_sao_distintos(api: Api) -> None:
    codes = [api.create()["code"] for _ in range(100)]

    assert all(CODE_RE.fullmatch(code) for code in codes)
    assert len(set(codes)) == 100


def test_ca18_colisao_com_codigo_existente_gera_outro(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_generator(monkeypatch, "aaaaaaa", "bbbbbbb", "aaaaaaa", "bbbbbbb", "ccccccc")
    api.create("https://example.com/ativo")
    api.create("https://example.com/desativado")
    api.storage.disable_link("bbbbbbb")
    before = api.listing()["items"]

    created = api.create("https://example.com/novo")

    assert created["code"] == "ccccccc"
    after = {item["code"]: item for item in api.listing()["items"]}
    assert [after[item["code"]] for item in before] == before


def test_ca19_nome_reservado_gera_outro_codigo(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_generator(monkeypatch, "metrics", "abcdefg")

    assert api.create()["code"] == "abcdefg"


def test_ca20_sem_codigo_livre_responde_503_apos_10_tentativas(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    delivered = fake_generator(monkeypatch, "aaaaaaa")
    api.create()
    delivered_before = len(delivered)

    response = api.post("https://example.com/outro")

    assert_error(response, 503, "storage_unavailable")
    assert len(delivered) - delivered_before == 10
    assert api.total() == 1


def test_ca21_codigos_diferem_por_caixa(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_generator(monkeypatch, "abcdefg", "ABCDEFG")
    lower = api.create("https://example.com/minusculo")
    upper = api.create("https://example.com/maiusculo")

    assert (lower["code"], upper["code"]) == ("abcdefg", "ABCDEFG")
    for link in (lower, upper):
        response = api.hit(link["code"])
        assert response.status_code == 302
        assert response.headers["location"] == link["url"]


def test_ca22_mesma_url_gera_links_independentes(api: Api) -> None:
    first = api.create()
    second = api.create()
    assert first["code"] != second["code"]

    assert api.hit(first["code"]).status_code == 302

    assert api.show(first["code"])["clicks"] == 1
    assert api.show(second["code"])["clicks"] == 0


# ---------------------------------------------------------- redirecionamento/cliques


def test_ca23_redirect_ativo(api: Api) -> None:
    link = api.create()

    response = api.hit(link["code"])

    assert response.status_code == 302
    assert response.headers["location"] == link["url"]
    assert response.headers["cache-control"] == "no-store"


def test_ca24_cada_get_conta_um_clique(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    instants = spy_clicks(monkeypatch)
    code = api.create()["code"]
    agents = ["Mozilla/5.0", "Googlebot/2.1", "Slackbot-LinkExpanding 1.0"]

    for agent in agents[:-1]:
        assert api.hit(code, **{"User-Agent": agent}).status_code == 302
    before_last = datetime.now(UTC)
    assert api.hit(code, **{"User-Agent": agents[-1]}).status_code == 302
    after_last = datetime.now(UTC)

    link = api.show(code)
    assert link["clicks"] == 3
    assert len(instants) == 3
    last = parse_date(link["last_clicked_at"])
    assert last == instants[-1]
    assert before_last <= last <= after_last


def test_ca25_head_nao_conta_clique(api: Api) -> None:
    code = api.create()["code"]
    get = api.hit(code)
    before = api.show(code)

    head = api.client.head(f"/{code}")

    assert head.status_code == 302
    assert head.headers["location"] == get.headers["location"]
    assert head.headers["cache-control"] == get.headers["cache-control"]
    assert head.content == b""
    assert api.show(code) == before


def test_ca26_cliques_concorrentes_sao_todos_contados(api: Api) -> None:
    code = api.create()["code"]

    with ThreadPoolExecutor(max_workers=20) as pool:
        statuses = list(pool.map(lambda _: api.hit(code).status_code, range(100)))

    assert statuses == [302] * 100
    assert api.show(code)["clicks"] == 100


def test_ca27_ultimo_clique_nunca_retrocede(api: Api) -> None:
    code = api.create()["code"]
    earlier = datetime(2030, 1, 1, 10, 0, 0, 1, tzinfo=UTC)
    later = datetime(2030, 1, 1, 12, 0, 0, 2, tzinfo=UTC)
    api.storage.record_click(code, later)

    api.storage.record_click(code, earlier)

    link = api.show(code)
    assert link["clicks"] == 2
    assert parse_date(link["last_clicked_at"]) == later


def test_ca28_falha_ao_gravar_clique_mantem_redirect(
    api: Api, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    link = api.create()
    break_storage(monkeypatch, "record_click")

    with caplog.at_level(logging.DEBUG):
        response = api.hit(link["code"])

    assert response.status_code == 302
    assert response.headers["location"] == link["url"]
    assert response.headers["cache-control"] == "no-store"
    assert any(
        record.levelno == logging.ERROR and link["code"] in record.getMessage()
        for record in caplog.records
    )
    assert api.show(link["code"])["clicks"] == 0


def test_ca29_falha_de_leitura_no_redirect_responde_503(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    code = api.create()["code"]
    break_storage(monkeypatch, "get_link")

    assert_error(api.hit(code), 503, "storage_unavailable")
    assert api.client.head(f"/{code}").status_code == 503


def test_ca30_codigo_inexistente_responde_404(api: Api) -> None:
    assert_error(api.hit("zzzzzzz"), 404, "not_found")
    assert api.client.head("/zzzzzzz").status_code == 404


def test_ca31_codigo_e_sensivel_a_caixa(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_generator(monkeypatch, "abcdefg")
    api.create()

    assert_error(api.hit("ABCDEFG"), 404, "not_found")
    assert api.show("abcdefg")["clicks"] == 0


def test_ca32_formato_invalido_e_reservados_nao_consultam_banco(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    api.start()
    break_storage(monkeypatch, "get_link", "record_click")

    for path in ("/abc123", "/abc12345", "/abc-123", "/abc_123", "/metrics"):
        response = api.client.get(path)
        assert response.status_code == 404, f"{path}: {response.text}"
        assert response.json() == {"detail": "not_found"}, path

    assert api.client.get("/openapi.json").status_code == 200
    assert api.client.get("/docs").status_code == 200


# ------------------------------------------------------------------------ consulta


def test_ca33_consulta_de_link_nunca_clicado(api: Api) -> None:
    created = api.create()

    link = api.show(created["code"])

    assert link == created
    assert link["clicks"] == 0
    assert link["last_clicked_at"] is None


def test_ca34_consulta_devolve_contagem_e_nao_conta(api: Api) -> None:
    code = api.create()["code"]
    api.hit(code)
    before_last = datetime.now(UTC)
    api.hit(code)
    after_last = datetime.now(UTC)

    first = api.show(code)
    second = api.show(code)

    assert first["clicks"] == second["clicks"] == 2
    assert first["last_clicked_at"] == second["last_clicked_at"]
    assert before_last <= parse_date(first["last_clicked_at"]) <= after_last


def test_ca35_consulta_de_codigo_inexistente_responde_404(api: Api) -> None:
    for code in ("zzzzzzz", "abc", "abc-def_", "metrics"):
        response = api.client.get(f"/api/links/{code}", headers=AUTH)
        assert_error(response, 404, "not_found")


# ------------------------------------------------------------------------ listagem


def test_ca36_listagem_vazia(api: Api) -> None:
    assert api.listing() == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_ca37_paginacao_padrao_em_ordem_decrescente(api: Api) -> None:
    codes = [api.create()["code"] for _ in range(25)]

    first = api.listing()
    second = api.listing(offset=20)

    assert (first["total"], first["limit"], first["offset"]) == (25, 20, 0)
    assert (second["total"], second["limit"], second["offset"]) == (25, 20, 20)
    assert len(first["items"]) == 20
    assert len(second["items"]) == 5
    listed = [item["code"] for item in first["items"] + second["items"]]
    assert listed == codes[::-1]


def test_ca38_empate_de_data_segue_ordem_inversa_de_insercao(api: Api) -> None:
    instant = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    codes = ["bbbbbbb", "ccccccc", "aaaaaaa"]  # ordem alfabética não coincide
    storage = api.storage
    for code in codes:
        storage.insert_link(code, DEST, instant)

    listed = [
        [item["code"] for item in api.listing(limit=1, offset=offset)["items"]]
        for offset in range(3)
    ]

    assert listed == [["aaaaaaa"], ["ccccccc"], ["bbbbbbb"]]


def test_ca39_listagem_inclui_desativados_com_dados_corretos(api: Api) -> None:
    clicked = api.create()["code"]
    disabled = api.create()["code"]
    untouched = api.create()["code"]
    for code in (clicked, clicked, disabled):
        assert api.hit(code).status_code == 302
    api.deactivate(disabled)

    items = {item["code"]: item for item in api.listing()["items"]}

    assert set(items) == {clicked, disabled, untouched}
    expected = {
        clicked: ("active", 2),
        disabled: ("disabled", 1),
        untouched: ("active", 0),
    }
    for code, (status, clicks) in expected.items():
        assert (items[code]["status"], items[code]["clicks"]) == (status, clicks)
    parse_date(items[clicked]["last_clicked_at"])
    parse_date(items[disabled]["last_clicked_at"])
    assert items[untouched]["last_clicked_at"] is None


def test_ca40_limites_validos_de_paginacao(api: Api) -> None:
    for _ in range(3):
        api.create()

    assert len(api.listing(limit=1)["items"]) == 1
    assert len(api.listing(limit=100)["items"]) == 3
    beyond = api.listing(offset=10)
    assert beyond["items"] == []
    assert beyond["total"] == 3


def test_ca41_parametros_de_paginacao_invalidos_respondem_422(api: Api) -> None:
    for query in ("limit=0", "limit=101", "limit=abc", "offset=-1", "offset=abc"):
        response = api.client.get(f"/api/links?{query}", headers=AUTH)
        assert response.status_code == 422, f"{query}: {response.text}"
        assert isinstance(response.json()["detail"], list), query


# --------------------------------------------------------------------- desativação


def test_ca42_desativacao_preserva_dados(api: Api) -> None:
    code = api.create()["code"]
    api.hit(code)
    api.hit(code)
    before = api.show(code)

    after = api.deactivate(code)

    assert after == {**before, "status": "disabled"}
    assert api.show(code) == after


def test_ca43_desativacao_e_idempotente(api: Api) -> None:
    code = api.create()["code"]
    api.hit(code)
    first = api.deactivate(code)

    second = api.deactivate(code)

    assert second == first
    assert second["status"] == "disabled"


def test_ca44_desativar_codigo_inexistente_responde_404(api: Api) -> None:
    response = api.client.post("/api/links/zzzzzzz/deactivate", headers=AUTH)

    assert_error(response, 404, "not_found")


def test_ca45_link_desativado_responde_410(api: Api) -> None:
    code = api.create()["code"]
    api.hit(code)
    before = api.deactivate(code)

    get = api.hit(code)
    head = api.client.head(f"/{code}")

    assert_error(get, 410, "link_disabled")
    assert head.status_code == 410
    assert "location" not in get.headers
    assert "location" not in head.headers
    assert api.show(code) == before


def test_ca46_clique_em_link_desativado_nao_e_contado(api: Api) -> None:
    code = api.create()["code"]
    api.hit(code)
    before = api.deactivate(code)

    api.storage.record_click(code, datetime(2030, 1, 1, tzinfo=UTC))

    assert api.show(code) == before


def test_ca47_so_existem_as_rotas_da_spec(api: Api) -> None:
    paths = api.client.get("/openapi.json").json()["paths"]
    operations = {
        (method.upper(), path)
        for path, item in paths.items()
        for method in item
        if path not in {"/docs", "/redoc", "/openapi.json"}
    }

    assert operations == {
        ("POST", "/api/links"),
        ("GET", "/api/links"),
        ("GET", "/api/links/{code}"),
        ("POST", "/api/links/{code}/deactivate"),
        ("GET", "/{code}"),
        ("HEAD", "/{code}"),
    }

    code = api.create()["code"]
    before = api.show(code)
    body = {"url": "https://example.com/alterado", "status": "disabled"}
    for method in ("PUT", "PATCH", "DELETE"):
        response = api.client.request(
            method, f"/api/links/{code}", json=body, headers=AUTH
        )
        assert response.status_code in (404, 405), f"{method}: {response.text}"
    assert api.show(code) == before


# -------------------------------------------------------------- falhas e operação


def test_ca48_falha_de_banco_na_gestao_responde_503(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    code = api.create()["code"]
    break_storage(
        monkeypatch,
        "insert_link",
        "get_link",
        "list_links",
        "disable_link",
        "record_click",
    )

    for response in management_calls(api.client, code, AUTH):
        assert_error(response, 503, "storage_unavailable")


def test_ca49_dados_persistem_entre_reinicios(api: Api) -> None:
    active = api.create("https://example.com/ativo")["code"]
    disabled = api.create("https://example.com/desativado")["code"]
    api.hit(active)
    api.hit(disabled)
    api.deactivate(disabled)
    before = api.listing()

    api.stop()
    api.start()

    assert api.listing() == before
    response = api.hit(active)
    assert response.status_code == 302
    assert response.headers["location"] == "https://example.com/ativo"
    assert api.show(active)["clicks"] == 2
    assert api.hit(disabled).status_code == 410


def test_ca50_backup_com_aplicacao_em_uso(api: Api, tmp_path: Path) -> None:
    active = api.create("https://example.com/ativo")["code"]
    disabled = api.create("https://example.com/desativado")["code"]
    api.hit(active)
    api.hit(disabled)
    api.deactivate(disabled)
    at_backup = api.listing()
    destination = tmp_path / "backup.db"

    result = subprocess.run(
        [sys.executable, "-m", "app.backup", str(destination)],
        check=False,
        cwd=ROOT,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr

    api.hit(active)  # posterior ao backup: não pode aparecer na cópia
    api.create("https://example.com/depois")

    restored = Api(str(destination))
    try:
        assert restored.listing() == at_backup
        assert restored.hit(active).status_code == 302
        assert restored.hit(disabled).status_code == 410
    finally:
        restored.stop()


def test_ca51_logs_nao_registram_dados_sensiveis(
    db_path: str,
    api: Api,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    secret_key = "chave-correta-7f3a9c"
    wrong_key = "chave-errada-b41d2e"
    client_ip = "203.0.113.77"
    user_agent = "AgenteIdentificavel/9.9"
    referrer = "https://referrer-identificavel.example/pagina"
    monkeypatch.setenv("LINKCURTO_API_KEY", secret_key)
    caplog.set_level(logging.NOTSET)
    client = api.start(client=(client_ip, 54321))
    headers = {"User-Agent": user_agent, "Referer": referrer}
    authorized = {**headers, "X-API-Key": secret_key}

    created = client.post("/api/links", json={"url": DEST}, headers=authorized)
    assert created.status_code == 201, created.text
    code = created.json()["code"]
    assert client.get(f"/api/links/{code}", headers=authorized).status_code == 200
    assert client.get(f"/{code}", headers=headers).status_code == 302
    unauthorized = client.get("/api/links", headers={**headers, "X-API-Key": wrong_key})
    assert unauthorized.status_code == 401
    break_storage(monkeypatch, "record_click")
    assert client.get(f"/{code}", headers=headers).status_code == 302

    # httpx/httpcore são o cliente de teste, não a aplicação
    records = [
        record
        for record in caplog.records
        if record.name.split(".")[0] not in {"httpx", "httpcore"}
    ]
    assert any(record.levelno == logging.ERROR for record in records)
    formatter = logging.Formatter()
    output = capfd.readouterr()
    logged = "\n".join(
        [formatter.format(record) + repr(vars(record)) for record in records]
        + [output.out, output.err]
    )
    for value in (secret_key, wrong_key, client_ip, user_agent, referrer):
        assert value not in logged, value


def test_ca52_schema_nao_guarda_dados_extras(api: Api) -> None:
    api.create()
    connection = sqlite3.connect(api.db_path)
    try:
        tables = [
            name
            for (name,) in connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        columns = {
            row[1]
            for table in tables
            for row in connection.execute(f'PRAGMA table_info("{table}")')
        }
    finally:
        connection.close()

    required = {"code", "url", "status", "clicks", "created_at", "last_clicked_at"}
    assert required <= columns
    assert columns <= required | {"id"}


def test_ca53_somente_storage_importa_sqlite3() -> None:
    app_dir = ROOT / "app"
    importers: set[str] = set()

    for source in app_dir.rglob("*.py"):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            else:
                continue
            if any(module.split(".")[0] == "sqlite3" for module in modules):
                importers.add(source.relative_to(app_dir).as_posix())

    assert importers == {"storage.py"}


@pytest.mark.load
def test_ca54_carga_de_redirecionamentos(db_path: str) -> None:
    load("app.main")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    script = (
        "import sys, uvicorn; from app.main import create_app; "
        "uvicorn.run(create_app(sys.argv[1]), host='127.0.0.1', "
        "port=int(sys.argv[2]), workers=1, access_log=False, log_level='warning')"
    )
    server = subprocess.Popen(
        [sys.executable, "-c", script, db_path, str(port)], cwd=ROOT
    )
    try:
        base = f"http://127.0.0.1:{port}"
        with httpx.Client(base_url=base, timeout=5, trust_env=False) as client:
            deadline = time.monotonic() + 15
            while True:
                try:
                    client.get("/openapi.json")
                    break
                except httpx.TransportError:
                    assert server.poll() is None, "uvicorn encerrou"
                    assert time.monotonic() < deadline, "uvicorn não respondeu"
                    time.sleep(0.1)
            created = client.post("/api/links", json={"url": DEST}, headers=AUTH)
            assert created.status_code == 201, created.text
            code = created.json()["code"]

            def timed_hit(scheduled: float) -> tuple[int, float]:
                time.sleep(max(0.0, scheduled - time.monotonic()))
                started = time.perf_counter()
                status = client.get(f"/{code}").status_code
                return status, time.perf_counter() - started

            start = time.monotonic() + 0.5
            schedule = [start + index / 10 for index in range(300)]
            with ThreadPoolExecutor(max_workers=20) as pool:
                results = list(pool.map(timed_hit, schedule))

            link = client.get(f"/api/links/{code}", headers=AUTH).json()
    finally:
        server.terminate()
        server.wait(timeout=10)

    assert [status for status, _ in results] == [302] * 300
    assert link["clicks"] == 300
    latencies = sorted(latency for _, latency in results)
    assert latencies[int(0.95 * len(latencies)) - 1] < 0.200
