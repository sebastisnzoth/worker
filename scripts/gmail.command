#!/bin/bash
# WORKER — conectar el correo comercial (Gmail) con contraseña de aplicación.
# No se guarda nada en la nube: las credenciales quedan SOLO en config.local.json (gitignored).
set -uo pipefail
TARGET="$HOME/WORKER"
[ -d "$TARGET" ] || TARGET="$(cd "$(dirname "$0")/.." && pwd)"
cd "$TARGET"
echo "===== WORKER — Correo comercial (Gmail) ====="
echo "Requisitos:"
echo "  1) Activar Verificación en 2 pasos en tu cuenta Google."
echo "  2) Crear una CONTRASEÑA DE APLICACIÓN: https://myaccount.google.com/apppasswords"
echo "     (elegí 'Correo' / 'Mac') — 16 letras, pegala acá. NO es tu contraseña normal."
echo "Nota: OAuth de Google requiere librerías externas; en Catalina usamos contraseña"
echo "de aplicación, que funciona con IMAP/SMTP estándar y queda guardada localmente."
echo ""
read -r -p "Gmail (tu cuenta comercial, ej nombre@empresa.com): " EMAIL
read -r -s -p "Contraseña de aplicación (16 caracteres): " PASS; echo
if [ -z "$EMAIL" ] || [ -z "$PASS" ]; then
  echo "Cancelado (vacío)."
  exit 1
fi
EMAIL="$EMAIL" PASS="$PASS" python3 - << 'PY'
import imaplib
import smtplib
import ssl
import os
import sys

email = os.environ["EMAIL"].strip().lower()
pw = os.environ["PASS"].replace(" ", "")
ctx = ssl.create_default_context()
print(f"Verificando IMAP (imap.gmail.com) como {email} ...")
try:
    with imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=25) as imap:
        imap.login(email, pw)
    print("  IMAP OK")
except Exception as e:
    print(f"  IMAP FALLO: {e}")
    sys.exit(2)
print(f"Verificando SMTP (smtp.gmail.com) ...")
try:
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ctx, timeout=25) as s:
        s.login(email, pw)
    print("  SMTP OK")
except Exception as e:
    print(f"  SMTP FALLO: {e}")
    sys.exit(3)
from worker.config import save_local_config
save_local_config({"email": {
    "enabled": True,
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 465,
    "smtp_user": email,
    "smtp_password": pw,
    "imap_host": "imap.gmail.com",
    "imap_port": 993,
    "from_name": "WORKER",
    "daily_cap": 10,
    "auto_send": False,
}})
print("")
print("Correo guardado en config.local.json (enabled=true, auto_send=FALSE).")
print("Por ahora WORKER NO enviará correos automáticamente: cada envío real requiere")
print("que actives auto_send tras revisar el panel (python3 agent.py o editar config.local.json).")
print("Bajas ('baja'/'unsubscribe') y respuestas se procesan solas en cada ciclo.")
PY
echo ""
echo "Listo. Corré 'python3 agent.py diagnose' o revisá el panel para confirmar."
