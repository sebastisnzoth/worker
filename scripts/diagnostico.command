#!/bin/bash
# WORKER — diagnóstico completo del sistema
set -uo pipefail
TARGET="$HOME/WORKER"
[ -d "$TARGET" ] || TARGET="$(cd "$(dirname "$0")/.." && pwd)"
cd "$TARGET"
echo "===== WORKER — Diagnóstico $(date) ====="
echo ""
echo "== 1) Python =="
python3 --version || echo "PYTHON3 NO DISPONIBLE"
echo ""
echo "== 2) Estructura =="
for f in config.json agent.py server.py worker/cli.py dashboard/index.html; do
  [ -e "$f" ] && echo "  OK  $f" || echo "  FALTA $f"
done
echo ""
echo "== 3) Parada de emergencia =="
[ -f data/EMERGENCY_STOP ] && { echo "  ACTIVA:"; cat data/EMERGENCY_STOP; } || echo "  inactiva (correcto)"
echo ""
echo "== 4) IA (FreeLLMAPI) =="
python3 -m worker.cli diagnose 2>&1 | sed 's/^/  /'
echo ""
echo "== 5) Puerto 8000 (panel) =="
python3 - << 'PY'
import socket
s = socket.socket(); s.settimeout(2)
try:
    s.connect(("127.0.0.1", 8000)); print("  panel escuchando en 8000")
except OSError:
    print("  panel NO iniciado (ejecutá scripts/iniciar.command o python3 server.py)")
finally:
    s.close()
PY
echo ""
echo "== 6) Heartbeat (última corrida del motor) =="
[ -f data/.heartbeat ] && echo "  último ciclo OK: $(cat data/.heartbeat)" || echo "  aún no hay heartbeat (primera corrida pendiente)"
echo ""
echo "== 6b) Últimas líneas de error =="
tail -n 15 data/worker.log 2>/dev/null || echo "  sin log todavía"
echo ""
echo "== 7) launchd =="
launchctl list 2>/dev/null | grep -i worker || echo "  com.worker.agent no cargado"
echo ""
echo "== 8) Disco y datos =="
df -h "$HOME" | tail -n 1
du -sh data 2>/dev/null || echo "  data/ vacía (primer arranque)"
echo ""
read -r -p "Presioná ENTER para cerrar..."
