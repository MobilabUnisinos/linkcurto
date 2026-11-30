# PRD — linkcurto

Itens marcados **(premissa)** não foram discutidos na entrevista de requisitos; foram propostos e aprovados junto com o plano deste documento.

## 1. Problema
Projeto de estudo para exercitar o fluxo spec → testes → implementação com um domínio pequeno e casos de borda reais: uma API REST que encurta URLs e conta cliques.

Sucesso **(premissa)**: todos os RF cobertos por testes automatizados que passam, SPEC.md coerente com o comportamento e deploy via GitHub Actions.

## 2. Usuários
- **Operador**: o próprio desenvolvedor, dono da única API key. Cria, lista, consulta e desativa links.
- **Visitante**: anônimo, acessa o link curto e é redirecionado.

## 3. User stories
- US1: como operador, quero encurtar uma URL para compartilhá-la.
- US2: como visitante, quero abrir o link curto e chegar ao destino.
- US3: como operador, quero ver o total de cliques e o último acesso de um link.
- US4: como operador, quero listar meus links.
- US5: como operador, quero desativar um link que não deve mais funcionar.

## 4. Requisitos funcionais
- RF01: gestão (criar, listar, consultar cliques, desativar) exige a API key única; sem ela ou com chave errada, 401. O redirecionamento é público.
- RF02: criar link a partir de uma URL http/https sintaticamente válida. A API não acessa o destino.
- RF03: recusar URL inválida, com outro esquema ou que aponte para o próprio encurtador (evita loops). Exige o host público configurado; a comparação ignora maiúsculas e porta padrão **(premissa)**.
- RF04: recusar URL com mais de 2.048 caracteres **(premissa)**.
- RF05: código aleatório base62 de 7 caracteres, gerado pela API, sensível a maiúsculas; em colisão, gerar outro. Rotas reservadas nunca são tratadas como código.
- RF06: cada criação gera um novo código, mesmo para URL repetida; cada link tem contagem própria.
- RF07: link ativo responde 302 com `Location` e `Cache-Control: no-store`.
- RF08: todo GET que redireciona conta um clique, inclusive bots, previews e recarregamentos. HEAD não conta **(premissa)**.
- RF09: incremento do total e atualização do último clique (UTC) são atômicos, sem perda por concorrência.
- RF10: se a gravação do clique falhar, redirecionar mesmo assim e registrar o erro em log. Se não for possível ler o link, responder 503 **(premissa)**.
- RF11: código inexistente responde 404.
- RF12: consulta de um link devolve total de cliques e data do último (nula se nunca clicado).
- RF13: listagem paginada de todos os links, inclusive desativados, com seu status.
- RF14: o destino é imutável. A desativação é definitiva e o código nunca é reutilizado.
- RF15: link desativado responde 410 e não conta cliques; histórico e listagem continuam visíveis ao operador.
- RF16: desativar um link já desativado tem sucesso (idempotente); desativar código inexistente responde 404.

## 5. Requisitos não funcionais
- RNF01: suportar pico de 10 redirecionamentos/s em uma única instância.
- RNF02: latência p95 do redirecionamento abaixo de 200 ms no servidor, nessa carga **(premissa)**.
- RNF03: SQLite em disco persistente; dados sobrevivem a deploy e reinício. Não atendido no ambiente de demonstração ([ADR 0002](adr/0002-render.md)).
- RNF04: backup diário, perda máxima de 24 h; restauração testada ao menos uma vez **(premissa para o teste)**. Sem backup no ambiente de demonstração (ADR 0002).
- RNF05: API key em variável de ambiente, nunca no repositório nem em logs; troca exige reinício. Tráfego em HTTPS **(premissa)**.
- RNF06: sem coleta de IP, User-Agent ou referrer nos dados da aplicação; logs do servidor não devem registrar IP **(premissa)**.
- RNF07: Python 3.12, FastAPI, Pydantic, `sqlite3` apenas em `app/storage.py`.
- RNF08: deploy somente via GitHub Actions após merge na main.
- RNF09: sem meta formal de disponibilidade (projeto de estudo) **(premissa)**.

## 6. Fora de escopo
- Interface web ou painel.
- Contas, múltiplas chaves, rate limit na aplicação.
- Alias personalizado, edição de destino, expiração, reativação e exclusão física.
- Deduplicação de URLs e Idempotency-Key.
- Série temporal, visitantes únicos, referrer, geolocalização e filtro de bots.
- Verificação de malware/phishing e lista de domínios bloqueados.
- Escala além de uma instância.

## 7. Riscos
| Risco | Impacto | Tratamento |
|---|---|---|
| Chave vazada | Criação e desativação indevidas | Trocar a chave e reiniciar; aceito sem rate limit |
| Destinos em IP privado/localhost ou com `usuario:senha@` são aceitos | Links enganosos ou para rede interna do visitante | Aceito; só o operador cria |
| Destino malicioso | Domínio usado para phishing | Desativação manual |
| Bots e previews contam | Cliques inflados | Aceito; documentar a definição de clique |
| Falha de escrita | Cliques subcontados | Log de erro (RF10) |
| Retry de criação | Links duplicados | Aceito; desativar o excedente |
| Sem rate limit no redirecionamento | Abuso acima da carga prevista | Aceito; mitigar no proxy se necessário |
| Hospedagem não definida ou com disco efêmero | Perda de todos os links | Aceito no ambiente de demonstração (ADR 0002) |
| Escrita a cada clique no SQLite | Contenção se a carga crescer | Suficiente para 10 req/s; rever em ADR |
