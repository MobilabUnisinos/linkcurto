# ADR 0002 — Hospedagem no Render (plano free)

- Status: aceita
- Data: 2026-11-30

## Contexto
O deploy precisa sair do GitHub Actions após merge na main (RNF08), com HTTPS (RNF05) e sem registro de IP (RNF06). O [ADR 0001](0001-sqlite.md) exige disco local persistente (RNF03), que o plano free do Render não oferece. O projeto é de estudo (RNF09).

## Decisão
- Web service Docker no Render, plano free, região Virginia, descrito em `render.yaml`.
- Banco em `/tmp/linkcurto.db`, em disco efêmero. O ambiente é de **demonstração**: o RNF03 não é atendido nele, nem há backup (RNF04).
- Deploy automático do Render desligado. Após o CI e a aprovação no environment `production`, o job `deploy` do GitHub Actions chama o deploy hook com o commit testado e consulta `GET /health`.
- HTTPS terminado pelo Render.
- uvicorn com `--no-access-log`.
- Sem agendamento nem destino de backup. `app/backup.py` continua no escopo (CA-50).

## Alternativas
| Alternativa | Por que não |
|---|---|
| Plano pago do Render com disco persistente | Tem custo, desnecessário para demonstração |
| Banco gerenciado externo | Contraria o ADR 0001 |

## Consequências
- **Todos os links e contagens são perdidos a cada deploy, reinício ou suspensão do serviço** (o plano free suspende o serviço após 15 min sem tráfego).
- O plano free dá 750 horas de instância por mês por workspace, com banda limitada.
- A primeira requisição após uma suspensão leva cerca de 1 min; o RNF02 só vale com o serviço ativo.
- O smoke test pode ser respondido pela versão anterior enquanto a nova é construída: um 200 não confirma que o commit novo está no ar.
- Falta verificar se os logs da plataforma registram IP (RNF06).

## Configuração manual
| Onde | Nome |
|---|---|
| Render (`sync: false`) | `LINKCURTO_PUBLIC_BASE_URL`, `LINKCURTO_API_KEY` |
| GitHub, secret | `RENDER_DEPLOY_HOOK_URL`, `ANTHROPIC_API_KEY` |
| GitHub, variável | `BASE_URL` (URL pública do serviço) |

A aprovação antes do deploy só existe se o environment `production` tiver *required reviewers*.

## Revisar quando
- os links precisarem sobreviver a deploy ou reinício.
