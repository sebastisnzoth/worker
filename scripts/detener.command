#!/bin/bash
# WORKER — detener: parada de emergencia + descarga de launchd (conserva datos)
set -euo pipefail
TARGET="$HOME/WORKER"
[ -d "$TARGET" ] || TARGET="$(cd "$(dirname "$0")/.." && pwd)"
cd "$TARGET"
PLIST="$HOME/Library/LaunchAgents/com.worker.agent.plist"
if [ -f "$PLIST" ]; then
  launchctl unload "$PLIST" 2>/dev/null || true
  echo "Servicio launchd detenido."
fi
if pgrep -f "$TARGET/agent.py" >/dev/null 2>&1; then
  pkill -TERM -f "$TARGET/agent.py" 2>/dev/null || true
  sleep 2
  pgrep -f "$TARGET/agent.py" >/dev/null 2>&1 && pkill -KILL -f "$TARGET/agent.py" 2>/dev/null || true
  echo "Procesos WORKER terminados."
fi
mkdir -p data
printf 'STOP %s activado por detener.command\n' "$(date +%Y-%m-%dT%H:%M:%S)" > data/EMERGENCY_STOP
rm -f data/.worker.pid
echo "PARADA DE EMERGENCIA activada. WORKER no ejecutará acciones hasta iniciar.command."
