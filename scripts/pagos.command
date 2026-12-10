#!/bin/bash
# WORKER — configurar cobros (sandbox por defecto; NUNCA retiros/transferencias)
set -uo pipefail
TARGET="$HOME/WORKER"
[ -d "$TARGET" ] || TARGET="$(cd "$(dirname "$0")/.." && pwd)"
cd "$TARGET"
echo "===== WORKER — Configuración de cobros ====="
echo "Reglas duras: los agentes NO pueden retirar ni transferir fondos."
echo "Todo queda en modo sandbox hasta que lo cambies explícitamente."
echo ""
PS3="Elegí un proveedor: "
select prov in "Stripe (internacional, tarjeta)" "Mercado Pago (Brasil, Pix)" "PayPal (alternativa)" "Ver estado actual" "Salir"; do
  case "$REPLY" in
    1|2|3)
      case "$REPLY" in
        1) KEY=stripe; NAME="Stripe";;
        2) KEY=mercadopago; NAME="Mercado Pago";;
        3) KEY=paypal; NAME="PayPal";;
      esac
      echo ""
      echo "--- $NAME ---"
      echo "Pegá tus credenciales de SANDBOX (podés dejar vacío para cancelar)."
      if [ "$KEY" = "stripe" ]; then
        read -r -s -p "Secret key (sk_test_...): " SK; echo
        read -r -s -p "Webhook secret (whsec_...): " WH; echo
        P1="$SK" P2="$WH" PROVIDER="$KEY" python3 - << 'PY'
import os
from worker.config import save_local_config
p, s1, s2 = os.environ["PROVIDER"], os.environ["P1"], os.environ["P2"]
save_local_config({"payments": {p: {"enabled": bool(s1), "secret_key": s1, "webhook_secret": s2, "sandbox": True}}})
print("Stripe guardado en config.local.json (sandbox).")
PY
      elif [ "$KEY" = "mercadopago" ]; then
        read -r -s -p "Access token (TEST-...): " TK; echo
        read -r -s -p "Webhook secret: " WH; echo
        P1="$TK" P2="$WH" PROVIDER="$KEY" python3 - << 'PY'
import os
from worker.config import save_local_config
p, s1, s2 = os.environ["PROVIDER"], os.environ["P1"], os.environ["P2"]
save_local_config({"payments": {p: {"enabled": bool(s1), "access_token": s1, "webhook_secret": s2, "sandbox": True}}})
print("Mercado Pago guardado en config.local.json (sandbox).")
PY
      else
        read -r -s -p "Client ID: " CI; echo
        read -r -s -p "Client secret: " CS; echo
        P1="$CI" P2="$CS" PROVIDER="$KEY" python3 - << 'PY'
import os
from worker.config import save_local_config
p, s1, s2 = os.environ["PROVIDER"], os.environ["P1"], os.environ["P2"]
save_local_config({"payments": {p: {"enabled": bool(s1 and s2), "client_id": s1, "client_secret": s2, "sandbox": True}}})
print("PayPal guardado en config.local.json (sandbox).")
PY
      fi
      ;;
    4)
      python3 - << 'PY'
from worker.config import load_config
cfg = load_config()["payments"]
print("== Estado de proveedores ==")
for name, c in cfg.items():
    if isinstance(c, dict):
        print(f"  {name:<12} habilitado={c.get('enabled', False)}  sandbox={c.get('sandbox', True)}")
print("Webhooks: apuntá Stripe a  http://<tu-host>/webhooks/stripe")
print("           Mercado Pago a http://<tu-host>/webhooks/mercadopago")
PY
      ;;
    5) break;;
    *) echo "Opción inválida";;
  esac
done
