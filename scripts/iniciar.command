#!/bin/bash
# WORKER — iniciar (libera emergencia, evita duplicados, carga launchd)
set -euo pipefail
TARGET="$HOME/WORKER"
[ -d "$TARGET" ] || TARGET="$(cd "$(dirname "$0")/.." && pwd)"
cd "$TARGET"

# Evitar instancias duplicadas
if pgrep -f "$TARGET/agent.py daemon" >/dev/null 2>&1; then
  echo "WORKER ya está corriendo. No se inicia una segunda instancia."
  echo "Para reiniciar: ./scripts/detener.command && ./scripts/iniciar.command"
  exit 0
fi

rm -f data/EMERGENCY_STOP data/.worker.pid
PLIST="$HOME/Library/LaunchAgents/com.worker.agent.plist"
PREVENT=$(python3 -c 'import json;print(bool(json.load(open("config.json")).get("prevent_sleep_while_working", False)))' 2>/dev/null || echo False)
if [ -f "$PLIST" ]; then
  launchctl unload "$PLIST" 2>/dev/null || true
  launchctl load "$PLIST"
  echo "WORKER iniciado en segundo plano (launchd, com.worker.agent, KeepAlive)."
  [ "$PREVENT" = "True" ] && echo "caffeinate activo: la Mac no entrará en reposo mientras WORKER trabaja."
else
  echo "launchd no configurado; primer plano (Ctrl+C para salir). Corré instalar.command para dejarlo automático."
  if [ "$PREVENT" = "True" ] && command -v caffeinate >/dev/null 2>&1; then
    exec caffeinate -i python3 agent.py daemon
  else
    exec python3 agent.py daemon
  fi
fi
echo "WORKER funciona sin abrir el navegador. Panel opcional: http://127.0.0.1:8000"
