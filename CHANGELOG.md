# Changelog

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
