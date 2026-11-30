# SPEC — linkcurto

Fonte da verdade do comportamento da API. Requisitos de origem: [PRD.md](PRD.md).
Itens marcados **(spec)** detalham algo que o PRD não define.

## 1. Convenções

### 1.1 Configuração
Lida das variáveis de ambiente na inicialização. **(spec)** Se uma obrigatória faltar ou for inválida, a aplicação não inicia.

| Variável | Obrigatória | Regra |
|---|---|---|
| `LINKCURTO_API_KEY` | sim | não vazia |
| `LINKCURTO_PUBLIC_BASE_URL` | sim | `http://host[:porta]` ou `https://host[:porta]`, sem caminho (barra final tolerada), query, fragmento ou userinfo |
| `LINKCURTO_DB_PATH` | sim | caminho do arquivo SQLite; arquivo e tabelas são criados se não existirem |

### 1.2 Autenticação
Todas as rotas `/api/links...` exigem o header `X-API-Key` **(spec)** com o valor exato da chave. Ausente, vazio ou errado: `401 {"detail": "unauthorized"}`. A autenticação precede qualquer outra verificação, inclusive o parse do corpo, e uma requisição não autenticada não altera dados. `GET` e `HEAD /{code}` e `GET /health` são públicos.

### 1.3 Representação de link
```json
{
  "code": "aB3dE9x",
  "short_url": "https://sho.rt/aB3dE9x",
  "url": "https://example.com/pagina?x=1",
  "status": "active",
  "clicks": 0,
  "created_at": "2026-11-30T12:00:00.000000Z",
  "last_clicked_at": null
}
```
- `url`: exatamente a string recebida, sem normalização **(spec)**.
- `short_url`: URL pública base (sem barra final) + `/` + `code` **(spec)**.
- `status`: `"active"` ou `"disabled"`.
- Datas: UTC, formato `YYYY-MM-DDTHH:MM:SS.ffffffZ` **(spec)**.

### 1.4 Erros
Erros de negócio: `{"detail": "<código>"}`, com os códigos `unauthorized`, `invalid_url`, `url_too_long`, `self_referencing_url`, `not_found`, `link_disabled`, `storage_unavailable` **(spec)**.

Erros estruturais (JSON malformado, campo ausente ou de tipo errado, parâmetro de paginação inválido): `422` no formato padrão do FastAPI (`detail` é uma lista).

**(spec)** Falha de leitura ou escrita no banco em qualquer rota responde `503 storage_unavailable`. A única exceção é o registro do clique (§2.5).

### 1.5 Código curto
- 7 caracteres de `[0-9A-Za-z]`, sensível a maiúsculas, gerado aleatoriamente por fonte criptográfica (`secrets`) **(spec)**.
- Nomes reservados, nunca gerados nem tratados como código: `api`, `docs`, `redoc`, `openapi.json`, `health`, `metrics`, `favicon.ico`, `robots.txt` **(spec)**. A comparação é exata.
- Em colisão com código existente (ativo ou desativado) ou nome reservado, gera-se outro. **(spec)** Após 10 tentativas sem sucesso: `503 storage_unavailable`.

### 1.6 Validação da URL
Aplicada nesta ordem; a primeira falha determina o erro.

1. **Tamanho**: mais de 2.048 caracteres → `url_too_long`.
2. **Sintaxe** → `invalid_url` se qualquer item falhar **(spec)**:
   - só ASCII imprimível, sem espaços e sem `<`, `>`, `"`, `{`, `}`, `|`, `\`, `^`, `` ` `` (IDN deve vir em punycode e outros caracteres, em percent-encoding);
   - todo `%` seguido de dois dígitos hexadecimais;
   - esquema `http` ou `https` (sem distinção de maiúsculas), seguido de `//`;
   - host presente: IPv4, IPv6 entre colchetes ou nome com rótulos não vazios de `[A-Za-z0-9_-]` (um ponto final é permitido);
   - porta, se houver, entre 1 e 65535.
3. **Auto-referência** → `self_referencing_url` se host e porta coincidirem com os da URL pública base. Na comparação: maiúsculas e ponto final do host são ignorados; porta ausente ou igual à padrão do esquema da própria URL (80 http, 443 https) é considerada "sem porta"; esquema, userinfo, caminho, query e fragmento não importam. Subdomínios são outro host.

IP privado, `localhost` e `usuario:senha@` são aceitos (PRD §7). O destino nunca é acessado.

## 2. Endpoints

| Método | Rota | Auth | Função |
|---|---|---|---|
| POST | `/api/links` | sim | criar |
| GET | `/api/links` | sim | listar |
| GET | `/api/links/{code}` | sim | consultar |
| POST | `/api/links/{code}/deactivate` | sim | desativar |
| GET | `/{code}` | não | redirecionar e contar |
| HEAD | `/{code}` | não | redirecionar sem contar |
| GET | `/health` | não | verificar se a aplicação está no ar |

**(spec)** As rotas de documentação do FastAPI (`/docs`, `/redoc`, `/openapi.json`) permanecem públicas.

### 2.1 `POST /api/links`
Request (`application/json`): `{"url": "https://example.com/pagina"}`. `url` é string obrigatória; campos extras são ignorados **(spec)**.

| Status | Quando | Corpo |
|---|---|---|
| 201 | criado | link (§1.3), com header `Location: /api/links/{code}` **(spec)** |
| 401 | sem autenticação | `unauthorized` |
| 422 | URL recusada | `url_too_long`, `invalid_url` ou `self_referencing_url` |
| 422 | erro estrutural | padrão FastAPI |
| 503 | banco indisponível ou sem código livre | `storage_unavailable` |

### 2.2 `GET /api/links`
Query **(spec)**: `limit` inteiro de 1 a 100 (padrão 20); `offset` inteiro ≥ 0 (padrão 0).

Resposta 200:
```json
{"items": [], "total": 0, "limit": 20, "offset": 0}
```
`items` contém links (§1.3), inclusive desativados, do mais recente para o mais antigo; empates em `created_at` seguem a ordem inversa de inserção **(spec)**. `total` conta todos os links.

Status: 200, 401, 422, 503.

### 2.3 `GET /api/links/{code}`
Sem corpo. Status: 200 com link (§1.3), ativo ou desativado; 401; 404 `not_found`; 503. Consultar não conta clique.

### 2.4 `POST /api/links/{code}/deactivate`
Sem corpo. Status: 200 com o link com `status: "disabled"`, também se já estava desativado; 401; 404 `not_found`; 503. A desativação preserva `clicks` e `last_clicked_at` e é definitiva: nenhuma rota reativa, edita ou exclui links.

### 2.5 `GET /{code}`
| Status | Quando | Headers / corpo |
|---|---|---|
| 302 | link ativo | `Location: <url>`, `Cache-Control: no-store` |
| 404 | inexistente, reservado ou fora do formato de código | `not_found` |
| 410 | desativado | `link_disabled` |
| 503 | não foi possível ler o link | `storage_unavailable` |

- Cada 302 incrementa `clicks` em 1 e atualiza `last_clicked_at`, numa única operação atômica, antes de a resposta ser enviada **(spec)**. Não há filtro de bots, previews ou repetições.
- `last_clicked_at` nunca retrocede **(spec)**.
- Se a gravação falhar, responde o mesmo 302 e emite log de nível `ERROR` contendo o código do link.
- **(spec)** Um link desativado entre a leitura e a gravação pode ainda receber 302, mas o clique não é contado.
- Formato inválido e nomes reservados respondem 404 sem consultar o banco **(spec)**. Rotas reservadas que a aplicação serve (ex.: `/docs`) mantêm sua resposta própria.

### 2.6 `HEAD /{code}`
Mesmos status e headers do `GET`, sem corpo. Não altera `clicks` nem `last_clicked_at`.

### 2.7 `GET /health`
**(spec)** Responde `200 {"status": "ok"}` enquanto a aplicação atende requisições. Não exige chave nem acessa o banco.

## 3. Operação
- **Persistência**: SQLite em disco persistente ([ADR 0001](adr/0001-sqlite.md)). Exceção: o ambiente de demonstração no Render usa disco efêmero e não tem backup agendado ([ADR 0002](adr/0002-render.md)).
- **Logs**: a aplicação não registra API key, IP, User-Agent nem referrer. O servidor roda com o access log do uvicorn desligado (`--no-access-log`) **(spec)**; o mesmo vale para o proxy da hospedagem.
- **Backup**: `python -m app.backup <destino>` gera uma cópia consistente do banco com a aplicação em uso **(spec)**. Restaurar é parar a aplicação, substituir o arquivo do banco (removendo os arquivos `-wal` e `-shm`) pela cópia e iniciar.

## 4. Critérios de aceite

Salvo indicação em contrário: aplicação iniciada com banco temporário vazio, URL pública base `https://sho.rt`, chave `test-key`, e requisições de gestão com a chave correta.

### Configuração e autenticação
- **CA-01** — Dado que falta uma das três variáveis obrigatórias, ou a chave está vazia, quando a aplicação inicia, então a inicialização falha.
- **CA-02** — Dado `LINKCURTO_PUBLIC_BASE_URL` com outro esquema, sem host, com caminho, query, fragmento ou userinfo, quando a aplicação inicia, então a inicialização falha.
- **CA-03** — Dado um link existente, quando cada uma das quatro rotas de gestão é chamada sem `X-API-Key`, então responde 401 `unauthorized` e nenhum dado muda.
- **CA-04** — Dado um link existente, quando cada rota de gestão é chamada com chave vazia, errada, prefixo da correta ou com caixa diferente, então responde 401 e nenhum dado muda.
- **CA-05** — Dado uma requisição sem chave, quando faz `POST /api/links` com JSON malformado, sem `url` ou com URL inválida, então responde 401 (e não 422).
- **CA-06** — Dado um link ativo, quando `GET` e `HEAD /{code}` são feitos sem chave, então respondem 302.

### Criação
- **CA-07** — Dado uma URL `https` válida, quando é enviada a `POST /api/links`, então responde 201 com todos os campos de §1.3, `status` `active`, `clicks` 0, `last_clicked_at` nulo, `url` idêntica à enviada, `short_url` igual a `https://sho.rt/{code}` e `Location: /api/links/{code}`.
- **CA-08** — Dado URLs válidas com `http`, esquema em maiúsculas, porta, query, fragmento, percent-encoding, IPv4, IPv6, `localhost`, IP privado, `usuario:senha@` e host em punycode, quando cada uma é enviada, então responde 201 e `url` é idêntica à enviada.
- **CA-09** — Dado URLs sintaticamente inválidas (vazia, só texto, `//example.com`, `http:example.com`, `http://`, `http://:80`, porta 0, 65536 ou não numérica, rótulo vazio, IPv6 sem fechar, com espaço no início, meio ou fim, quebra de linha, caractere proibido, não ASCII ou `%zz`), quando cada uma é enviada, então responde 422 `invalid_url` e nenhum link é criado.
- **CA-10** — Dado URLs com esquema `ftp`, `javascript`, `data`, `file` ou `mailto`, quando cada uma é enviada, então responde 422 `invalid_url` e nenhum link é criado.
- **CA-11** — Dado URLs válidas de exatamente 2.048 e de 2.049 caracteres, quando são enviadas, então a primeira responde 201 e a segunda 422 `url_too_long`.
- **CA-12** — Dado a base `https://sho.rt`, quando são enviadas `https://sho.rt`, `https://SHO.rt/abc`, `https://sho.rt:443/x`, `http://sho.rt/x`, `http://sho.rt:80`, `https://sho.rt./x` e `https://u:p@sho.rt/x`, então cada uma responde 422 `self_referencing_url`.
- **CA-13** — Dado a base `https://sho.rt`, quando são enviadas `https://sub.sho.rt`, `https://sho.rt.example.com`, `https://sho.rt:8443`, `http://sho.rt:443` e `https://example.com/?u=https://sho.rt`, então cada uma responde 201.
- **CA-14** — Dado a base `http://localhost:8000`, quando são enviadas `http://LOCALHOST:8000/x` e `http://localhost/x`, então a primeira responde 422 `self_referencing_url` e a segunda 201.
- **CA-15** — Dado um corpo com JSON malformado, sem `url`, com `url` nula ou numérica, quando é enviado, então responde 422 no formato padrão e nenhum link é criado.
- **CA-16** — Dado um destino que não resolve e um ambiente que falha em qualquer tentativa de conexão de saída, quando o link é criado, então responde 201.

### Código curto
- **CA-17** — Dado o gerador real, quando 100 links são criados, então todos os códigos casam com `^[0-9A-Za-z]{7}$` e são distintos.
- **CA-18** — Dado um gerador que devolve um código já existente (ativo ou desativado) e depois um livre, quando um link é criado, então responde 201 com o livre e o link antigo não muda.
- **CA-19** — Dado um gerador que devolve `metrics` e depois um código livre, quando um link é criado, então responde 201 com o código livre.
- **CA-20** — Dado um gerador que sempre devolve um código existente, quando um link é criado, então responde 503 `storage_unavailable` após 10 tentativas e nenhum link é criado.
- **CA-21** — Dado um gerador que devolve `abcdefg` e `ABCDEFG`, quando duas URLs são criadas, então ambos são aceitos e cada código redireciona ao seu destino.
- **CA-22** — Dado uma URL já cadastrada, quando é criada de novo, então responde 201 com outro código, e um clique em um não altera a contagem do outro.

### Redirecionamento e cliques
- **CA-23** — Dado um link ativo, quando `GET /{code}`, então responde 302 com `Location` igual à URL cadastrada e `Cache-Control: no-store`.
- **CA-24** — Dado um link ativo e um relógio controlado, quando recebe 3 `GET`, com User-Agents diferentes (inclusive de bot), então `clicks` é 3 e `last_clicked_at` é o instante do último.
- **CA-25** — Dado um link ativo já clicado, quando recebe `HEAD`, então responde 302 com os mesmos `Location` e `Cache-Control`, sem corpo, e `clicks` e `last_clicked_at` não mudam.
- **CA-26** — Dado um link ativo, quando recebe 100 `GET` concorrentes (ao menos 20 threads), então todos respondem 302 e `clicks` é 100.
- **CA-27** — Dado um link cujo último clique é T2, quando um clique com instante T1 anterior a T2 é gravado, então `clicks` aumenta 1 e `last_clicked_at` continua T2.
- **CA-28** — Dado um link ativo e a gravação do clique falhando, quando `GET /{code}`, então responde 302 com `Location` e `Cache-Control` corretos, há um log `ERROR` com o código, e `clicks` não muda.
- **CA-29** — Dado a leitura do banco falhando, quando `GET` ou `HEAD /{code}` com código de formato válido, então responde 503 (`GET` com `storage_unavailable`).
- **CA-30** — Dado um código de formato válido que não existe, quando `GET` ou `HEAD`, então responde 404 (`GET` com `not_found`).
- **CA-31** — Dado um link `abcdefg`, quando `GET /ABCDEFG`, então responde 404 e a contagem não muda.
- **CA-32** — Dado a leitura do banco falhando, quando `GET` em códigos de 6 ou 8 caracteres, com `-` ou `_`, ou `/metrics`, então responde 404; e `GET /openapi.json` e `/docs` respondem 200.

### Consulta
- **CA-33** — Dado um link nunca clicado, quando é consultado, então responde 200 com `clicks` 0 e `last_clicked_at` nulo.
- **CA-34** — Dado um link clicado duas vezes, quando é consultado duas vezes, então ambas devolvem `clicks` 2 e a data UTC do último clique no formato de §1.3.
- **CA-35** — Dado um código inexistente ou fora do formato, quando é consultado, então responde 404 `not_found`.

### Listagem
- **CA-36** — Dado nenhum link, quando lista, então responde 200 com `items` vazio, `total` 0, `limit` 20 e `offset` 0.
- **CA-37** — Dado 25 links, quando lista sem parâmetros e depois com `offset=20`, então vêm os 20 mais recentes e depois os 5 restantes, em ordem decrescente de criação, sem repetição, com `total` 25.
- **CA-38** — Dado 3 links criados no mesmo instante, quando lista com `limit=1` e `offset` 0, 1 e 2, então vêm do último inserido ao primeiro.
- **CA-39** — Dado links ativos e desativados, com cliques, quando lista, então todos aparecem com `status`, `clicks` e `last_clicked_at` corretos.
- **CA-40** — Dado links existentes, quando lista com `limit` 1 ou 100, ou `offset` além do total, então responde 200 (vazio no último caso, com `total` correto).
- **CA-41** — Dado `limit` 0, 101 ou não numérico, ou `offset` -1 ou não numérico, quando lista, então responde 422.

### Desativação
- **CA-42** — Dado um link ativo com cliques, quando é desativado, então responde 200 com `status` `disabled` e `clicks`, `last_clicked_at`, `url` e `created_at` inalterados.
- **CA-43** — Dado um link desativado, quando é desativado de novo, então responde 200 com a mesma representação.
- **CA-44** — Dado um código inexistente, quando é desativado, então responde 404 `not_found`.
- **CA-45** — Dado um link desativado, quando recebe `GET` e `HEAD`, então responde 410 (`GET` com `link_disabled`), sem `Location`, e a contagem não muda.
- **CA-46** — Dado um link ativo, quando é desativado e depois um clique é gravado diretamente no armazenamento, então a contagem não muda.
- **CA-47** — Dado a aplicação, quando as operações do OpenAPI são listadas, então, fora da documentação, existem apenas as sete da tabela de §2; e `PUT`, `PATCH` e `DELETE /api/links/{code}` não alteram o link.

### Falhas e operação
- **CA-48** — Dado o banco falhando, quando cada rota de gestão é chamada com a chave correta e entrada válida, então responde 503 `storage_unavailable`.
- **CA-49** — Dado links ativos, desativados e com cliques, quando a aplicação é encerrada e recriada sobre o mesmo arquivo, então os dados e o comportamento se mantêm.
- **CA-50** — Dado um banco com links e a aplicação em uso, quando o backup é executado e a aplicação é iniciada sobre a cópia, então os links, status e contagens são os do momento do backup.
- **CA-51** — Dado os logs capturados em todos os níveis, quando há criação, consulta, redirecionamento, 401 e falha de gravação de clique, com IP de cliente, User-Agent, referrer e chaves (correta e errada) identificáveis, então nenhum desses valores aparece nos logs.
- **CA-52** — Dado o schema do banco, quando suas colunas são inspecionadas, então não há dados além de código, URL, status, contagem, datas e identificador interno.
- **CA-53** — Dado o código em `app/`, quando os imports são inspecionados, então só `app/storage.py` importa `sqlite3`.
- **CA-54** — Dado um uvicorn real em uma instância, quando recebe 10 redirecionamentos/s por 30 s, então todos respondem 302, `clicks` é 300 e o p95 de latência medido no cliente local (limite superior do tempo no servidor) é menor que 200 ms. Marcado `load`, fora do `pytest -q` padrão **(spec)**.

### Saúde
- **CA-55** — Dado o banco falhando, quando `GET /health` é chamado sem chave, então responde 200 `{"status": "ok"}`.

## 5. Rastreabilidade

| Requisito | Critérios |
|---|---|
| RF01 | CA-03 a CA-06 |
| RF02 | CA-07, CA-08, CA-15, CA-16 |
| RF03 | CA-02, CA-09, CA-10, CA-12 a CA-14 |
| RF04 | CA-11 |
| RF05 | CA-17 a CA-21, CA-31, CA-32 |
| RF06 | CA-22 |
| RF07 | CA-23 |
| RF08 | CA-24, CA-25 |
| RF09 | CA-24, CA-26, CA-27 |
| RF10 | CA-28, CA-29 |
| RF11 | CA-30, CA-31 |
| RF12 | CA-33 a CA-35 |
| RF13 | CA-36 a CA-41 |
| RF14 | CA-18, CA-42, CA-47 |
| RF15 | CA-39, CA-45, CA-46 |
| RF16 | CA-43, CA-44 |
| Falha de banco na gestão (§1.4) | CA-48 |
| RNF01, RNF02 | CA-54 |
| RNF03 | CA-49 |
| RNF04 | CA-50 |
| RNF05 | CA-01, CA-51 |
| RNF06 | CA-51, CA-52 |
| RNF07 | CA-53 |
| Health check do deploy (ADR 0002) | CA-55 |

Fora do alcance do pytest, verificados na entrega (ver [PLAN.md](PLAN.md)): HTTPS (RNF05), logs do proxy (RNF06), agendamento diário do backup e restauração no ambiente real (RNF04), disco persistente (RNF03) e deploy via GitHub Actions (RNF08).
