# PLAN — linkcurto

Implementa a [SPEC.md](SPEC.md).

## 1. Arquitetura

```
HTTP ─> main.py ─> api/redirect ─> validation.py / codes.py
             │            │
         auth.py      storage.py ─> SQLite
```

| Módulo | Responsabilidade | Não faz |
|---|---|---|
| `app/main.py` | `create_app(db_path=None)`, montagem das rotas, handler de `StorageError` → 503; expõe `app` | regra de negócio |
| `app/config.py` | `Settings` (Pydantic) a partir do ambiente e validação | ler `.env` |
| `app/auth.py` | verificação de `X-API-Key` em tempo constante, antes do parse do corpo | |
| `app/models.py` | modelos Pydantic de request/response e formato das datas | |
| `app/validation.py` | funções puras: tamanho, sintaxe e auto-referência da URL | acessar rede |
| `app/codes.py` | geração base62, formato, nomes reservados | acessar banco |
| `app/api.py` | rotas `/api/links` e laço de colisão | SQL |
| `app/redirect.py` | `GET`/`HEAD /{code}`, registro do clique tolerante a falha | SQL |
| `app/storage.py` | único acesso ao `sqlite3`: schema, consultas, clique atômico, backup | conhecer HTTP |
| `app/backup.py` | CLI `python -m app.backup <destino>` | importar `sqlite3` |

### 1.1 Interface do armazenamento
`Storage(db_path)`:

| Método | Contrato |
|---|---|
| `init_schema()` | cria tabelas se não existirem |
| `insert_link(code, url, created_at)` | levanta `CodeCollision` se o código existir |
| `get_link(code)` | devolve o link ou `None` |
| `list_links(limit, offset)` | devolve itens e total |
| `record_click(code, at)` | um único `UPDATE`, só em link ativo; mantém a maior data |
| `disable_link(code)` | idempotente; devolve o link ou `None` |
| `backup_to(path)` | cópia consistente via API de backup |

Erros do `sqlite3` saem do módulo como `StorageError`.

### 1.2 Pontos de teste
- `create_app` recebe o caminho do banco, que prevalece sobre `LINKCURTO_DB_PATH`; chave e URL pública base vêm do ambiente.
- `app.main` importa `generate_code` de `app.codes` e o resolve no próprio módulo a cada chamada, para que os testes o substituam.
- Falhas de banco são simuladas com `monkeypatch` nos métodos de `Storage`.
- Cada teste usa um banco em `tmp_path` e `TestClient` como context manager (executa o lifespan).
- O nome do teste inclui o CA: `test_ca23_redirect_ativo`.

### 1.3 Cuidados
- O ambiente só é lido no lifespan: importar `app.main` não exige variáveis.
- O FastAPI interpreta o JSON antes de resolver dependências; um `Depends` simples não atende CA-05. Usar middleware em `/api/` ou rota customizada.
- A rota `/{code}` é registrada por último, para não capturar `/docs` e `/openapi.json`.
- Rotas `def` (não `async`), pois o `sqlite3` é bloqueante.
- Comparar a chave com `hmac.compare_digest` sobre bytes.

## 2. Tasks

Em cada task: escrever os testes dos CAs, vê-los falhar, implementar até passarem, rodar `ruff` e `pytest -q`. Testes não são alterados para passar; se a spec estiver errada, corrige-se a spec primeiro, no mesmo PR.

| Task | Entrega | CAs | Depende de |
|---|---|---|---|
| T01 | Esqueleto: `app/`, `tests/`, `pyproject.toml` (pytest, ruff, marker `load` excluído por padrão), fixtures; `config.py` e `create_app` | CA-01, CA-02 | — |
| T02 | `storage.py`: schema, inserção, leitura, desativação, `StorageError` | CA-52, CA-53 | T01 |
| T03 | `auth.py` aplicada a `/api/` | CA-05 | T01, T12 (CA-05) |
| T04 | `validation.py` | CA-09 a CA-14 | T03, T05, T12 (CA-09 a CA-12) |
| T05 | `POST /api/links` (caminho feliz e erros estruturais) e `models.py` | CA-07, CA-08, CA-15, CA-16 | T02, T03, T12 (CA-15) |
| T06 | `codes.py` e laço de colisão | CA-17 a CA-20 | T05 |
| T07 | `GET /{code}`: 302, 404, formato e reservados | CA-21, CA-23 | T05, T06 |
| T08 | Contagem atômica de cliques | CA-22, CA-24, CA-26, CA-27, CA-32, CA-34 | T07, T09 |
| T09 | `GET /api/links/{code}` | CA-31, CA-33, CA-35 | T07 |
| T10 | `HEAD /{code}` | CA-06, CA-25, CA-30 | T08 |
| T11 | Falhas no redirecionamento: log e 503 | CA-28, CA-29 | T10 |
| T12 | Listagem paginada | CA-36 a CA-38, CA-40, CA-41 | T05 (implementação) |
| T13 | Rota de desativação e 410 | CA-39, CA-42 a CA-46 | T10, T12 |
| T14 | Fechamento do contrato: auth e 503 em todas as rotas, rotas expostas | CA-03, CA-04, CA-47, CA-48 | T13 |
| T15 | Logs sem dados sensíveis; comando de execução com `--no-access-log` | CA-51 | T14 |
| T16 | Persistência entre reinícios e `app/backup.py` | CA-49, CA-50 | T13 |
| T17 | Teste de carga | CA-54 | T14 |
| T18 | ADR 0002 (hospedagem, proxy, HTTPS, backup) | — | — |
| T19 | GitHub Actions: lint e testes em PR e push na main; revisão por Claude | — | T01 |
| T20 | Dockerfile, `render.yaml`, deploy pelo Actions após merge na main; verificações de entrega | — | T15 a T19, T21 |
| T21 | `GET /health` | CA-55 | T01 |

**Status**

| Task | Situação | CAs que passam | CAs pendentes |
|---|---|---|---|
| T01 | [x] concluída | CA-01, CA-02 | — |
| T02 | [x] concluída | CA-52, CA-53 | — |
| T03 | [x] concluída | CA-05 | — |
| T04 | [x] concluída | CA-09 a CA-14 | — |
| T05 | [x] concluída | CA-07, CA-08, CA-15, CA-16 | — |
| T06 | [x] concluída | CA-17 a CA-20 | — |
| T07 | [x] concluída | CA-21, CA-23 | — |
| T09 | [x] concluída | CA-31, CA-33, CA-35 | — |
| T12 | [x] concluída | CA-36 a CA-38, CA-40, CA-41 | — |
| T18 | [x] concluída | — | — |
| T20 | [ ] arquivos escritos, deploy não executado | — | — |
| T21 | [ ] spec atualizada | — | CA-55 |

- T19: workflows em `.github/workflows/`, ainda não executados no GitHub. Enquanto houver CAs pendentes, o passo de testes falha e o deploy não roda.
- T21: faltam o teste do CA-55, o ajuste do CA-47 e a rota.
- Testes de aceite (CA-01 a CA-54) escritos no commit `aa54818`.
- A T12 foi antecipada: CA-05, CA-09 a CA-12 e CA-15 contam os links por `GET /api/links`.
- CA-52 depende da criação pela API e passou a partir da T05.

Em "Depende de", os CAs entre parênteses são os que só podem ser verificados com aquela dependência. A T12 precisa apenas da implementação da T05 (que usa T02 e T03); T03, T04 e T05 são concluídas junto com ela.

T08 depende de T09 porque os testes observam a contagem pela consulta. CA-18 e CA-46 desativam links direto pelo armazenamento.

A T07 implementa também o 404 de código inexistente, fora do formato ou reservado, mas os testes desses casos só passam depois: CA-31 na T09 (confere a contagem pela consulta), CA-32 na T08 (simula falha em `record_click`) e CA-30 na T10 (também exige `HEAD`).

Ordem de execução: T01, T02, T19, T03, T05, T12, T04, T06, T07, T09, T08, T10, T11, T13, T21, T14, T15, T16, T17, T18, T20.

## 3. Verificações de entrega (T20)
- [ ] URL pública responde apenas por HTTPS (RNF05).
- [ ] Logs do proxy/plataforma não registram IP (RNF06).
- Não se aplicam ao ambiente de demonstração (ADR 0002): disco persistente (RNF03), backup diário e restauração (RNF04).
- [ ] Deploy disparado somente por merge na main (RNF08).
- [ ] CA-54 executado uma vez no ambiente de destino ou equivalente (RNF01, RNF02).
