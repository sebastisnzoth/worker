# Cobros reales en WORKER

## Proveedores soportados

| Proveedor | Uso | Modo por defecto |
|---|---|---|
| **Mercado Pago (Pix)** | Brasil — cobros en BRL | sandbox, deshabilitado |
| **Stripe** | Internacional — tarjetas, USD | sandbox, deshabilitado |
| **PayPal** | Alternativa internacional | sandbox, deshabilitado |
| Comisiones de plataforma | Workana/Upwork/etc. retienen su % | se registran como `fee` |

Sin credenciales configuradas, todos están **deshabilitados**: no se puede
cobrar ni simular cobros.

## Cómo se cobra un trabajo (flujo real)

1. Cliente acepta la propuesta → en el panel marcás **“Cliente aceptó”** →
   WORKER crea `contracts` + `clients` automáticamente.
2. Cobrás por Mercado Pago (link Pix desde `scripts/pagos.command` o tu cuenta
   de la plataforma) o Stripe Checkout (`stripe_create_payment_link`).
3. El proveedor avisa a tu webhook (`/webhooks/mercadopago` o `/webhooks/stripe`).
4. WORKER **verifica la firma** del webhook → descarta duplicados por
   `event_id` → **verifica el pago contra la API del proveedor** → recién
   entonces registra el ingreso en el libro mayor como `verified=1`.
5. Las comisiones del proveedor se registran aparte (`kind='fee'`).

## Garantías

- **Sin retiros ni transferencias**: no existen esas funciones en el código.
- **Webhooks autenticados**: Stripe (`Stripe-Signature`, HMAC-SHA256,
  tolerancia 5 min); Mercado Pago (`x-signature`, manifest
  `id;request-id;ts`, HMAC-SHA256); eventos duplicados descartados por
  `webhook_events.event_id UNIQUE`.
- **Cobros no duplicados**: `ledger.external_id UNIQUE`.
- **Comisiones separadas** del ingreso bruto.
- **Libro mayor en USD/BRL/ARS** con cotización y fuente fechadas
  (Frankfurter/ECB; `verified` indica si la cotización llegó por red).
- Los ingresos de prueba llevan `verified=0` y **no cuentan** en el progreso
  de la meta hasta que los verifiques.

## Configurar sandbox (pasos)

### Stripe
1. https://dashboard.stripe.com/test/apikeys → copiá `sk_test_...`
2. `Developers → Webhooks → Add endpoint` → URL `https://<tu-host>/webhooks/stripe`
   → evento `checkout.session.completed` → copiá `whsec_...`
3. Ejecutá `scripts/pagos.command` → opción Stripe → pegá ambas claves.
4. Probá con una tarjeta de prueba (4242 4242 4242 4242).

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
sqlite3 data/runtime.db "select * from ledger order by id desc limit 5"
```

## Lo que WORKER nunca hace
- Retirar, mover o transferir fondos.
- Marcar un ingreso como verificado solo porque llegó un webhook sin firma válida.
- Contar dinero de prueba como ingreso real.
