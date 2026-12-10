#!/bin/bash
# WORKER — actualizar SIN perder datos (data/ y config.local.json se conservan)
set -euo pipefail
TARGET="$HOME/WORKER"
[ -d "$TARGET" ] || TARGET="$(cd "$(dirname "$0")/.." && pwd)"
cd "$TARGET"
if [ -d .git ]; then
  echo "Actualizando vía git (se conservan data/ y config.local.json)..."
  git fetch origin
  BRANCH=$(git branch --show-current)
  git stash push --include-untracked -m "worker-autostash-$(date +%s)" >/dev/null 2>&1 || true
  git pull --ff-only origin "$BRANCH" || echo "AVISO: pull falló; revisá conflictos manualmente."
  echo "Actualización completada."
else
  echo "No es un clon git. Para actualizar, descargá el ZIP nuevo del releases de GitHub"
  echo "y volvé a ejecutar instalar.command (data/ y config.local.json se preservan)."
fi
