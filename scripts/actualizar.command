#!/bin/bash
# WORKER — Actualizar desde GitHub sin perder datos ni credenciales.
set -euo pipefail

TARGET="$HOME/WORKER"
[ -d "$TARGET" ] || TARGET="$(cd "$(dirname "$0")/.." && pwd)"
cd "$TARGET"
echo "===== WORKER — Actualización ====="

# 1) Respaldo completo previo (siempre)
mkdir -p data/backups
STAMP=$(date '+%Y%m%d-%H%M%S')
[ -f data/runtime.db ] && cp data/runtime.db "data/backups/runtime-pre-update-$STAMP.db" && echo "DB respaldada: runtime-pre-update-$STAMP.db"
[ -f config.local.json ] && cp config.local.json "data/backups/config.local.json-$STAMP" && echo "config.local.json respaldado"
[ -f config.json ] && cp config.json "data/backups/config.json-$STAMP"

# 2) Detener instancia en ejecución (evita versiones anteriores simultáneas)
PLIST="$HOME/Library/LaunchAgents/com.worker.agent.plist"
if launchctl list 2>/dev/null | grep -q "com.worker.agent"; then
  echo "Deteniendo com.worker.agent ..."
  launchctl unload "$PLIST" 2>/dev/null || true
fi
if pgrep -f "$TARGET/agent.py" >/dev/null 2>&1; then
  pkill -f "$TARGET/agent.py" 2>/dev/null || true
  sleep 1
fi
OLD_VERSION=$(cat VERSION 2>/dev/null || echo "?")

# 3) Actualizar código
if [ -d .git ]; then
  BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "arena/4309255d-worker")
  echo "git pull origin $BRANCH ..."
  git fetch origin
  git stash push --include-untracked -m "worker-pre-update-$STAMP" >/dev/null 2>&1 || true
  if ! git pull --ff-only origin "$BRANCH"; then
    echo "ERROR: pull falló. Tu DB y config están respaldados en data/backups/."
    echo "Restaurá con: cp data/backups/runtime-pre-update-$STAMP.db data/runtime.db"
    exit 1
  fi
  git stash pop >/dev/null 2>&1 || true
else
  echo "No es un clon git: descargá WORKER-installer-v*.zip del último Release y volvé a ejecutar instalar.command"
  echo "(data/ y config.local.json se conservan igualmente)."
  exit 1
fi
NEW_VERSION=$(cat VERSION 2>/dev/null || echo "?")
echo "Versión: $OLD_VERSION -> $NEW_VERSION"

# 4) Verificar que el código nuevo importa y los tests pasan (si pytest existe)
python3 -c "from worker import engine, server; print('Código nuevo OK')" || { echo "ERROR: el código actualizado no importa. Restaurá data/backups/ y reportá en GitHub."; exit 1; }
if python3 -c "import pytest" >/dev/null 2>&1; then
  python3 -m pytest tests/ -q && echo "Tests: $(python3 -m pytest tests/ -q 2>&1 | tail -n 1)" || { echo "AVISO: tests con fallos — revisar antes de usar"; }
else
  echo "(pytest no instalado; pruebas omitidas — pip3 install pytest para verificar)"
fi

# 5) Reinstalar launchd (misma plist con la ruta actual) y arrancar
if ! bash scripts/instalar.command --quiet; then echo "Reinstalación con problemas — revisá el log."; exit 1; fi
echo ""
echo "Actualización completa. Tus datos y credenciales se conservaron."
echo "Log de diagnóstico: $TARGET/data/worker-install.log"
if [ -t 0 ]; then read -r -p "Presioná ENTER para cerrar..."; fi
