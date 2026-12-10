# Changelog

## [1.2.3] — 2026-12-10

Postulación REAL en plataformas: evidencia externa obligatoria, funnel comercial honesto en el panel.

### Corregido (crítico)
- **Header oficial Freelancer**: `Freelancer-OAuth-V1: <token>` (verificado contra el SDK oficial `freelancer/freelancer-sdk-python`). Antes iba `Authorization: Bearer` → 401 siempre.
- **Body de la puja completo**: `project_id, bidder_id (resuelto vía /users/0.1/self), amount, period, milestone_percentage, description (≤1500)`. Antes faltaba `bidder_id` (requerido por la API).
- **Entorno configurable**: `platforms.freelancer.sandbox=true` (default en config.json) → `freelancer-sandbox.com`; `false` → producción. El panel y ACTIVAR muestran el entorno y el `bidding.live`.
- **Fallo ambiguo → `uncertain`**: timeout/5xx ya no marca `failed`; la propuesta queda ambigua con aviso "revisá Freelancer, NO reintentar" (nunca reintento ciego).
- **activate.py**: el chequeo de Freelancer leía una clave inexistente (`oauth_token`) — ahora usa el mismo `_token()` que el conector y reporta entorno/modo/cupo/propuestas aprobadas sin enviar.

### Añadido
- **`worker/funnel.py`**: conteos reales del embudo desde SQLite — proyectos encontrados, postulaciones enviadas (**solo con `external_id`**), propuestas email (Message-ID), contactados, respuestas WORKERIA, aceptaciones, contratos, trabajos completados, entregas, cobrado real verificado vs sandbox vs pendiente. `evidence()` lista bid ids/message-ids; `blockers()` reporta frenos por canal. CLI `python3 agent.py funnel`; expuesto en `/api/state` como `funnel`, `funnel_evidence`, `funnel_blockers`.
- **Panel**: sección **FUNNEL COMERCIAL REAL** (9 tiles + pendientes/ambiguas + bloqueos por canal + evidencia externa visible). El botón de envío manual quedó etiquetado "Marcar enviada (sin evidencia)" — no cuenta como postulación en el funnel.
- **Aprobación en panel = autorización para postular a Freelancer**: `POST /api/proposal/<id>/approve` con fuente freelancer ejecuta la puja y actualiza ESA propuesta (`proposal_id`), guardando `external_id` (bid id) + `bid_meta` (sandbox, project_id, monto). Sin `live`, sin token o en sandbox, queda aprobada-y-no-enviada con bloqueo explícito en el panel.
- **Engine**: sidebar de postulaciones en cada ciclo (live?, pujas hoy, aprobadas sin enviar, bloqueos, aviso CEO si hay backlog). **CEO reporta los bloqueos del canal en cada ciclo** — sin agentes ni dashboards nuevos.
- **`agent.py bid --proposal-id <id>`**: postula actualizando la propuesta aprobada (sin duplicar filas).
- **Docs**: `docs/POSTULACIONES.md` — Freelancer/Upwork/PeoplePerHour/Guru/Workana/job boards/Fiverr: cuenta, permisos, credenciales, envío, respuestas, contratos, entrega, cobro y veredicto de viabilidad, con fuentes. Estado honesto al pie.

### Honestidad
- 79/79 tests con HTTP mockeado; **la primera puja real (sandbox) requiere tu token** — en el entorno de desarrollo no hay red saliente a freelancer.com.
- Upwork NO tiene API de propuestas y exige ≥ USD 25k + 90% JSS para credenciales API; PeoplePerHour/Guru sin API oficial; Workana sin vía permitida; **no se integraron vías grises ni de pago** (USD 0, sin evadir ToS). Postulación manual asistida por WORKER en todas ellas.
- Freelancer lista "Automatic Bidders" como integración prohibida: WORKER jamás postula sin tu aprobación explícita, cupo diario bajo y sandbox por defecto. Riesgo ToS residual asumido por el dueño.
- **USD 0 cobrados; 0 contratos conseguidos** hasta que una respuesta real lo pruebe. El funnel lo muestra tal cual.

## [1.2.2] — 2026-12-10

Canal comercial WORKERIA end-to-end: envío, respuesta vinculada, negociación, anticipo PayPal por email y entrega — siempre dentro de la etiqueta IMAP `WORKERIA`; tu correo personal jamás se abre.

### Añadido
- **`scripts/conectar-gmail.command`**: configura el correo comercial (p. ej. sebastianzoth@gmail.com) verificando IMAP+SMTP antes de guardar; crea/confirma la etiqueta IMAP `WORKERIA`; entrada de contraseña de aplicación **oculta**; guarda en `config.local.json` (gitignored) con `auto_send=false` y `daily_cap=10`. `scripts/gmail.command` queda como alias retrocompatible.
- **Etiquetado obligatorio del canal**: cada mensaje saliente lleva `X-WORKERIA: 1` y Message-ID `<wkr-…@worker.local>` persistido en `outreach_log.message_id`; copia best-effort a la etiqueta `WORKERIA`. `check_replies` ahora abre **solo** la etiqueta `WORKERIA` (la crea si falta y sale limpio); jamás abre INBOX.
- **Captación 1:1 de leads con email real (OSM)**: `search/osm.py` captura `contact:email`/`email` SOLO cuando OSM los publica (nunca inventados, validados por regex) en `leads.email`; `leads_outreach.py` contacta con mensaje personalizado por `digital_need`, dedup 30 días, respeta supresiones y tope diario, marca `leads.status='contacted'`. Corre en cada ciclo del motor y por CLI (`agent.py captacion [--check]`).
- **Envío de propuestas aprobadas**: `proposals.send_approved` + CLI `agent.py enviar-propuesta <id> <email>` + panel: al aprobar una propuesta con `email` indicado, se envía y se registra `proposals.external_id = Message-ID` con evidencia en `activity`.
- **Aprobación de negociación ahora ejecuta**: `POST /api/negotiation/<id>/approve` — si la negociación tiene pedido asociado (aceptación detectada), WORKER genera la solicitud de **anticipo PayPal 50%** (`create_deposit_request`) y **la envía por email al cliente** con el link; si no, envía el borrador aprobado. Sin mostrar el cuerpo sin aprobación.
- **CLI**: `captacion`, `enviar-propuesta`. Migración idempotente: `negotiations.client_email`, `leads.email`, `outreach_log.message_id`.
- **Límites duros del canal**: máx. 10 contactos comerciales/día (tope compartido), sin duplicados (30 días), supresiones, pie de baja, `auto_send=false` por defecto — cada envío requiere tu aprobación hasta que autorices lo contrario.
- **Docs**: `docs/CANAL_COMERCIAL.md` (alcance, conexión, límites, flujo completo, honestidad). Tests: `tests/test_v122.py` (7 casos: etiqueta/INBOX jamás abierta, Message-ID+label, captación con dedup, evidencia de envío, registro de `client_email`).

### Honestidad
- Requiere `scripts/conectar-gmail.command` en tu Mac + tu app password de Google; hasta entonces todo es dry-run y nada se envía.
- OSM rara vez publica emails: la captación real será baja — es el precio de no inventar datos.
- USD 0 cobrados; la solicitud de anticipo va con PayPal sandbox hasta tu verificación + `production_approved=true`.
- Catalina real, 2FA/app password y comportamiento de etiqueta en Gmail en vivo siguen sin probar end-to-end.

## [1.2.1] — 2026-12-10

Activación comercial definitiva sobre v1.2.0 (todo sigue local en tu Mac; sin Supabase).

### Añadido
- **PayPal como proveedor principal de cobros internacionales**: `paypal_create_order` (con `custom_id = W-ID:deposit|balance`, `reference_id`, `invoice_id`), `paypal_get_order`, `paypal_capture_order`, `paypal_capture_details` (monto/comisión/neto), `paypal_approve_url`. Producción LIVE bloqueada hasta `payments.paypal.production_approved=true` (el dueño autoriza tras verificar captura en sandbox).
- **Captura + conciliación automática por sondeo local** (`payment_poller`): órdenes APPROVED se capturan (solo cobro — nunca retiros/transferencias), ledger idempotente (`poll-paypal-<capture_id>`) con fee de PayPal, transición de pedido `pending_payment→in_production` / `awaiting_balance→completed`. Stripe/MP siguen soportados.
- **ACTIVAR OPERACIÓN COMERCIAL**: botón en el panel (`/api/activate` GET=verificación, POST=ejecuta el circuito: ciclo completo + sondeo de pagos + seguimientos) y CLI `python3 agent.py activate [--check]`; bloquea si falta proveedor/modo/emergencia, informa avisos (email dry-run, IA) y arranca el motor solo sin bloqueos.
- **Seguimiento comercial persistente** (`followup.py` + tabla `followups`): máx. 2 intentos, responde/baja detiene cadencia, dedup por (email, campaña), respeta daily_cap y supresiones, `dry_run` no consume intentos, se agenda tras cada envío real y se detiene con respuestas. Se procesa en cada ciclo (modo pausado no envía).
- **Selección por IA** (`selection.ai_filter_new` / `ai_verify_executability`): veto de proyectos no ejecutables end-to-end; determinista rule-based como base; fail-open controlado (error del modelo ⇒ se conserva la decisión rule-based).
- **`scripts/gmail.command`**: configura el Gmail comercial (contraseña de aplicación) verificando IMAP+SMTP antes de guardar; credenciales solo en `config.local.json` (gitignored), `auto_send=false` por defecto.
- **`scripts/actualizar.command`**: soporte real para instalaciones desde ZIP (sin .git): descarga snapshot del branch (codeload), copia código preservando `data/`, `config.local.json`, `.env`, respalda en `data/backups/` y corre verificación/tests tras actualizar. `WORKER_BRANCH`/`WORKER_REPO`/`WORKER_HOME` configurables.
- Panel: tarjeta ACTIVATE + estado de pagos (`/api/state.payments`) y `followups_pending`.

### Honestidad
- PayPal en sandbox hasta que el dueño verifique captura y autorice producción; 65/65 tests con HTTP mockeado; nada se cobra sin verificación del proveedor.
- Portal público sigue detrás de Vercel Authentication (plan Hobby): desactivar Deployment Protection o agregar dominio propio (acción del dueño).
- **USD 0 cobrados** hasta que existan pagos verificados. Catalina real sigue siendo responsabilidad de verificación del dueño.

## [1.2.0] — 2026-12-10

Fase 3: circuito comercial completo sobre la base local (WORKER corre en tu Mac; **sin Supabase ni bases externas**).

### Añadido
- **Selección inteligente** (`selection.py`): descarta trabajos presenciales; solo proyectos digitales ejecutables (web, código, automation, traducciones, copy, datos, documentos, investigación comercial) con chequeo de presupuesto, capacidad técnica, capacidad/plazo, rentabilidad y razón de descarte persistida (`filtered_reason`).
- **Modos operativos** (`modes.py`): Supervisado (default) · Autónomo bajo políticas autorizadas · Pausado. Contratos, gastos y operaciones fuera de política siempre requieren humano; presupuesto máximo sigue en USD 0.
- **Postulación real con autorización** (`bidding.py`): Freelancer vía API oficial (dry-run por defecto, tope diario, sin auto-retry, sin costo por postular). Upwork requiere OAuth aprobado por ellos; Workana no tiene API pública — no se postula hasta tener mecanismo permitido. Ninguna propuesta se envía sin `auto_send_proposals` + tu aprobación.
- **Negociación por correo**: `emailer.py` clasifica respuestas entrantes (`intent.py`, ES/PT/EN), detecta aceptación y crea pedido con precios de catálogo; `negotiator._policy_for` mapea mensaje→servicio (piso `min_price_usd`, sin superar `max_discount_pct`); respuestas bajo piso → aprobación humana. Texto del cliente se trata como dato no confiable (anti prompt-injection).
- **Cobros por polling local** (`payment_poller.py`): consulta Stripe/Mercado Pago desde tu Mac (sin webhooks públicos), idempotente (`poll-*`), registra depósitos/saldos en el ledger con flag `sandbox`; producción financiera sigue bloqueada hasta sandbox verificado + cuenta verificada por vos.
- **Producción en workspaces aislados** (`workspaces.py`): `data/workspaces/<W-id>/` con versiones `v001…`, sha256, validación CSV/JSON/Python; **nunca ejecuta código del cliente**.
- **`cloud_orders.py`**: importador de pedidos apagado por defecto; sin Supabase no hay auto-import (decisión del dueño: WORKER se ejecuta en su Mac).
- **Panel**: tarjeta de modo (Supervisado/Autónomo/Pausado) + endpoints `/api/mode`, `/api/bid/<id>`; estado expone reconciliación y actividad de negociación.
- **Portal comercial público**: `cloud/portal/index.html` — estático, HTTPS (Vercel `worker-portal`), catálogo inline real, sin backend y sin contacto inventado; pedido se cierra por el canal que configures. Panel/SQLite/FreeLLMAPI permanecen locales.
- **CI/artefactos**: `installer/build_installer.py` excluye `data/workspaces/`; `docs/PORTAL.md`; `VERSION` 1.2.0.

### Reglas permanentes (no negociables)
- Postulaciones: nunca pagas, nunca bots prohibidos, sin credenciales inventadas; cada propuesta real queda con `external_id`.
- Ingresos: solo cuentan como cobrados los verificados en el ledger (Stripe/MP), `verified=1` y no-sandbox para la meta.
- Pruebas: 56/56 automatizadas; integraciones que requieren tu Mac/tus cuentas están **sin verificar** y se declaran como tales. Catalina 10.15 real: **no verificada**.

### Conocido / pendiente
- Deploy del portal en Vercel detrás de Vercel Authentication (plan Hobby): hay que desactivar "Deployment Protection" en el proyecto o agregar dominio propio para acceso público.
- Freelancer: requiere tu `FREELANCER_OAUTH_TOKEN`; Upwork: requiere OAuth aprobado; Workana: sin vía oficial.
- Cobro real (Stripe/MP) y email comercial real: requieren tus credenciales/OAuth y cuenta verificada.

## [1.1.0] — 2026-12-10

Fase 2: autonomía comercial real (venta directa + portal + circuito de cobro), endurecimiento de seguridad.

### Añadido
- Portal público `/portal` con catálogo fijo de servicios (precio, piso, límites de descuento) y pedido `pending_payment` con anticipo 50 %.
- Circuito de pago completo: Stripe Checkout Session (`client_reference_id = W-…`), Mercado Pago Pix (`external_reference`), transiciones `deposit_paid → in_production → awaiting_balance → completed → delivered`, solicitud de saldo automática al avanzar a `awaiting_balance`.
- Conciliación pedido↔ledger expuesta en `/api/state` (`reconciliation`).
- **Entregas efectivas** (DELIVERY): validación de archivo/tamaño, link privado `/deliver/<token>` (realpath anti-traversal), métodos `private_link|email|platform|manual`, registro en `deliveries`.
- **HUNTER**: búsqueda directa de negocios (OSM Overpass, atribución) — sin inventar leads.
- **MAILER**: email comercial 1:1 ES/PT/EN, stdlib (smtplib/imaplib), dry-run por defecto, `daily_cap`, supresiones, detección de opt-out en respuestas.
- **NEGOTIATOR**: respuestas comerciales con piso `min_price_usd`; bajo el piso → aprobación humana; inputs no confiables delimitados (anti prompt-injection) en propuestas/soporte/negociador.
- **FCC** como alternativa a FreeLLMAPI (compatible OpenAI) con fallback automático; autodetección de endpoint/auth; diagnóstico con hinting de modelos gratuitos.
- Motor con concurrencia acotada (`max_concurrent_agents=2`) vía ThreadPoolExecutor; cola SQLite con dequeue atómico y reencolado de `running` huérfanos al arrancar (crash recovery).
- Pidfile `data/.worker.pid` (sin instancias duplicadas); `data/.heartbeat` (timestamp del último ciclo).
- Política GUARDIAN: contratos sobre `max_contract_usd` (default USD 5.000) → autorización humana.
- Panel: KPIs dinero real verificado / pendiente / sandbox; secciones HUNTER, Pedidos del portal + conciliación, Entregas con link privado; `POST /api/hunter/run`, `/api/negotiate`, `/api/negotiation/<id>/approve|reject`, `/api/order/<id>/advance|confirm-payment`.
- Instalación/actualización reales: `instalar.command` (detección de instalación previa, backups a `data/backups/`, launchd con `KeepAlive`/`LowPriorityIO`/`Nice 10`/`caffeinate -i` opcional, diagnóstico y `worker-install.log`) y `actualizar.command` (backup → pull --ff-only → reinstalar + rollback hint).
- 43 tests automatizados (antes 32).

### Corregido
- `db.connect()` reconecta si la conexión cacheada quedó huérfana (archivo rotado/borrado).
- `/api/order/<id>/advance`: la transición a `awaiting_balance` ya no falla si no hay proveedor (genera instrucciones honestas y nunca 500).
- Stripe Checkout con `client_reference_id` y metadata para que el webhook sepa qué pedido activar; mismo patrón en MP Pix `external_reference`.

### Conocido / pendiente
- Ver [docs/LIMITACIONES.md](docs/LIMITACIONES.md): **Catalina 10.15 NO está verificada en tu Mac**; cobro sandbox real pendiente de tus credenciales; fuentes en vivo no probadas desde este entorno.

## [1.0.0] — 2026-12-10

Primera versión completa de WORKER (renombrado desde RendaAgent).

### Añadido
- 11 agentes especializados (CEO, SCOUT, ANALYST, SALES, BUILDER, CREATIVE, QA, DELIVERY, FINANCE, SUPPORT, GUARDIAN) sobre una cola SQLite compartida con memoria persistente.
- Búsqueda real en fuentes públicas: Remote OK, Remotive, Arbeitnow, We Work Remotely (APIs/RSS) con deduplicación por fuente/título y verificación HEAD/GET de URLs. Workana/Upwork/Freelancer vía autorización (sin scraping).
- Cliente FreeLLMAPI (`worker/llm.py`): detección de modelos, selección automática de modelos GRATUITOS, diagnóstico HTTP 401, reintentos con backoff, límite de consumo por hora y por ciclo, registro de uso.
- Libro mayor USD/BRL/ARS con cotización real (Frankfurter/ECB, caché 12 h, fallback rotulado).
- Cobros: Stripe y Mercado Pago (Pix) con verificación de firma de webhooks, idempotencia por `event_id`, `external_id UNIQUE`, comisiones separadas. PayPal (sandbox). Sin retiros ni transferencias (no existen).
- Panel de control profesional: agentes, IA, oportunidades, fuentes y errores, propuestas, clientes, contratos, entregas, ledger, autorizaciones, actividad, entregables, parada de emergencia.
- Seguridad: presupuesto USD 0, parada de emergencia (`data/EMERGENCY_STOP`), autorización humana para acciones sensibles, límite de llamadas LLM.
- Scripts macOS Catalina (instalar/iniciar/detener/actualizar/diagnostico/conectar/pagos) + launchd `com.worker.agent`.
- 32 pruebas automatizadas (pytest), workflow de CI, instalador ZIP (`installer/build_installer.py`).

### Eliminado
- Todos los datos ficticios/simulados como operativos: catálogo hardcodeado de trabajos, propuestas "preaprobadas", RendaAgent.
- Nada se envía ni se cobra de forma autónoma; todo requiere aprobación o verificación.

### Conocido / pendiente
- Ver [docs/LIMITACIONES.md](docs/LIMITACIONES.md): verificación con tu FreeLLMAPI real, red saliente en tu Mac, transacción sandbox real, ejecución en Catalina real.
