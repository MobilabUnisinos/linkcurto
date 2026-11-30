#!/usr/bin/env bash
# Hook PostToolUse: formata e verifica cada .py editado pelo agente.

# Usa o venv do projeto, mesmo que ele não esteja ativo no terminal
# (.venv/bin no Linux e macOS, .venv/Scripts no Windows).
ROOT="${CLAUDE_PROJECT_DIR:-$PWD}"
command -v cygpath >/dev/null 2>&1 && ROOT="$(cygpath -u "$ROOT")"
for d in "$ROOT/.venv/bin" "$ROOT/.venv/Scripts"; do
  [[ -d "$d" ]] && PATH="$d:$PATH"
done

FILE_PATH=$(jq -r '.tool_input.file_path // empty')
FILE_PATH=${FILE_PATH//\\//}
command -v cygpath >/dev/null 2>&1 && FILE_PATH="$(cygpath -u "$FILE_PATH")"
case "$FILE_PATH" in "$ROOT"/*) ;; *) exit 0 ;; esac
case "$FILE_PATH" in
  *.py)
    ruff format "$FILE_PATH" >/dev/null
    ruff check --fix --ignore F401 "$FILE_PATH" 1>&2 || exit 2   # exit 2 = mostra o erro ao agente
    ;;
esac
exit 0