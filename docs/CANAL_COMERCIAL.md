# Canal comercial WORKERIA — cómo funciona y qué no hace

## Cuenta y alcance

- Cuenta comercial: **sebastianzoth@gmail.com** (Gmail personal del dueño).
- WORKERIA opera **únicamente dentro de la etiqueta IMAP `WORKERIA`**. Tu bandeja
  de entrada, tus carpetas y tu correo personal **nunca se leen, modifican ni borran**.
- Los mensajes de WORKERIA llevan el header `X-WORKERIA: 1` y su Message-ID
  (`<wkr-…@worker.local>`) se guarda en `outreach_log.message_id`.
- Todo mensaje enviado se **copia a la etiqueta `WORKERIA`** (best-effort), así las
  respuestas quedan en ese mismo hilo para el sondeo.

## Conexión (una sola vez, en tu Mac)

```bash
bash scripts/conectar-gmail.command
```

1. Activá 2FA en tu cuenta de Google y creá una **contraseña de aplicación**
   (myaccount.google.com/apppasswords) → app "Correo", dispositivo "Mac".
2. El script pide el email y la contraseña de aplicación (entrada oculta).
3. Verifica **IMAP (993)** y **SMTP (465)**, crea/confirma la etiqueta `WORKERIA`
   y guarda en `config.local.json` (gitignored, solo en tu Mac):
   `email.enabled=true · daily_cap=10 · auto_send=false · label/scan_label="WORKERIA"`.
4. `scripts/gmail.command` sigue existiendo como alias retrocompatible.

Revocar el acceso: borrá `email` en `config.local.json` y revocá la contraseña
de aplicación en tu cuenta de Google.

## Límites duros (no configurables en 1.2.2)

- **Máximo 10 contactos comerciales por día** (tope compartido por todo el canal;
  `daily_cap` en config.local.json puede bajarlo, nunca subirlo sin editar código).
- **Sin duplicados**: no se recontacta un email en 30 días (`outreach_log`).
- **Supresiones**: cualquier baja/unsubscribe queda en `suppressions` y frena futuros envíos.
- **Pie de baja** en cada mensaje saliente (ver `emailer.send_email`).
- `auto_send=false` por defecto: **nada sale sin que lo apruebes** (panel / CLI).
- PROHIBIDO inventar emails: solo se contacta direcciones publicadas por OSM
  (`contact:email` / `email`) o dadas por vos.

## Flujo completo

1. **Captación (HUNTER)** — `search_once` guarda leads OSM con email público
   (`leads.email`). `python3 agent.py captacion --check` lista quiénes serían
   contactados; `python3 agent.py captacion` lanza el outreach 1:1 (o corre solo
   en cada ciclo del motor).
2. **Propuesta** — SALES redacta (IA o plantilla marcada) en estado `pending_approval`.
   Aprobás en el panel o con `python3 agent.py enviar-propuesta <id> <email>`.
   Al aprobar con email indicado, WORKER envía y registra `external_id=Message-ID`.
3. **Respuesta del cliente** — WORKER sondea SOLO la etiqueta `WORKERIA`
   (`check_replies`). Cada respuesta se vincula por Message-ID/In-Reply-To y se
   clasifica (aceptación / pregunta / negociación / baja). Nada fuera de la
   etiqueta se ve.
4. **Aceptación detectada** — se crea el pedido `pending_payment` con el monto
   real del catálogo y una negociación `accept_detected / pending_approval`
   (con `client_email`). Al aprobarla en el panel (`/api/negotiation/<id>/approve`):
   WORKER genera la **solicitud de anticipo PayPal** (50%, sandbox hasta que
   verifiques captura + `payments.paypal.production_approved=true`) y **la envía
   por email al cliente** con evidencia en `activity`.
5. **Pago** — sondeo local de PayPal confirma la captura → ledger (verificado)
   → pedido avanza a producción. Saldo contra entrega igual.
6. **Producción y entrega** — workspaces aislados + QA + entrega por link
   privado `/deliver/<token>` o por email (`DELIVERY`, `campaign="delivery"`).
7. **Postventa** — seguimientos persistentes (`followups`) con los mismos topes.

## Limitaciones conocidas y honestas

- **Nada de esto está probado end-to-end con tráfico real**: requiere tu app
  password, tu Mac, tu red y (para cobrar) tu verificación PayPal sandbox.
- **USD 0 cobrados hasta la fecha.** Ningún hito comercial está garantizado.
- El sondeo de respuestas depende de que Google entregue los mails del hilo
  a la etiqueta `WORKERIA` (lo hace al responder correos enviados desde esa
  cuenta cuando el mensaje original fue copiado a la etiqueta).
- El enlace de anticipo requiere PayPal habilitado (sandbox hoy) o Stripe /
  Mercado Pago configurados en `scripts/pagos.command`; sin proveedor, el
  pedido queda `pending_payment` y no entra en producción (honesto).
- OSM rara vez publica emails: el volumen de captación 1:1 será bajo. Es el
  precio de no inventar datos ni scrapear información personal.
