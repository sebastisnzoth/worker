#!/bin/bash
# WORKERIA — conectar el correo comercial (Gmail) con contraseña de aplicación.
# - Credenciales SOLO en config.local.json (gitignored); nunca salen de tu Mac.
# - Se crea la etiqueta IMAP "WORKERIA": los correos de WORKERIA viven ahí y
#   tu bandeja personal no se lee, no se modifica ni se borra.
set -uo pipefail
TARGET="${WORKER_HOME:-$HOME/WORKER}"
[ -d "$TARGET" ] || TARGET="$(cd "$(dirname "$0")/.." && pwd)"
cd "$TARGET"
echo "===== WORKERIA — Correo comercial (Gmail) ====="
echo "Cuenta: se usará la cuenta que indiques (p. ej. sebastianzoth@gmail.com)."
echo "Requisitos (una sola vez):"
echo "  1) Activá Verificación en 2 pasos: https://myaccount.google.com/signinoptions/twosv"
echo "  2) Creá una CONTRASEÑA DE APLICACIÓN: https://myaccount.google.com/apppasswords"
echo "     → elegí app 'Correo' y dispositivo 'Mac' → 16 letras (sin espacios)."
echo ""
echo "Qué hace WORKERIA y qué NO hace:"
echo "  ✓ Envía propuestas/entregas/seguimientos etiquetados como WORKERIA"
echo "  ✓ Lee SOLO la etiqueta IMAP 'WORKERIA' (respuestas vinculadas a sus propuestas)"
echo "  ✓ Tope: 10 contactos comerciales por día · pie de baja · supresiones"
echo "  ✗ NO lee, NO modifica, NO borra tu correo personal"
echo "  ✗ NO usa tu contraseña normal de Google"
echo ""
read -r -p "Gmail comercial (ej sebastianzoth@gmail.com): " EMAIL
read -r -s -p "Contraseña de aplicación (16 caracteres, entrada oculta): " PASS; echo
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

print(f"1/4 Verificando IMAP (imap.gmail.com:993) como {email} ...")
try:
    with imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=25) as imap:
        imap.login(email, pw)
    print("     IMAP OK")
except Exception as e:
    print(f"     IMAP FALLÓ: {e}")
    print("     Revisá que la contraseña de aplicación sea correcta y 2FA esté activo.")
    sys.exit(2)

print("2/4 Verificando SMTP (smtp.gmail.com:465) ...")
try:
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ctx, timeout=25) as s:
        s.login(email, pw)
    print("     SMTP OK")
except Exception as e:
    print(f"     SMTP FALLÓ: {e}")
    sys.exit(3)

print("3/4 Creando/verificando la etiqueta IMAP 'WORKERIA' ...")
try:
    with imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=25) as imap:
        imap.login(email, pw)
        try:
            imap.create('"WORKERIA"')
            print("     Etiqueta WORKERIA creada.")
        except Exception:
            print("     Etiqueta WORKERIA ya existía.")
        status, data = imap.list('""', '"WORKERIA"')
        if not data or not any(x for x in data if x):
            print("     AVISO: no pude confirmar la etiqueta tras crearla.")
            sys.exit(4)
        print("     WORKERIA leerá/enviará SOLO en esa etiqueta.")
except Exception as e:
    print(f"     No se pudo crear la etiqueta: {e}")
    sys.exit(4)

print("4/4 Guardando en config.local.json (local, no versionado) ...")
from worker.config import save_local_config
save_local_config({"email": {
    "enabled": True,
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 465,
    "smtp_user": email,
    "smtp_password": pw,
    "imap_host": "imap.gmail.com",
    "imap_port": 993,
    "from_name": "Sebastián — WORKERIA",
    "daily_cap": 10,
    "auto_send": False,
    "label": "WORKERIA",
    "scan_label": "WORKERIA",
}})
print("     Guardado: email.enabled=true · daily_cap=10 · auto_send=FALSE (nada se envía hasta que lo actives).")
PY
echo ""
echo "Listo. Para revisar el estado:  python3 agent.py activate --check"
echo "Para habilitar envíos automáticos tras revisar: poné auto_send=true en config.local.json"
echo "(o autorizá propuesta por propuesta desde el panel; cada envío lleva el id del mensaje al panel)."
echo "Tu correo personal queda intacto: WORKERIA jamás lo abre."
