# linkcurto

API REST que encurta URLs e conta cliques. É um projeto de estudo, ainda em desenvolvimento: o que está marcado como "planejada (Txx)" segue o status de [docs/PLAN.md](docs/PLAN.md).

[![ci](https://github.com/MobilabUnisinos/linkcurto/actions/workflows/ci.yml/badge.svg)](https://github.com/MobilabUnisinos/linkcurto/actions/workflows/ci.yml)

## O que faz e o que não faz

Faz (escopo do [PRD](docs/PRD.md)):

- cria links curtos para URLs `http`/`https` e os lista, com gestão protegida por uma única API key;
- redireciona o visitante pelo link curto, sem autenticação (planejada, T07);
- conta cliques e registra o último acesso (planejada, T08);
- consulta um link (planejada, T09) e o desativa em definitivo (planejada, T13).

Não faz:

- interface web, contas, múltiplas chaves ou rate limit na aplicação;
- alias personalizado, edição de destino, expiração, reativação ou exclusão de links;
- deduplicação de URLs ou `Idempotency-Key`;
- série temporal, visitantes únicos, referrer, geolocalização ou filtro de bots;
- verificação de malware/phishing ou lista de domínios bloqueados;
- escala além de uma instância.

## Início rápido

Pré-requisitos: Git e Python 3.12.

### Bash

```bash
git clone https://github.com/MobilabUnisinos/linkcurto.git
cd linkcurto

python3.12 -m venv .venv
source .venv/bin/activate        # no Git Bash (Windows): source .venv/Scripts/activate
pip install -r requirements.txt

export LINKCURTO_API_KEY="troque-esta-chave"
export LINKCURTO_PUBLIC_BASE_URL="http://localhost:8000"
export LINKCURTO_DB_PATH="linkcurto.db"

uvicorn app.main:app --reload
```

Em outro terminal:

```bash
export LINKCURTO_API_KEY="troque-esta-chave"

# criar um link
curl -i -X POST http://localhost:8000/api/links \
  -H "X-API-Key: $LINKCURTO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com/pagina"}'

# listar os links
curl -H "X-API-Key: $LINKCURTO_API_KEY" http://localhost:8000/api/links

# usar o link curto (planejada, T07): troque CODIGO pelo campo "code" da criação
curl -i http://localhost:8000/CODIGO
```

### PowerShell

```powershell
git clone https://github.com/MobilabUnisinos/linkcurto.git
cd linkcurto

py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

$env:LINKCURTO_API_KEY = "troque-esta-chave"
$env:LINKCURTO_PUBLIC_BASE_URL = "http://localhost:8000"
$env:LINKCURTO_DB_PATH = "linkcurto.db"

uvicorn app.main:app --reload
```

Em outro terminal:

```powershell
$env:LINKCURTO_API_KEY = "troque-esta-chave"
$headers = @{ "X-API-Key" = $env:LINKCURTO_API_KEY }

# criar um link
$link = Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/links `
  -Headers $headers -ContentType "application/json" `
  -Body '{"url": "https://example.com/pagina"}'
$link

# listar os links
(Invoke-RestMethod -Uri http://localhost:8000/api/links -Headers $headers).items

# usar o link curto (planejada, T07)
curl.exe -i "http://localhost:8000/$($link.code)"
```

## Configuração

A aplicação lê variáveis de ambiente na inicialização e não carrega arquivos `.env`. Se uma obrigatória faltar ou for inválida, ela não inicia.

| Variável | Obrigatória | Padrão | Descrição |
|---|---|---|---|
| `LINKCURTO_API_KEY` | sim | nenhum | Chave exigida no header `X-API-Key`. Não pode ser vazia; a troca exige reinício. |
| `LINKCURTO_PUBLIC_BASE_URL` | sim | nenhum | `http://host[:porta]` ou `https://host[:porta]`, sem caminho, query, fragmento ou userinfo. Base dos links curtos. |
| `LINKCURTO_DB_PATH` | sim | nenhum; `/tmp/linkcurto.db` na imagem Docker | Arquivo SQLite, criado se não existir. |
| `PORT` | não | `8080` | Porta do uvicorn, usada apenas pela imagem Docker. |

## API

| Método | Rota | Autenticação | Sucesso | Situação |
|---|---|---|---|---|
| POST | `/api/links` | `X-API-Key` | 201 | disponível |
| GET | `/api/links` | `X-API-Key` | 200 | disponível |
| GET | `/api/links/{code}` | `X-API-Key` | 200 | planejada (T09) |
| POST | `/api/links/{code}/deactivate` | `X-API-Key` | 200 | planejada (T13) |
| GET | `/{code}` | pública | 302 | planejada (T07) |
| HEAD | `/{code}` | pública | 302 | planejada (T10) |
| GET | `/health` | pública | 200 | planejada (T21) |

O contrato completo (validação, erros e critérios de aceite) está em [docs/SPEC.md](docs/SPEC.md). Com a API no ar, a documentação interativa fica em <http://localhost:8000/docs>.

Também são planejados o backup por `python -m app.backup <destino>` (T16) e a verificação de logs sem dados sensíveis (T15).

## Testes e qualidade

Com o venv ativo, os mesmos comandos do [workflow de CI](.github/workflows/ci.yml), que roda em pull requests e em push na `main`:

```bash
ruff check .
ruff format --check .
pytest -q
```

Para corrigir e formatar localmente:

```bash
ruff check --fix .
ruff format .
```

Segundo o PLAN, enquanto houver critérios de aceite pendentes o passo de testes falha. O teste de carga (CA-54, marcador `load`) fica fora do `pytest -q` padrão e sua entrega é planejada (T17).

## Docker

Build:

```bash
docker build -t linkcurto .
```

Run, em Bash:

```bash
docker run --rm -p 127.0.0.1:8000:8080 \
  -e LINKCURTO_API_KEY="troque-esta-chave" \
  -e LINKCURTO_PUBLIC_BASE_URL="http://127.0.0.1:8000" \
  linkcurto
```

Run, em PowerShell:

```powershell
docker run --rm -p 127.0.0.1:8000:8080 `
  -e LINKCURTO_API_KEY="troque-esta-chave" `
  -e LINKCURTO_PUBLIC_BASE_URL="http://127.0.0.1:8000" `
  linkcurto
```

Teste, em outro terminal (no PowerShell, use `curl.exe`):

```bash
curl -H "X-API-Key: troque-esta-chave" http://127.0.0.1:8000/api/links
```

O banco fica em `/tmp/linkcurto.db`, dentro do contêiner; com `--rm`, os dados são perdidos quando ele para.

## Deploy

O deploy no Render é planejado (T20): os arquivos estão escritos, mas ele ainda não foi executado. Não há deploy manual.

Fluxo definido em [ci.yml](.github/workflows/ci.yml), [render.yaml](render.yaml) e no [ADR 0002](docs/adr/0002-render.md):

1. Um merge na `main` dispara o CI.
2. Se os testes passam, o job `deploy` usa o environment `production`. A aprovação humana só existe se esse environment tiver *required reviewers* configurados.
3. O job chama o deploy hook do Render com o commit testado; o deploy automático do Render fica desligado.
4. Um smoke test consulta `GET /health` (rota planejada, T21), também usada como health check no Render. Um 200 não confirma que o commit novo já está no ar.

Configuração manual necessária:

| Onde | Nome |
|---|---|
| Render | `LINKCURTO_PUBLIC_BASE_URL`, `LINKCURTO_API_KEY` |
| GitHub, secret | `RENDER_DEPLOY_HOOK_URL` |
| GitHub, variável | `BASE_URL` (URL pública do serviço) |

Os workflows de revisão por Claude usam ainda os secrets `ANTHROPIC_API_KEY` ([claude.yml](.github/workflows/claude.yml)) e `CLAUDE_CODE_OAUTH_TOKEN` ([claude-code-review.yml](.github/workflows/claude-code-review.yml)).

O ambiente é de demonstração, no plano free: o disco é efêmero e não há backup, então **todos os links e contagens são perdidos a cada deploy, reinício ou suspensão**. O serviço é suspenso após 15 minutos sem tráfego, e a primeira requisição seguinte leva cerca de 1 minuto.

## Como este projeto é desenvolvido

O fluxo (ADLC) é spec, depois testes, depois implementação:

- [docs/PRD.md](docs/PRD.md): requisitos;
- [docs/SPEC.md](docs/SPEC.md): fonte da verdade do comportamento; nada fora dela é implementado, e toda mudança de comportamento a atualiza no mesmo PR;
- [docs/PLAN.md](docs/PLAN.md): arquitetura, tasks e status;
- [docs/adr/](docs/adr/): decisões de arquitetura ([SQLite](docs/adr/0001-sqlite.md), [Render](docs/adr/0002-render.md));
- [CLAUDE.md](CLAUDE.md): instruções para o agente.

Em cada task, os testes dos critérios de aceite são escritos e vistos falhar antes da implementação. Testes nunca são alterados para passar; se a spec estiver errada, ela é corrigida primeiro.

Os hooks do Claude Code, configurados em [.claude/settings.json](.claude/settings.json), reforçam o fluxo:

| Hook | O que faz |
|---|---|
| [protege-testes.sh](.claude/hooks/protege-testes.sh) | bloqueia edição em `tests/` pelo agente, exceto com `LINKCURTO_FASE=testes` |
| [lint.sh](.claude/hooks/lint.sh) | formata e verifica com ruff cada arquivo `.py` editado |
| [verde.sh](.claude/hooks/verde.sh) | roda os testes antes de o agente encerrar a resposta e o bloqueia uma vez se falharem; `LINKCURTO_K` restringe a seleção |

Os hooks precisam de `bash` e `jq`.

Contribuições:

- branches `feat/<slug>` ou `fix/<slug>`;
- commits no padrão [Conventional Commits](https://www.conventionalcommits.org/);
- mudanças entram na `main` por pull request.

## Licença

A definir.
