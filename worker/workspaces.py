"""Espacios de trabajo aislados por pedido — producción real y auditable.

Estructura por pedido:
    data/workspaces/W-XXXXXXXX/
        src/           archivos de trabajo (lo que se entrega)
        versions/      versiones congeladas (v001, v002…) antes de cada cambio
        qa_report.json resultados de validación
        manifest.json  artefactos (nombre, sha256, fecha, pedido)

Reglas:
- NUNCA se ejecuta código enviado por un cliente. Los validadores solo
  COMPILAN (py_compile) o PARSEAN (CSV/JSON) — jamás eval/exec.
- Cada guardado queda versionado; el historial permite volver atrás.
- Sin red: la producción de WORKER usa datos locales + IA local.
"""
import csv
import hashlib
import json
import os
import py_compile
import re
import shutil
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACES_DIR = os.path.join(ROOT, "data", "workspaces")
KEEP_VERSIONS = 5
PLACEHOLDER_RE = re.compile(r"\[(PEGAR|NOMBRE|TODO|FIXME|XXX)[^\]]*\]|\bTODO\b|\bFIXME\b", re.I)


def _safe_name(text, max_len=40):
    s = re.sub(r"[^a-zA-Z0-9._-]+", "_", str(text)).strip("_")
    return s[:max_len] or "archivo"


def for_order(db, order):
    """Crea/devuelve el workspace de un pedido (dict con rutas + manifest)."""
    public_id = order.get("public_id") if isinstance(order, dict) else str(order)
    ws = os.path.join(WORKSPACES_DIR, _safe_name(public_id))
    os.makedirs(os.path.join(ws, "src"), exist_ok=True)
    os.makedirs(os.path.join(ws, "versions"), exist_ok=True)
    manifest_path = os.path.join(ws, "manifest.json")
    if os.path.exists(manifest_path):
        manifest = json.load(open(manifest_path, "r", encoding="utf-8"))
    else:
        manifest = {"public_id": public_id, "created_at": datetime.now().isoformat(timespec="seconds"),
                    "artifacts": []}
        json.dump(manifest, open(manifest_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return {"root": ws, "src": os.path.join(ws, "src"),
            "versions": os.path.join(ws, "versions"), "manifest": manifest_path}


def save_artifact(ws, filename, content):
    """Guarda un archivo versionado y actualiza el manifest."""
    filename = _safe_name(filename, 80)
    src_path = os.path.join(ws["src"], filename)
    os.makedirs(os.path.dirname(src_path), exist_ok=True)
    with open(src_path, "w", encoding="utf-8") as f:
        f.write(content)
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    v = _next_version(ws, filename)
    vdir = os.path.join(ws["versions"], v)
    os.makedirs(vdir, exist_ok=True)
    shutil.copy2(src_path, os.path.join(vdir, filename))
    manifest = json.load(open(ws["manifest"], "r", encoding="utf-8"))
    entry = {"file": filename, "sha256": digest, "version": v,
             "bytes": os.path.getsize(src_path),
             "saved_at": datetime.now().isoformat(timespec="seconds")}
    manifest["artifacts"] = [a for a in manifest.get("artifacts", []) if a["file"] != filename] + [entry]
    json.dump(manifest, open(ws["manifest"], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    _trim_versions(ws, filename)
    return src_path, entry


def _next_version(ws, filename):
    existing = [d for d in os.listdir(ws["versions"]) if d.startswith("v")] if os.path.isdir(ws["versions"]) else []
    nums = []
    for d in existing:
        try:
            nums.append(int(d[1:]))
        except ValueError:
            pass
    return f"v{(max(nums) + 1) if nums else 1:03d}"


def _trim_versions(ws, filename):
    vers = sorted([d for d in os.listdir(ws["versions"]) if d.startswith("v")])
    stale = vers[:-KEEP_VERSIONS] if len(vers) > KEEP_VERSIONS else []
    for d in stale:
        target = os.path.join(ws["versions"], d, filename)
        if os.path.exists(target):
            try:
                os.remove(target)
            except OSError:
                pass


def validate_artifact(path, min_chars=80):
    """Validadores por tipo. Devuelve (passed: bool, checks: list[dict])."""
    checks = []

    def add(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": str(detail)[:200]})

    exists = os.path.exists(path)
    add("existe el archivo", exists)
    if not exists:
        return False, checks
    size = os.path.getsize(path)
    add("no está vacío", size > 0, f"{size} bytes")
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
    except UnicodeDecodeError:
        add("legible utf-8", False)
        return False, checks
    ext = os.path.splitext(path)[1].lower()
    # Los formatos estructurados se validan por su parser; el mínimo de
    # caracteres aplica solo a documentos de texto (.md/.txt).
    if ext in (".md", ".txt"):
        add("longitud mínima", len(content.strip()) >= min_chars, f"{len(content.strip())} caracteres")
    add("sin placeholders sin resolver", not PLACEHOLDER_RE.search(content),
        (PLACEHOLDER_RE.search(content).group(0) if PLACEHOLDER_RE.search(content) else ""))
    if ext == ".csv":
        try:
            with open(path, newline="", encoding="utf-8") as f:
                rows = list(csv.reader(f))
            add("CSV parsea y tiene filas", len(rows) >= 2, f"{len(rows)} filas")
        except Exception as e:
            add("CSV parsea y tiene filas", False, str(e))
    elif ext == ".json":
        try:
            json.load(open(path, encoding="utf-8"))
            add("JSON válido", True)
        except Exception as e:
            add("JSON válido", False, str(e))
    elif ext == ".py":
        try:
            py_compile.compile(path, doraise=True)
            add("Python compila", True)
        except py_compile.PyCompileError as e:
            add("Python compila", False, str(e)[:150])
    elif ext == ".md":
        add("tiene encabezados", "#" in content)
    passed = all(c["ok"] for c in checks)
    return passed, checks


def write_qa_report(ws, artifact_path, passed, checks):
    report = {"artifact": os.path.basename(artifact_path), "path": artifact_path,
              "passed": bool(passed), "checks": checks,
              "at": datetime.now().isoformat(timespec="seconds")}
    out = os.path.join(ws["root"], "qa_report.json")
    json.dump(report, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out
