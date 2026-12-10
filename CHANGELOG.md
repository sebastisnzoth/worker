# Changelog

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
