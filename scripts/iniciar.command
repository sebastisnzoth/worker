#!/bin/bash
# WORKER — iniciar (libera la parada de emergencia y carga el servicio launchd)
set -euo pipefail
TARGET="$HOME/WORKER"
[ -d "$TARGET" ] || TARGET="$(cd "$(dirname "$0")/.." && pwd)"
cd "$TARGET"
rm -f data/EMERGENCY_STOP
echo "Parada de emergencia: liberada."
PLIST="$HOME/Library/LaunchAgents/com.worker.agent.plist"
if [ -f "$PLIST" ]; then
  launchctl unload "$PLIST" 2>/dev/null || true
  launchctl load "$PLIST"
  echo "WORKER iniciado en segundo plano (launchd, com.worker.agent)."
else
  echo "launchd no configurado; iniciando en primer plano (Ctrl+C para salir)..."
  python3 agent.py daemon
fi
echo "Panel: http://127.0.0.1:8000"
