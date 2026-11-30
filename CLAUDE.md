# linkcurto — API encurtadora de links

## Comandos
- Testes: `pytest -q`
- Lint/format: `ruff check --fix . && ruff format .`
- Rodar local: `uvicorn app.main:app --reload`

Rodar local exige as variáveis abaixo exportadas no terminal (exemplos em `.env.example`; a aplicação não carrega arquivos `.env`):

| Variável | Exemplo |
|---|---|
| `LINKCURTO_API_KEY` | `troque-esta-chave` |
| `LINKCURTO_PUBLIC_BASE_URL` | `http://localhost:8000` |
| `LINKCURTO_DB_PATH` | `linkcurto.db` |

As rotas `/api/links...` exigem o header `X-API-Key` com o valor de `LINKCURTO_API_KEY` (bash):
`curl -H "X-API-Key: $LINKCURTO_API_KEY" http://localhost:8000/api/links`

## Fluxo de trabalho (ADLC)
- Fonte da verdade: docs/SPEC.md. Não implemente nada que não esteja na spec.
- Ordem: spec → testes → implementação. Nunca altere testes para fazê-los passar.
- Toda mudança de comportamento atualiza SPEC.md no mesmo PR.
- Decisões de arquitetura viram ADR em docs/adr/.

## Convenções
- Python 3.12, type hints obrigatórios, FastAPI com modelos Pydantic.
- Acesso a banco só em app/storage.py (sqlite3 da stdlib, sem ORM).
- Branches: feat/<slug>, fix/<slug>. Commits no padrão Conventional Commits.

## Proibido
- Fazer deploy manual. Deploy só via GitHub Actions após merge na main.
- Ler ou commitar .env.
