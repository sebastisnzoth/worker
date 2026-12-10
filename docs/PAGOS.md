# Cobros reales en WORKER

## Proveedores soportados

| Proveedor | Uso | Modo por defecto |
|---|---|---|
| **PayPal** | **Principal internacional** — checkout con aprobación + captura automática por sondeo local | sandbox, deshabilitado; producción solo con `production_approved=true` |
| **Mercado Pago (Pix)** | Brasil — cobros en BRL | sandbox, deshabilitado |
| **Stripe** | Internacional — tarjetas, USD | sandbox, deshabilitado |
| **PayPal** | Alternativa internacional | sandbox, deshabilitado |
| Comisiones de plataforma | Workana/Upwork/etc. retienen su % | se registran como `fee` |

Sin credenciales configuradas, todos están **deshabilitados**: no se puede
cobrar ni simular cobros, y el portal lo dice honestamente en vez de inventar un link.

## PayPal (principal): anticipo → captura → conciliación

1. `create_deposit_request` / `create_balance_request` usan PayPal si está habilitado
   (si no, Stripe/MP). Crea la orden con `custom_id = W-ID:deposit|balance`.
2. El cliente abre el link de aprobación (`paypal_approve_url`) y aprueba en PayPal.
3. Cada ciclo, `payment_poller.poll_once` consulta la orden; si está `APPROVED` la **captura**
   (solo cobro — no existe ninguna función de retiro/transferencia) y registra el ledger
   como `poll-paypal-<capture_id>` con la comisión real de PayPal. Si ya estaba `COMPLETED`,
   la concilia sin duplicar.
4. La captura conciliada avanza el pedido automáticamente (`deposit_paid→in_production` /
   `awaiting_balance→completed`), igual que con webhooks pero sin endpoint público.
5. **Producción real**: `payments.paypal.sandbox=false` + `payments.paypal.production_approved=true`
   SOLO cuando el dueño verificó la captura en sandbox. Sin eso, todo cobro falla cerrado.

## El circuito completo (portal → entrega)

1. El cliente entra a **`/portal`** (catálogo público: pack SEO, descripciones,
   secuencia de emails, CSV cleanup, chatbot FAQ…). Elige servicio y deja datos.
2. WORKER crea el pedido (`orders`) en estado `pending_payment` con
   **anticipo 50 %** (`deposit_pct`) y `W-XXXXXXXX` como referencia pública.
3. Si Stripe está habilitado, se crea un **Checkout Session** con
   `client_reference_id = W-…` y metadata `kind=deposit`. Si Mercado Pago,
   un **Pix** con `external_reference = W-…:deposit`. Si no hay proveedor:
   instrucciones honestas y el pedido NO entra en producción.
4. El webhook verificado confirma el pago → el pedido avanza
   `pending_payment → deposit_paid → in_production` automáticamente.
   El cobro queda en el ledger con `verified=1` y flag `sandbox` según el modo.
5. Entregable subido → pedido pasa a `awaiting_balance` y WORKER genera la
   **solicitud de saldo** (`create_balance_request`, misma lógica de Stripe/MP,
   `client_reference_id = W-…`, metadata `kind=balance` / `external_reference = W-…:balance`).
6. Webhook de saldo verificado → pedido `completed`.
7. **DELIVERY** entrega de forma efectiva: valida que el archivo existe y no
   está vacío, genera un **link privado `/deliver/<token>`** (descarga solo
   para ese archivo) o envía por el método configurado, registra en `deliveries`
   y marca el pedido `delivered`.
8. **Reconciliación permanente**: `GET /api/state` expone `reconciliation`
   (pedidos vs ledger). El progreso hacia la meta USD 2.000 usa SOLO dinero
   `verified=1` y no-sandbox.

## Cómo se cobra un trabajo (flujo original, sin portal)

1. Cliente acepta la propuesta → en el panel marcás **“Cliente aceptó”** →
   WORKER crea `contracts` + `clients` automáticamente.
2. Cobrás con el link/Pix generado en `scripts/pagos.command`, o con el circuito del portal.
3. El proveedor avisa a tu webhook (`/webhooks/mercadopago` o `/webhooks/stripe`).
4. WORKER **verifica la firma** → descarta duplicados por `event_id` → **verifica el pago
   contra la API del proveedor** → recién entonces registra el ingreso como `verified=1`.
5. Las comisiones del proveedor se registran aparte (`kind='fee'`).

## Garantías

- **Sin retiros ni transferencias**: no existen esas funciones en el código.
- **Webhooks autenticados**: Stripe (`Stripe-Signature`, HMAC-SHA256, tolerancia 5 min);
  Mercado Pago (`x-signature`, manifest `id;request-id;ts`); duplicados descartados
  por `webhook_events.event_id UNIQUE`.
- **Cobros no duplicados**: `ledger.external_id UNIQUE`.
- **Anticipo/saldo idempotentes**: el webhook solo activa la transición válida
  (`deposit` solo desde `pending_payment`; `balance` solo desde `awaiting_balance`);
  un segundo webhook del mismo tipo no duplica nada.
- **Un pedido solo avanza con dinero real (o sandbox explícito) confirmado.**
- **Comisiones separadas** del ingreso bruto.
- **Libro mayor en USD/BRL/ARS** con cotización y fuente fechadas (Frankfurter/ECB).
- Los ingresos de prueba llevan `verified=0` (o `sandbox=1`) y **no cuentan** en el progreso.
- **Manual**: `POST /api/order/<id>/confirm-payment` existe para registrar un cobro
  que ya recibiste fuera del sistema — con flag `sandbox` si es de prueba; queda
  identificado como manual en `platform`.

## Configurar sandbox (pasos)

### Stripe
1. https://dashboard.stripe.com/test/apikeys → copiá `sk_test_...`
2. `Developers → Webhooks → Add endpoint` → URL `https://<tu-host>/webhooks/stripe`
   → evento `checkout.session.completed` → copiá `whsec_...`
3. Ejecutá `scripts/pagos.command` → opción Stripe → pegá ambas claves.
4. Probá con tarjeta de prueba (4242 4242 4242 4242). El Checkout se crea con
   `client_reference_id` del pedido, así el webhook sabe qué pedido activar.

### Mercado Pago (Pix)
1. https://www.mercadopago.com.br/developers → Tus integraciones → credenciales de PRUEBA.
2. Webhook → URL `https://<tu-host>/webhooks/mercadopago` → eventos de pago.
3. `scripts/pagos.command` → Mercado Pago.

### PayPal
1. https://developer.paypal.com → Apps & Credentials (sandbox) → Client ID/Secret.
2. `scripts/pagos.command` → PayPal.

## Verificar un cobro

```bash
python3 -m worker.cli status          # progreso y verificados
sqlite3 data/runtime.db "select public_id,status,amount_usd from orders order by id desc limit 5"
```
(En el panel: sección **Pedidos del portal** + **Conciliación**.)

## Lo que WORKER nunca hace
- Retirar, mover o transferir fondos.
- Marcar un ingreso como verificado solo porque llegó un webhook sin firma válida.
- Contar dinero de prueba como ingreso real hacia la meta.
- Confirmar un pago que el proveedor no reportó.
