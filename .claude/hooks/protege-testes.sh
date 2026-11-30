#!/usr/bin/env bash
# Bloqueia edição de testes fora da fase de testes.
FILE_PATH=$(jq -r '.tool_input.file_path // empty')
FILE_PATH=${FILE_PATH//\\//}   # Windows: C:\...\tests\x.py → C:/.../tests/x.py
if [[ "$FILE_PATH" == */tests/* && "${LINKCURTO_FASE:-}" != "testes" ]]; then
  echo "Bloqueado: testes estão congelados. Corrija o código em app/. Se o teste parecer errado, pare e explique ao humano." >&2
  exit 2
fi
exit 0
