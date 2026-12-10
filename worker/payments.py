"""Cobros WORKER — Mercado Pago (Pix), Stripe (internacional), PayPal (alternativa).

Garantías duras del sistema:
- Los agentes NO pueden retirar ni transferir fondos (no existen esas funciones).
- Todo proveedor está DESHABILITADO por defecto hasta configurar credenciales sandbox/producción.
- Webhooks autenticados por firma; eventos duplicados descartados por event_id.
- Ingresos solo se registran como verified=1 tras verificación con el proveedor.
- Las comisiones se registran como kind='fee' separadas del ingreso bruto.
"""
import hashlib
import hmac
import json
import time
import urllib.request
import urllib.error

from .security import PermissionDenied


class PaymentError(Exception):
    pass


def _provider_cfg(config, name):
    return (((config or {}).get("payments") or {}).get(name)) or {}


def provider_enabled(config, name):
    return bool(_provider_cfg(config, name).get("enabled"))


def _http_json(url, method="GET", headers=None, body=None, timeout=25):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/json")
    if data:
        req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        return e.code, {"error": json.loads(e.read().decode("utf-8", errors="replace") or "{}")}
    except Exception as e:
        raise PaymentError(f"Error de red con {url}: {e}")


# ---------------------------------------------------------------- Stripe
def stripe_verify_webhook(payload: bytes, signature_header: str, webhook_secret: str,
                          tolerance_seconds: int = 300) -> bool:
    """Verifica Stripe-Signature (esquema t=timestamp,v1=firma)."""
    if not signature_header or not webhook_secret:
        return False
    parts = dict(item.split("=", 1) for item in signature_header.split(",") if "=" in item)
    timestamp = parts.get("t")
    v1 = parts.get("v1")
    if not timestamp or not v1:
        return False
    try:
        ts = int(timestamp)
    except ValueError:
        return False
    if abs(time.time() - ts) > tolerance_seconds:
        return False
    signed = f"{timestamp}.".encode("utf-8") + payload
    expected = hmac.new(webhook_secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, v1)


def stripe_create_payment_link(config, amount_usd, description, success_url=None):
    cfg = _provider_cfg(config, "stripe")
    if not provider_enabled(config, "stripe"):
        raise PermissionDenied("Stripe deshabilitado. Activá payments.stripe en config.local.json con claves sandbox.")
    if not cfg.get("secret_key"):
        raise PaymentError("Falta payments.stripe.secret_key (usá clave sandbox sk_test_...)")
    import urllib.parse
    base = "https://api.stripe.com/v1/payment_links"
    fields = {
        "line_items[0][price_data][currency]": "usd",
        "line_items[0][price_data][unit_amount]": str(int(round(amount_usd * 100))),
        "line_items[0][price_data][product_data][name]": description[:120],
        "line_items[0][quantity]": "1",
    }
    if success_url:
        fields["after_completion[type]"] = "redirect"
        fields["after_completion[redirect][url]"] = success_url
    req = urllib.request.Request(base, data=urllib.parse.urlencode(fields).encode(), method="POST")
    req.add_header("Authorization", f"Bearer {cfg['secret_key']}")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise PaymentError(f"Stripe HTTP {e.code}: {e.read().decode('utf-8', errors='replace')[:300]}")


def stripe_create_checkout_session(config, amount_usd, description, client_reference_id=None,
                                   success_url=None, kind="deposit"):
    """Crea una Checkout Session REAL (Stripe). Requiere claves sandbox o de producción."""
    cfg = _provider_cfg(config, "stripe")
    if not provider_enabled(config, "stripe"):
        raise PermissionDenied("Stripe deshabilitado. Activá payments.stripe en config.local.json.")
    if not cfg.get("secret_key"):
        raise PaymentError("Falta payments.stripe.secret_key (sk_test_... para sandbox)")
    import urllib.parse
    fields = {
        "mode": "payment",
        "line_items[0][price_data][currency]": "usd",
        "line_items[0][price_data][unit_amount]": str(int(round(amount_usd * 100))),
        "line_items[0][price_data][product_data][name]": description[:120],
        "line_items[0][quantity]": "1",
        "payment_intent_data[metadata][kind]": kind,
        "metadata[kind]": kind,
    }
    if client_reference_id:
        fields["client_reference_id"] = client_reference_id
        fields["metadata[order_public_id]"] = client_reference_id
    if success_url:
        fields["success_url"] = success_url + "?session_id={CHECKOUT_SESSION_ID}"
        fields["cancel_url"] = success_url
    req = urllib.request.Request("https://api.stripe.com/v1/checkout/sessions",
                                 data=urllib.parse.urlencode(fields).encode(), method="POST")
    req.add_header("Authorization", f"Bearer {cfg['secret_key']}")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise PaymentError(f"Stripe HTTP {e.code}: {e.read().decode('utf-8', errors='replace')[:300]}")


def stripe_is_sandbox(config):
    cfg = _provider_cfg(config, "stripe")
    return bool(cfg.get("sandbox", True)) and str(cfg.get("secret_key", "")).startswith("sk_test")


def mercadopago_is_sandbox(config):
    cfg = _provider_cfg(config, "mercadopago")
    return bool(cfg.get("sandbox", True))

# ------------------------------------------------------------ Mercado Pago (Pix)
def mercadopago_verify_webhook(query_params: dict, x_signature: str, x_request_id: str,
                               webhook_secret: str) -> bool:
    """Verifica x-signature de Mercado Pago (manifest id:..;request-id:..;ts:..;)."""
    if not x_signature or not webhook_secret:
        return False
    parts = dict(item.split("=", 1) for item in x_signature.split(",") if "=" in item)
    ts, v1 = parts.get("ts"), parts.get("v1")
    if not ts or not v1:
        return False
    data_id = str((query_params or {}).get("data.id") or (query_params or {}).get("id") or "")
    manifest = f"id:{data_id};request-id:{x_request_id or ''};ts:{ts};"
    expected = hmac.new(webhook_secret.encode("utf-8"),
                        manifest.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, v1)


def mercadopago_create_pix(config, amount_brl, description, payer_email=None, external_reference=None):
    cfg = _provider_cfg(config, "mercadopago")
    if not provider_enabled(config, "mercadopago"):
        raise PermissionDenied("Mercado Pago deshabilitado. Activá payments.mercadopago en config.local.json.")
    if not cfg.get("access_token"):
        raise PaymentError("Falta payments.mercadopago.access_token (usá token de sandbox)")
    body = {
        "transaction_amount": round(float(amount_brl), 2),
        "description": description[:120],
        "payment_method_id": "pix",
        "payer": {"email": payer_email or "comprador@example.com"},
    }
    if external_reference:
        body["external_reference"] = str(external_reference)
    status, data = _http_json("https://api.mercadopago.com/v1/payments", method="POST",
                              headers={"Authorization": f"Bearer {cfg['access_token']}",
                                       "X-Idempotency-Key": f"worker-{int(time.time()*1000)}"},
                              body=body)
    if status >= 400:
        raise PaymentError(f"Mercado Pago HTTP {status}: {json.dumps(data)[:300]}")
    return data


# ------------------------------------------------------------------ PayPal
def paypal_is_sandbox(config):
    cfg = _provider_cfg(config, "paypal")
    return bool(cfg.get("sandbox", True))


def paypal_production_approved(config):
    """La producción real requiere aprobación explícita del dueño (producción = dinero real)."""
    cfg = _provider_cfg(config, "paypal")
    return (not paypal_is_sandbox(config)) and bool(cfg.get("production_approved"))


def _paypal_base(cfg):
    return "https://api-m.sandbox.paypal.com" if bool(cfg.get("sandbox", True)) else "https://api-m.paypal.com"


def _paypal_token(cfg):
    import base64
    if not cfg.get("client_id") or not cfg.get("client_secret"):
        raise PaymentError("Faltan payments.paypal.client_id / client_secret")
    creds = base64.b64encode(f"{cfg['client_id']}:{cfg['client_secret']}".encode()).decode()
    req = urllib.request.Request(
        f"{_paypal_base(cfg)}/v1/oauth2/token",
        data=b"grant_type=client_credentials",
        method="POST")
    req.add_header("Authorization", f"Basic {creds}")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            tok = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        raise PaymentError(f"PayPal auth falló: {e}")
    access = tok.get("access_token")
    if not access:
        raise PaymentError("PayPal no devolvió access_token")
    return access


def paypal_approve_url(order):
    """URL de aprobación del comprador dentro de la respuesta de PayPal."""
    for link in (order or {}).get("links") or []:
        if link.get("rel") in ("approve", "payer-action"):
            return link.get("href")
    return None


def paypal_create_order(config, amount_usd, description, reference_id=None,
                        custom_id=None, kind=None):
    cfg = _provider_cfg(config, "paypal")
    if not provider_enabled(config, "paypal"):
        raise PermissionDenied("PayPal deshabilitado. Activá payments.paypal en config.local.json.")
    # Producción real solo con aprobación explícita del dueño
    if not paypal_is_sandbox(config) and not bool(cfg.get("production_approved")):
        raise PermissionDenied(
            "PayPal en modo LIVE bloqueado: falta payments.paypal.production_approved=true "
            "(el dueño autoriza la producción solo tras verificar la captura en sandbox).")
    access = _paypal_token(cfg)
    unit = {"description": description[:120],
            "amount": {"currency_code": "USD", "value": f"{float(amount_usd):.2f}"}}
    if reference_id:
        unit["reference_id"] = str(reference_id)[:256]
    if custom_id:
        unit["custom_id"] = str(custom_id)[:127]
    if reference_id:
        unit["invoice_id"] = str(reference_id)[:127]
    status, order = _http_json(
        f"{_paypal_base(cfg)}/v2/checkout/orders", method="POST",
        headers={"Authorization": f"Bearer {access}"},
        body={"intent": "CAPTURE", "purchase_units": [unit]})
    if status >= 400:
        raise PaymentError(f"PayPal HTTP {status}: {json.dumps(order)[:300]}")
    return order


def paypal_get_order(config, order_id):
    cfg = _provider_cfg(config, "paypal")
    if not provider_enabled(config, "paypal"):
        raise PermissionDenied("PayPal deshabilitado.")
    access = _paypal_token(cfg)
    status, order = _http_json(
        f"{_paypal_base(cfg)}/v2/checkout/orders/{order_id}",
        headers={"Authorization": f"Bearer {access}"})
    if status >= 400:
        raise PaymentError(f"PayPal HTTP {status}: {json.dumps(order)[:300]}")
    return order


def paypal_capture_order(config, order_id):
    """Captura una orden APPROVED. Solo movimientos de COBRO (nunca retiros/transferencias)."""
    cfg = _provider_cfg(config, "paypal")
    if not provider_enabled(config, "paypal"):
        raise PermissionDenied("PayPal deshabilitado.")
    if not paypal_is_sandbox(config) and not bool(cfg.get("production_approved")):
        raise PermissionDenied(
            "PayPal en modo LIVE bloqueado: falta payments.paypal.production_approved=true.")
    access = _paypal_token(cfg)
    status, capture = _http_json(
        f"{_paypal_base(cfg)}/v2/checkout/orders/{order_id}/capture", method="POST",
        headers={"Authorization": f"Bearer {access}"},
        body={})
    if status >= 400:
        raise PaymentError(f"PayPal capture HTTP {status}: {json.dumps(capture)[:300]}")
    return capture


def paypal_capture_details(capture_body):
    """Extrae (capture_id, amount_usd, fee_usd, currency) de la respuesta de captura."""
    try:
        units = (capture_body or {}).get("purchase_units") or []
        captures = (((units[0] if units else {}).get("payments") or {}).get("captures")) or []
        cap = captures[0] if captures else {}
        amount = float((cap.get("amount") or {}).get("value") or 0)
        currency = (cap.get("amount") or {}).get("currency_code", "USD")
        breakdown = cap.get("seller_receivable_breakdown") or {}
        fee = float((breakdown.get("paypal_fee") or {}).get("value") or 0)
        capture_id = cap.get("id") or capture_body.get("id")
        status = cap.get("status") or capture_body.get("status")
        return {"capture_id": capture_id, "amount_usd": amount, "fee_usd": fee,
                "currency": currency, "status": status}
    except Exception:
        return {"capture_id": None, "amount_usd": 0.0, "fee_usd": 0.0,
                "currency": "USD", "status": "UNKNOWN"}


# --------------------------------------------------- libro mayor / duplicados
def record_income(db, provider, external_id, amount_usd, *, fee_usd=0.0,
                  platform=None, description="", verified=True, sandbox=False):
    """Registra un ingreso UNA sola vez (external_id UNIQUE)."""
    existing = db.query_one("SELECT id FROM ledger WHERE external_id=?", (external_id,))
    if existing:
        return {"recorded": False, "reason": "duplicado", "ledger_id": existing["id"]}
    from .rates import get_rates
    rates = get_rates()
    db.execute(
        "INSERT INTO ledger(kind, amount_usd, amount_brl, amount_ars, currency_rate_brl, "
        "currency_rate_ars, rate_source, platform, description, external_id, verified, sandbox) "
        "VALUES ('income',?,?,?,?,?,?,?,?,?,?,?)",
        (amount_usd, round(amount_usd * rates["BRL"], 2), round(amount_usd * rates["ARS"], 2),
         rates["BRL"], rates["ARS"], rates.get("source"), platform or provider,
         description, external_id, 1 if verified else 0, 1 if sandbox else 0))
    if fee_usd and fee_usd > 0:
        db.execute(
            "INSERT INTO ledger(kind, amount_usd, platform, description, external_id, verified) "
            "VALUES ('fee',?,?,?,?,1)",
            (fee_usd, platform or provider, f"Comisión {provider}", f"fee:{external_id}"))
    return {"recorded": True, "amount_usd": amount_usd, "fee_usd": fee_usd}


def record_webhook_event(db, provider, event_id, event_type, payload):
    """Descarta eventos ya procesados (prevención de cobros duplicados)."""
    if not event_id:
        return True  # sin ID no podemos deduplicar; el caller decide
    payload_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    existing = db.query_one("SELECT id FROM webhook_events WHERE event_id=?", (event_id,))
    if existing:
        return False
    db.execute(
        "INSERT INTO webhook_events(provider, event_id, event_type, payload_hash) VALUES (?,?,?,?)",
        (provider, event_id, event_type, payload_hash))
    return True
