#!/usr/bin/env python3
"""Construye WORKER-installer-v<VERSION>.zip listo para distribuir.

Excluye: .git, data runtime, config.local.json, cachés, el propio ZIP.
Incluye: código completo + tests + docs + scripts (con permisos +x).
"""
import os
import stat
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = open(os.path.join(ROOT, "VERSION")).read().strip()
OUT = os.path.join(ROOT, "installer", f"WORKER-installer-v{VERSION}.zip")

EXCLUDE_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules"}
EXCLUDE_FILES = {"config.local.json", ".env"}
EXCLUDE_PREFIXES = ("data/runtime.db", "data/EMERGENCY_STOP", "data/.cache_rates.json",
                    "data/worker.log", "data/worker-install.log", "data/.heartbeat",
                    "data/.worker.pid", "data/backups/", "data/workspaces/",
                    "installer/WORKER-installer-")


def _excluded(rel):
    if any(rel.startswith(p) for p in EXCLUDE_PREFIXES):
        return True
    # No empaquetar entregables generados (se conservan solo .gitkeep)
    if rel.startswith("data/deliverables/") and not rel.endswith(".gitkeep"):
        return True
    return False


def iter_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for name in filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, ROOT)
            if name in EXCLUDE_FILES:
                continue
            if _excluded(rel):
                continue
            if rel.endswith(".pyc"):
                continue
            yield full, rel


def main():
    count = 0
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zf:
        for full, rel in iter_files():
            arc = os.path.join(f"WORKER-v{VERSION}", rel)
            info = zipfile.ZipInfo(arc)
            info.date_time = (2026, 12, 10, 0, 0, 0)
            mode = os.stat(full).st_mode
            if rel.startswith("scripts/") and rel.endswith(".command"):
                mode = stat.S_IFREG | 0o755
            else:
                mode = stat.S_IFREG | 0o644
            info.external_attr = mode << 16
            with open(full, "rb") as f:
                zf.writestr(info, f.read())
            count += 1
    size = os.path.getsize(OUT)
    print(f"Creado {OUT} ({size/1024:.1f} KB, {count} archivos)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
