#!/bin/bash
# WORKER — Actualizar SIN perder datos ni credenciales.
# Soporta: (a) clones git, (b) instalaciones desde ZIP (sin .git) — descarga el
# snapshot del branch y copia el código encima, conservando data/ y config.local.json.
set -uo pipefail

TARGET="${WORKER_HOME:-$HOME/WORKER}"
[ -d "$TARGET" ] || TARGET="$(cd "$(dirname "$0")/.." && pwd)"
cd "$TARGET"
echo "===== WORKER — Actualización ====="

# 1) Respaldo completo previo (siempre)
mkdir -p data/backups
STAMP=$(date '+%Y%m%d-%H%M%S')
[ -f data/runtime.db ] && cp data/runtime.db "data/backups/runtime-pre-update-$STAMP.db" && echo "DB respaldada: runtime-pre-update-$STAMP.db"
[ -f config.local.json ] && cp config.local.json "data/backups/config.local.json-$STAMP" && echo "config.local.json respaldado"
[ -f config.json ] && cp config.json "data/backups/config.json-$STAMP"

# 2) Detener instancia en ejecución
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
  BRANCH="${WORKER_BRANCH:-arena/4309255d-worker}"
  REPO="${WORKER_REPO:-sebastisnzoth/worker}"
  echo "Instalación sin .git (desde ZIP): descargando snapshot de $REPO@$BRANCH ..."
  TMP=$(mktemp -d)
  URL="https://codeload.github.com/$REPO/tar.gz/refs/heads/$BRANCH"
  if ! curl -fL "$URL" -o "$TMP/worker.tgz"; then
    echo "ERROR: no se pudo descargar $URL"
    echo "Descargá el snapshot manualmente y ejecutá instalar.command conservando data/ y config.local.json."
    rm -rf "$TMP"
    exit 1
  fi
  python3 - "$TMP" "$TARGET" << 'PY'
import os
import shutil
import sys
import tarfile

tmp, target = sys.argv[1], sys.argv[2]
with tarfile.open(os.path.join(tmp, "worker.tgz"), "r:gz") as tar:
    tar.extractall(tmp)
snapshots = [d for d in os.listdir(tmp) if os.path.isdir(os.path.join(tmp, d)) and d != "__MACOSX"]
if not snapshots:
    print("ERROR: snapshot vacío")
    sys.exit(1)
src = os.path.join(tmp, snapshots[0])

# NUNCA tocar datos del usuario; copiar SOLO código y recursos
PRESERVE_TOP = {"data", ".git", "config.local.json", ".env"}
for item in os.listdir(src):
    if item in PRESERVE_TOP:
        continue
    s = os.path.join(src, item)
    d = os.path.join(target, item)
    if os.path.isdir(s):
        if os.path.exists(d):
            shutil.rmtree(d)
        shutil.copytree(s, d, ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc", ".pytest_cache", "node_modules", ".arena"))
    else:
        shutil.copy2(s, d)
print("Código actualizado desde snapshot (data/ y config.local.json preservados).")
PY
  rm -rf "$TMP"
  find "$TARGET/scripts" -name "*.command" -exec chmod +x {} \; 2>/dev/null || true
fi
NEW_VERSION=$(cat VERSION 2>/dev/null || echo "?")
echo "Versión: $OLD_VERSION -> $NEW_VERSION"

# 4) Verificar que el código nuevo importa y los tests pasan (si pytest existe)
python3 -c "from worker import engine, server; print('Código nuevo OK')" || { echo "ERROR: el código actualizado no importa. Restaurá data/backups/ y reportá en GitHub."; exit 1; }
if python3 -c "import pytest" >/dev/null 2>&1; then
  python3 -m pytest tests/ -q && echo "Tests OK" || { echo "AVISO: tests con fallos — revisar antes de usar"; }
else
  echo "(pytest no instalado; pruebas omitidas — pip3 install pytest para verificar)"
fi

# 5) Reinstalar launchd (misma plist con la ruta actual) y arrancar.
#    Si WORKER_HOME está seteado (uso avanzado/pruebas) se omite este paso.
if [ -n "${WORKER_HOME:-}" ]; then
  echo "WORKER_HOME seteado — se omite la reinstalación de launchd."
  echo "Tus datos y credenciales se conservaron en $TARGET/data y $TARGET/config.local.json"
  exit 0
fi
if ! bash scripts/instalar.command --quiet; then echo "Reinstalación con problemas — revisá el log."; exit 1; fi
echo ""
echo "Actualización completa. Tus datos y credenciales se conservaron en $TARGET/data y $TARGET/config.local.json"
echo "Respaldos: $TARGET/data/backups/ (runtime-pre-update-$STAMP.db)"
if [ -t 0 ]; then read -r -p "Presioná ENTER para cerrar..."; fi
