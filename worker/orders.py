"""Máquina de estados de pedidos del portal + circuito de pago completo.

Flujo: pending_payment → deposit_paid → in_production → awaiting_balance →
       completed → delivered   (cancelled en cualquier punto)

Reglas duras:
- Sin pago confirmado (webhook verificado) no se activa producción.
- El anticipo y el saldo son pagos SEPARADOS con external_id distintos.
- Todo movimiento queda en el libro mayor (con flag sandbox) y en la
  actividad; nada se da por cobrado sin verificación.
"""
import json
import time
import uuid

from . import payments
from .catalog import find_service

VALID_TRANSITIONS = {
    "pending_payment": {"deposit_paid", "cancelled"},
    "deposit_paid": {"in_production", "cancelled"},
    "in_production": {"awaiting_balance", "cancelled"},
    "awaiting_balance": {"completed", "cancelled"},
    "completed": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}


def new_public_id():
    return "W-" + uuid.uuid4().hex[:8].upper()


def create_order(db, service_key, client_name, client_email, lang="es", notes="",
                 deposit_pct=0.5):
    service = find_service(service_key)
    if service is None:
        raise ValueError(f"servicio desconocido: {service_key}")
    if not (0 < deposit_pct <= 1):
        raise ValueError("deposit_pct debe estar entre 0 y 1")
    public_id = new_public_id()
    cur = db.execute(
        """INSERT INTO orders(public_id, service_key, title, client_name, client_email,
                               lang, notes, amount_usd, currency, deposit_pct, status)
           VALUES (?,?,?,?,?,?,?,?,?,?, 'pending_payment')""",
        (public_id, service_key, service["name"], client_name.strip()[:120],
         (client_email or "").strip()[:160], lang, (notes or "")[:2000],
         service["price_usd"], service.get("currency", "USD"), float(deposit_pct)))
    return db.query_one("SELECT * FROM orders WHERE id=?", (cur.lastrowid,))


def transition(db, order_id, new_status, note=""):
    order = db.query_one("SELECT * FROM orders WHERE id=?", (order_id,))
    if not order:
        raise ValueError("pedido no encontrado")
    allowed = VALID_TRANSITIONS.get(order["status"], set())
    if new_status not in allowed:
        raise ValueError(f"transición inválida: {order['status']} → {new_status}")
    stamp = {"deposit_paid": "paid_at", "completed": "balance_paid_at", "delivered": "delivered_at"}.get(new_status)
    if stamp:
        db.execute(f"UPDATE orders SET status=?, {stamp}=datetime('now') WHERE id=?",
                   (new_status, order_id))
    else:
        db.execute("UPDATE orders SET status=? WHERE id=?", (new_status, order_id))
    db.activity("ORDERS", f"Pedido #{order['public_id']} {order['status']} → {new_status} {note}")
    return db.query_one("SELECT * FROM orders WHERE id=?", (order_id,))


def deposit_amount(order):
    return round(float(order["amount_usd"]) * float(order["deposit_pct"]), 2)


def balance_amount(order):
    return round(float(order["amount_usd"]) - deposit_amount(order), 2)


def create_balance_request(config, db, order):
    """Segundo cobro: el saldo contra entrega, con la misma lógica del anticipo."""
    from . import payments as _p
    from .rates import get_rates
    amount = balance_amount(order)
    desc = f"Saldo — {order['title']} ({order['public_id']})"
    if _p.provider_enabled(config, "paypal"):
        try:
            po = _p.paypal_create_order(config, amount, desc,
                                        reference_id=f"{order['public_id']}-balance",
                                        custom_id=f"{order['public_id']}:balance",
                                        kind="balance")
            db.execute("UPDATE orders SET balance_ref=? WHERE id=?", (po.get("id"), order["id"]))
            return {"provider": "paypal", "reference": po.get("id"),
                    "url": _p.paypal_approve_url(po),
                    "instructions": ("Orden PayPal creada. El cliente abre el link de aprobación; "
                                     "WORKER captura el pago en el próximo ciclo (sondeo local).")}
        except Exception as e:
            return {"provider": None, "instructions": f"PayPal falló: {e}"}
    if _p.provider_enabled(config, "stripe"):
        session = _p.stripe_create_checkout_session(
            config, amount, desc, client_reference_id=order["public_id"],
            success_url=f"https://worker.local/pago-ok/{order['public_id']}", kind="balance")
        db.execute("UPDATE orders SET balance_ref=? WHERE id=?", (session.get("id"), order["id"]))
        return {"provider": "stripe", "reference": session.get("id"), "url": session.get("url")}
    if _p.provider_enabled(config, "mercadopago"):
        rates = get_rates()
        amount_brl = round(amount * rates["BRL"], 2)
        pix = _p.mercadopago_create_pix(config, amount_brl, desc,
                                        payer_email=order.get("client_email") or None,
                                        external_reference=f"{order['public_id']}:balance")
        db.execute("UPDATE orders SET balance_ref=? WHERE id=?", (str(pix.get("id")), order["id"]))
        return {"provider": "mercadopago", "reference": str(pix.get("id"))}
    return {"provider": None,
            "instructions": "Ningún proveedor habilitado; el saldo queda a cobrar fuera del sistema."}


def create_deposit_request(config, db, order):
    """Crea link de pago/Pix de anticipo según proveedor habilitado.

    Devuelve dict(provider, reference, instructions). Si no hay proveedor
    configurado, devuelve instructions honestos: NO se inventa un pago.
    """
    amount = deposit_amount(order)
    desc = f"Anticipo {int(order['deposit_pct']*100)}% — {order['title']} ({order['public_id']})"
    if payments.provider_enabled(config, "paypal"):
        try:
            po = payments.paypal_create_order(config, amount, desc,
                                              reference_id=f"{order['public_id']}-deposit",
                                              custom_id=f"{order['public_id']}:deposit",
                                              kind="deposit")
            db.execute("UPDATE orders SET deposit_ref=? WHERE id=?", (po.get("id"), order["id"]))
            return {"provider": "paypal", "reference": po.get("id"),
                    "url": payments.paypal_approve_url(po),
                    "instructions": ("Orden PayPal creada. Enviá el link de aprobación al cliente; "
                                     "WORKER captura automáticamente en el próximo ciclo (sondeo local). "
                                     + ("MODO SANDBOX." if payments.paypal_is_sandbox(config) else "MODO PRODUCCIÓN."))}
        except Exception as e:
            return {"provider": None, "instructions": f"PayPal falló: {e}"}
    if payments.provider_enabled(config, "stripe"):
        session = payments.stripe_create_checkout_session(
            config, amount, desc, client_reference_id=order["public_id"],
            success_url=f"https://worker.local/pago-ok/{order['public_id']}", kind="deposit")
        db.execute("UPDATE orders SET deposit_ref=? WHERE id=?", (session.get("id"), order["id"]))
        return {"provider": "stripe", "reference": session.get("id"),
                "instructions": f"Checkout de Stripe (sandbox si sk_test): {session.get('url')}",
                "url": session.get("url")}
    if payments.provider_enabled(config, "mercadopago"):
        from .rates import get_rates
        rates = get_rates()
        amount_brl = round(amount * rates["BRL"], 2)
        pix = payments.mercadopago_create_pix(config, amount_brl, desc,
                                              payer_email=order.get("client_email") or None,
                                              external_reference=f"{order['public_id']}:deposit")
        db.execute("UPDATE orders SET deposit_ref=? WHERE id=?", (str(pix.get("id")), order["id"]))
        return {"provider": "mercadopago", "reference": str(pix.get("id")),
                "instructions": "Pix generado (sandbox si usás token de prueba).",
                "qr": (pix.get("point_of_interaction") or {}).get("transaction_data", {}).get("qr_code", "")}
    return {"provider": None,
            "instructions": ("Ningún proveedor de cobro habilitado todavía. "
                             "Configurá PayPal (principal) o Stripe / Mercado Pago con scripts/pagos.command. "
                             "El pedido queda pending_payment y NO entra en producción.")}


def handle_payment_confirmed(db, order_public_id, external_id, kind):
    """Webhook verificado → activa el circuito según el tipo de pago (deposit|balance)."""
    order = db.query_one("SELECT * FROM orders WHERE public_id=?", (order_public_id,))
    if not order:
        return {"ok": False, "detail": "pedido desconocido"}
    if kind == "deposit" and order["status"] == "pending_payment":
        transition(db, order["id"], "deposit_paid", note=f"anticipo {external_id}")
        db.execute("UPDATE orders SET deposit_external_id=? WHERE id=?", (external_id, order["id"]))
        transition(db, order["id"], "in_production", note="producción activada tras anticipo")
        return {"ok": True, "next": "in_production"}
    if kind == "balance" and order["status"] == "awaiting_balance":
        transition(db, order["id"], "completed", note=f"saldo {external_id}")
        db.execute("UPDATE orders SET balance_external_id=? WHERE id=?", (external_id, order["id"]))
        return {"ok": True, "next": "completed"}
    return {"ok": False, "detail": f"estado {order['status']} no espera pago {kind}"}


def reconciliation(db):
    """Conciliación: pedidos cobrados vs libro mayor."""
    orders = db.query("SELECT * FROM orders")
    ledger = db.query("SELECT * FROM ledger WHERE kind='income'")
    ledger_total = sum(float(l["amount_usd"]) for l in ledger)
    paid_orders = [o for o in orders if o["status"] in ("deposit_paid", "in_production",
                                                        "awaiting_balance", "completed", "delivered")]
    paid_total = sum(float(o["amount_usd"]) * float(o["deposit_pct"]) for o in paid_orders)
    completed = [o for o in orders if o["status"] in ("completed", "delivered")]
    completed_total = sum(float(o["amount_usd"]) for o in completed)
    return {
        "ledger_income_usd": round(ledger_total, 2),
        "orders_total": len(orders),
        "orders_paid_deposits_usd": round(paid_total, 2),
        "orders_completed_usd": round(completed_total, 2),
        "ledger_vs_orders": round(ledger_total - completed_total, 2),
        "discrepancy_note": ("Diferencia positiva = libro mayor > pedidos completados (cobros directos "
                             "fuera del portal). Diferencia negativa = revisar.")
        if ledger_total != completed_total else "Cuadrado",
    }
