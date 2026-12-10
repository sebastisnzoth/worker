"""Sondeo local de pagos (Stripe / Mercado Pago) — sin webhook público.

En la Mac del usuario no hay endpoint HTTPS público, así que en vez de esperar
webhooks, WORKER CONSULTA la API del proveedor cada ciclo para los pedidos que
siguen pendientes de pago (deposit_ref / balance_ref guardados al crear la
solicitud). Idempotente: transaction/session ya confirmadas no duplican.
"""
import json

from . import payments
from .orders import handle_payment_confirmed


def _stripe_session(config, session_id):
    cfg = ((config or {}).get("payments") or {}).get("stripe") or {}
    if not cfg.get("secret_key"):
        return None, "Stripe sin secret_key"
    status, data = payments._http_json(
        f"https://api.stripe.com/v1/checkout/sessions/{session_id}",
        headers={"Authorization": f"Bearer {cfg['secret_key']}"})
    if status != 200:
        return None, f"Stripe HTTP {status}"
    return data, None


def _mp_payment(config, payment_id):
    cfg = ((config or {}).get("payments") or {}).get("mercadopago") or {}
    if not cfg.get("access_token"):
        return None, "Mercado Pago sin access_token"
    status, data = payments._http_json(
        f"https://api.mercadopago.com/v1/payments/{payment_id}",
        headers={"Authorization": f"Bearer {cfg['access_token']}"})
    if status != 200:
        return None, f"Mercado Pago HTTP {status}"
    return data, None


def poll_once(config, db):
    """Revisa pedidos pendientes de pago y confirma los que ya pagaron."""
    actions = []
    stripe_sandbox = payments.stripe_is_sandbox(config)
    mp_sandbox = payments.mercadopago_is_sandbox(config)
    pending = db.query(
        "SELECT id, public_id, status, deposit_ref, balance_ref, service_key, amount_usd "
        "FROM orders WHERE status IN ('pending_payment','awaiting_balance') "
        "AND (COALESCE(deposit_ref,'') != '' OR COALESCE(balance_ref,'') != '')")
    for order in pending:
        kind = "deposit" if order["status"] == "pending_payment" else "balance"
        ref = order["deposit_ref"] if kind == "deposit" else order["balance_ref"]
        if not ref:
            continue
        try:
            # Intentar Stripe si el ref parece una Checkout Session, si no MP.
            if str(ref).startswith("cs_"):
                session, err = _stripe_session(config, ref)
                if err:
                    db.activity("FINANCE", f"Sondeo Stripe falló para {order['public_id']}: {err}", "warn")
                    continue
                paid = (session.get("payment_status") == "paid")
                amount_usd = (session.get("amount_total") or 0) / 100.0
                ext = f"poll-stripe-{session.get('id')}"
                sandbox = stripe_sandbox or str(session.get("livemode") is False).lower() == "true"
                metadata = session.get("metadata") or {}
                if metadata.get("kind") and metadata["kind"] != kind:
                    continue  # la sesión es del otro cobro; no mezclar
                if paid:
                    _confirm(db, order, amount_usd, ext, kind, "stripe", sandbox, ref,
                             fee=None, actions=actions)
            else:
                payment, err = _mp_payment(config, ref)
                if err:
                    db.activity("FINANCE", f"Sondeo MP falló para {order['public_id']}: {err}", "warn")
                    continue
                approved = payment.get("status") == "approved"
                amount_usd = None
                try:
                    from .rates import get_rates
                    rates = get_rates()
                    amount_brl = float(payment.get("transaction_amount") or 0)
                    amount_usd = round(amount_brl / rates["BRL"], 2)
                except Exception:
                    amount_usd = None
                net = (payment.get("transaction_details") or {}).get("net_received_amount")
                fee_usd = None
                if net is not None and amount_usd:
                    try:
                        from .rates import get_rates as _gr
                        rates = _gr()
                        fee_usd = round(amount_usd - float(net) / rates["BRL"], 2)
                    except Exception:
                        fee_usd = None
                meta_kind = None
                ext_ref = str(payment.get("external_reference") or "")
                if ":" in ext_ref:
                    meta_kind = ext_ref.split(":")[-1]
                if approved and (meta_kind in (None, kind)):
                    _confirm(db, order, amount_usd or float(order["amount_usd"]) * (0.5 if kind == "deposit" else 0.5),
                             f"poll-mp-{payment.get('id')}", kind, "mercadopago", mp_sandbox, ref,
                             fee=fee_usd, actions=actions)
        except Exception as e:
            db.activity("FINANCE", f"Sondeo de pago falló para {order['public_id']}: {e}", "error")
    return {"polled": len(pending), "actions": actions}


def _confirm(db, order, amount_usd, external_id, kind, provider, sandbox, ref, fee, actions):
    existing = db.query_one("SELECT id FROM ledger WHERE external_id=?", (external_id,))
    if existing:
        return
    from .payments import record_income
    record_income(db, provider, external_id, round(amount_usd, 2),
                  fee_usd=round(fee, 2) if fee else 0.0,
                  platform=provider,
                  description=f"{'Anticipo' if kind == 'deposit' else 'Saldo'} pedido {order['public_id']} (sondeo local)",
                  verified=True, sandbox=bool(sandbox))
    out = handle_payment_confirmed(db, order["public_id"], external_id, kind)
    db.activity("FINANCE", f"Pago {'verificado' if out.get('ok') else 'detectado'} por sondeo local: "
                           f"{order['public_id']} {kind} USD {amount_usd:.2f} (sandbox={bool(sandbox)})",
                           "success" if out.get("ok") else "warn")
    actions.append({"order": order["public_id"], "kind": kind, "amount_usd": round(amount_usd, 2),
                    "provider": provider, "sandbox": bool(sandbox), "advanced": out.get("ok", False)})
