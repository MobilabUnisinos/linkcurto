#!/usr/bin/env bash
# Hook Stop: só deixa o agente encerrar a resposta com os testes verdes.
INPUT=$(cat)

# Usa o venv do projeto, mesmo que ele não esteja ativo no terminal
# (.venv/bin no Linux e macOS, .venv/Scripts no Windows).
ROOT="${CLAUDE_PROJECT_DIR:-$PWD}"
command -v cygpath >/dev/null 2>&1 && ROOT="$(cygpath -u "$ROOT")"
for d in "$ROOT/.venv/bin" "$ROOT/.venv/Scripts"; do
  [[ -d "$d" ]] && PATH="$d:$PATH"
done

# Válvula 1: se esta resposta já foi bloqueada uma vez por este hook,
# deixa parar. O agente explica o que falta e o humano decide.
if [[ "$(jq -r '.stop_hook_active // false' <<< "$INPUT")" == "true" ]]; then
  exit 0
fi

# Válvula 2: LINKCURTO_K restringe a verificação aos CAs do bloco atual.
if [[ -n "${LINKCURTO_K:-}" ]]; then
  pytest -q -k "$LINKCURTO_K" 1>&2 || exit 2
else
  pytest -q 1>&2 || exit 2
fi