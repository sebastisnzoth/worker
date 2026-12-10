#!/bin/bash
# WORKER — alias retrocompatible: la implementación vive en conectar-gmail.command
set -uo pipefail
TARGET="${WORKER_HOME:-$HOME/WORKER}"
[ -d "$TARGET" ] || TARGET="$(cd "$(dirname "$0")/.." && pwd)"
exec "$TARGET/scripts/conectar-gmail.command"
