#!/bin/bash
# WORKER — Instalador único para macOS 10.15 Catalina (Intel) y posteriores.
# Un solo archivo, sin dependencias externas. Preserva datos y credenciales.
set -euo pipefail
QUIET="${1:-}"

TARGET="$HOME/WORKER"
LOG="$TARGET/data/worker-install.log"
mkdir -p "$TARGET/data"
exec > >(tee -a "$LOG") 2>&1

echo "==============================================="
echo "  WORKER — Instalación para macOS Catalina"
echo "  $(date '+%Y-%m-%d %H:%M:%S')"
echo "==============================================="

# ---- 1) Python 3.8+
if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: falta python3. Instalá las Command Line Tools:"
  echo "    xcode-select --install"
  echo "o Python 3.8+ desde https://www.python.org/downloads/macos/ (Universal2 / Intel)"
  exit 1
fi
PYVER=$(python3 -c 'import sys;print(sys.version_info.minor + 10*sys.version_info.major)')
python3 -c 'import sys;sys.exit(0 if sys.version_info >= (3,8) else 1)' || { echo "ERROR: se requiere Python 3.8+"; exit 1; }
echo "python3 $(python3 -c 'import sys;print(".".join(map(str,sys.version_info[:3])))')  OK"

# ---- 2) Respaldo de la instalación anterior y datos
BKROOT="$TARGET/data/backups"
mkdir -p "$BKROOT"
STAMP=$(date '+%Y%m%d-%H%M%S')
if [ -f "$TARGET/data/runtime.db" ]; then
  cp "$TARGET/data/runtime.db" "$BKROOT/runtime-$STAMP.db"
  echo "Base de datos respaldada en data/backups/runtime-$STAMP.db"
fi
for f in config.json config.local.json; do
  [ -f "$TARGET/$f" ] && cp "$TARGET/$f" "$BKROOT/$f-$STAMP" && echo "Respaldado $f"
done

# ---- 3) Versión anterior: detener y evitar duplicados
PLIST="$HOME/Library/LaunchAgents/com.worker.agent.plist"
if launchctl list 2>/dev/null | grep -q "com.worker.agent"; then
  echo "Detectada instalación anterior: descargando com.worker.agent ..."
  launchctl unload "$PLIST" 2>/dev/null || true
fi
# Terminar procesos WORKER colgados (nunca toca otros python)
if pgrep -f "$TARGET/agent.py" >/dev/null 2>&1; then
  echo "Terminando procesos WORKER previos..."
  pkill -f "$TARGET/agent.py" 2>/dev/null || true
  sleep 1
fi
[ -f "$TARGET/data/.worker.pid" ] && rm -f "$TARGET/data/.worker.pid"

# ---- 4) Copiar código nuevo (PRESERVA: data/, config.local.json, backups)
SRC="$(cd "$(dirname "$0")/.." && pwd)"
echo "Copiando código desde $SRC -> $TARGET ..."
( cd "$SRC" && find . \
    -path ./data -prune -o \
    -path ./.git -prune -o \
    -path './config.local.json' -prune -o \
    -path ./.pytest_cache -prune -o \
    -path './installer/*.zip' -prune -o \
    -path '*__pycache__*' -prune -o \
    -type f -print0 ) | while IFS= read -r -d '' f; do
      mkdir -p "$TARGET/$(dirname "$f")"; cp "$f" "$TARGET/$f"
    done
mkdir -p "$TARGET/data/deliverables"
chmod +x "$TARGET"/scripts/*.command 2>/dev/null || true

# ---- 5) launchd: inicio automático al iniciar sesión (KeepAlive)
PREVENT_SLEEP=$(python3 -c 'import json;print(bool(json.load(open("'"$TARGET"'/config.json")).get("prevent_sleep_while_working", False)))' 2>/dev/null || echo False)
mkdir -p "$HOME/Library/LaunchAgents"
python3 - "$TARGET" "$PREVENT_SLEEP" "$PLIST" << 'PY'
import sys
target, prevent, plist = sys.argv[1], sys.argv[2] == "True", sys.argv[3]
caffeinate = '<string>/usr/bin/caffeinate</string><string>-i</string>' if prevent else ''
prog = f'<array>{caffeinate}<string>/usr/bin/env</string><string>python3</string><string>{target}/agent.py</string><string>daemon</string></array>'
content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.worker.agent</string>
  <key>ProgramArguments</key>
  {prog}
  <key>WorkingDirectory</key><string>{target}</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>ProcessType</key><string>Background</string>
  <key>LowPriorityIO</key><true/>
  <key>Nice</key><integer>10</integer>
  <key>StandardOutPath</key><string>{target}/data/worker.log</string>
  <key>StandardErrorPath</key><string>{target}/data/worker.log</string>
</dict>
</plist>
"""
with open(plist, "w") as f:
    f.write(content)
print(f"launchd configurado (prevent_sleep={prevent}): {plist}")
PY

# ---- 6) Diagnóstico automático al final de la instalación
echo ""
echo "== Diagnóstico rápido =="
python3 "$TARGET/agent.py" status || true
echo ""
echo "════════════════════════════════════════════════"
echo "  WORKER instalado en $TARGET"
echo "  Datos y credenciales: conservados (config.local.json, data/runtime.db)"
echo "  Siguiente paso: ./scripts/conectar.command  (IA)"
echo "                  ./scripts/iniciar.command   (arranca y sigue tras reiniciar)"
echo "  Panel (opcional): http://127.0.0.1:8000  — WORKER funciona sin abrir el navegador"
echo "════════════════════════════════════════════════"
if [ "$QUIET" != "--quiet" ] && [ -t 0 ]; then read -r -p "Presioná ENTER para cerrar..."; fi
