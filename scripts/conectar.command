#!/bin/bash
# WORKER — conectar la IA (FreeLLMAPI) de forma segura
set -uo pipefail
TARGET="$HOME/WORKER"
[ -d "$TARGET" ] || TARGET="$(cd "$(dirname "$0")/.." && pwd)"
cd "$TARGET"
echo "===== WORKER — Conectar IA (FreeLLMAPI) ====="
echo "FreeLLMAPI debe estar corriendo en http://127.0.0.1:3001"
echo "( https://github.com/  — tu instancia local con modelos GRATUITOS )"
echo ""
read -r -p "¿Está FreeLLMAPI corriendo ahora? (s/n) " resp
if [ "$resp" != "s" ] && [ "$resp" != "S" ]; then
  echo "Iniciá FreeLLMAPI primero y volvé a ejecutar este script."
  exit 1
fi
read -r -s -p "Pegá tu API key de FreeLLMAPI (no se muestra): " KEY
echo ""
if [ -z "$KEY" ]; then echo "Clave vacía; nada que guardar."; exit 1; fi
WORKER_KEY="$KEY" python3 - << 'PY'
import os
from worker.config import save_local_config
save_local_config({"freellmapi": {"api_key": os.environ["WORKER_KEY"]}})
print("Clave guardada en config.local.json (local; nunca se sube a GitHub).")
PY
echo ""
python3 -m worker.cli diagnose
read -r -p "Presioná ENTER para cerrar..."
