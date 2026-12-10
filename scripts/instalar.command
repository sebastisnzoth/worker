#!/bin/bash
# WORKER — Instalador para macOS 10.15 (Catalina, Intel)
set -euo pipefail
cd "$(dirname "$0")/.."
echo "==============================================="
echo "  WORKER — Instalación"
echo "==============================================="

# 1) Python 3
if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 no está instalado."
  echo "Instalá las Command Line Tools:  xcode-select --install"
  echo "o descargá Python 3.9+ desde https://www.python.org/downloads/macos/"
  exit 1
fi
PYV=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
echo "python3 encontrado (versión $PYV)"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' || {
  echo "ERROR: se requiere Python 3.8 o superior."
  exit 1
}

# 2) Destino de instalación
TARGET="$HOME/WORKER"
echo "Instalando en $TARGET ..."
mkdir -p "$TARGET"
RING="data config.local.json"   # nunca se pisan en actualizaciones
for item in $RING; do
  if [ -e "$TARGET/$item" ]; then cp -R "$TARGET/$item" "/tmp/worker_backup_$item" 2>/dev/null || true; fi
done
rsync -a --exclude 'data' --exclude '.git' --exclude 'config.local.json' --exclude '.pytest_cache' --exclude '__pycache__' ./ "$TARGET/" 2>/dev/null || {
  # rsync puede no existir; copia con find+cp
  (cd . && find . -path ./data -prune -o -path ./.git -prune -o -path './config.local.json' -prune -o -type f -print0) | while IFS= read -r -d '' f; do
    mkdir -p "$TARGET/$(dirname "$f")"; cp "$f" "$TARGET/$f"
  done
}
mkdir -p "$TARGET/data/deliverables"
chmod +x "$TARGET"/scripts/*.command
touch "$TARGET/data/.keep"

# 3) launchd: inicio automático al iniciar sesión
PLIST_DIR="$HOME/Library/LaunchAgents"
PLIST="$PLIST_DIR/com.worker.agent.plist"
mkdir -p "$PLIST_DIR"
python3 - << 'PY'
import os
target = os.path.expanduser("~/WORKER")
plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.worker.agent</string>
  <key>ProgramArguments</key>
  <array><string>/usr/bin/env</string><string>python3</string><string>{target}/agent.py</string><string>daemon</string></array>
  <key>WorkingDirectory</key><string>{target}</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>{target}/data/worker.log</string>
  <key>StandardErrorPath</key><string>{target}/data/worker.log</string>
</dict>
</plist>
"""
with open(os.path.expanduser("~/Library/LaunchAgents/com.worker.agent.plist"), "w") as f:
    f.write(plist)
print("launchd configurado: com.worker.agent")
PY

echo ""
echo "Instalación completa."
echo "Siguiente paso: doble clic en scripts/conectar.command (IA) y scripts/iniciar.command (arrancar)."
echo "Panel: http://127.0.0.1:8000"
read -r -p "Presioná ENTER para cerrar..."
