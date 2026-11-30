# ADR 0001 — Persistência em SQLite

- Status: aceita
- Data: 2026-11-30

## Contexto
O linkcurto guarda um conjunto pequeno de links e atualiza um contador a cada redirecionamento. Requisitos relevantes ([PRD](../PRD.md)):
- uma única instância, pico de 10 redirecionamentos/s e p95 abaixo de 200 ms (RNF01, RNF02);
- contagem atômica, sem perda por concorrência (RF09);
- dados sobrevivem a deploy e reinício (RNF03);
- backup diário com restauração testada (RNF04);
- projeto de estudo, com um só operador.

## Decisão
Usar SQLite em um arquivo em disco persistente, pelo módulo `sqlite3` da stdlib, sem ORM, com acesso apenas em `app/storage.py`.

- `journal_mode=WAL`: leituras não são bloqueadas pela escrita.
- `synchronous=FULL`: um clique confirmado sobrevive a queda de energia.
- `busy_timeout` de 1.000 ms; esgotado, a operação falha (no clique, vale o RF10).
- Uma conexão por operação, fechada explicitamente; nada compartilhado entre threads.
- Clique em um único `UPDATE` (`clicks = clicks + 1`), sem ler e regravar na aplicação.
- Código com restrição `UNIQUE` e comparação binária (padrão), sensível a maiúsculas.
- Consultas sempre parametrizadas.
- Schema criado na inicialização (`CREATE TABLE IF NOT EXISTS`), versão em `PRAGMA user_version`, sem ferramenta de migração.
- Backup pela API de backup do SQLite (`Connection.backup`), não por cópia do arquivo.

## Alternativas
| Alternativa | Por que não |
|---|---|
| PostgreSQL | Exige um serviço a mais para operar e testar, sem ganho nesta carga |
| Redis | Contador atômico simples, mas durabilidade e listagem exigem cuidado extra e há um serviço a mais |
| Arquivo JSON | Atomicidade e concorrência teriam de ser implementadas à mão |
| Memória | Perde os dados no reinício |

## Consequências
Positivas:
- Nenhum serviço ou dependência adicional; testes usam um banco temporário real.
- Transações garantem a atomicidade.

Negativas:
- Um escritor por vez: cada clique é uma escrita serializada. Suficiente para 10 req/s.
- Limita a uma instância.
- A hospedagem precisa de disco local persistente. Disco efêmero perde tudo; WAL não funciona em sistema de arquivos de rede.
- Backup, agendamento e cópia para fora do disco são responsabilidade do projeto.
- Mudanças futuras de schema exigirão migração manual.

## Revisar quando
- a carga sustentada passar de 10 req/s ou houver erros de banco ocupado;
- for necessária mais de uma instância;
- a hospedagem escolhida (ADR 0002) não oferecer disco persistente.
