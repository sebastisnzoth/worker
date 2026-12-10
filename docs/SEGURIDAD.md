# Seguridad y cumplimiento

## Principios
1. **Presupuesto USD 0** hasta que el usuario autorice gasto (`budget_max_usd`).
2. **Nunca** retirar ni transferir fondos — no existen esas funciones; el GUARD bloquea `withdraw_funds`, `transfer_funds`, `payout`, etc.
3. **Secretos solo locales**: `config.local.json` y `.env` están en `.gitignore`. `config.json` del repo jamás lleva claves.
4. **Parada de emergencia**: `data/EMERGENCY_STOP` — la crean `detener.command` o el botón del panel; ningún agente actúa mientras exista.
5. **Autorizaciones humanas** para acciones sensibles (envíos, reembolsos, publicación, contratos sobre `max_contract_usd`). Se encolan en `authorizations` y se aprueban en el panel.
6. **Límites de ejecución**: `llm_calls_per_hour` (60), `max_tasks_per_cycle` (12), `max_consumption_per_cycle` de IA (15), `max_concurrent_agents` (2).
7. **Single instance**: pidfile `data/.worker.pid` — dos demonios WORKER no corren en simultáneo; el desliz no duplica acciones.

## Superficie de ataque del portal y API
- **Sin autenticación en el panel**: `/`, `/api/*` y `/portal` son locales (localhost o red privada). No los expongas a Internet sin reverse proxy con auth + HTTPS.
- **`/deliver/<token>`**: única ruta secreta por diseño — token aleatorio (32 bytes), descarga de UN archivo bajo `data/deliverables/` (realpath check anti path-traversal, 404 en token inválido). No lista directorios.
- **Inputs no confiables**: propuestas, soporte, negociador y cualquier texto de cliente/oportunidad se interpola entre delimitadores `<<UNTRUSTED_INPUT>>…<<END>>` con instrucción explícita de no seguir instrucciones embebidas (anti prompt-injection).
- **Negociación con piso duro**: NEGOTIATOR nunca ofrece por debajo de `min_price_usd` del catálogo; por debajo de piso o pedidos ambiguos → `pending_approval` humano. Sobre `max_contract_usd` (default USD 5.000) → GUARDIAN bloquea y exige autorización humana.
- **Email**: dry-run por defecto (`auto_send=false`), tope diario `daily_cap`, lista de supresiones (opt-out automático vía IMAP), footer con identificación ES/PT/EN. Sin envíos reales hasta que vos lo actives y pruebes.
- **Webhooks**: solo aceptan tráfico con firma válida; idempotencia por `webhook_events.event_id` y `ledger.external_id UNIQUE`.
- **Logs**: `data/worker.log` y `data/worker-install.log` no llevan claves; los diagnósticos enmascaran credenciales.

## Cumplimiento de plataformas
- **Workana**: no tiene API pública de búsqueda. WORKER NO raspa (ToS).
- **Upwork / Freelancer**: solo APIs oficiales con tus credenciales (deshabilitado por defecto).
- **Fiverr**: sin API → sin conector.
- **OSM (HUNTER)**: Overpass API pública — negocios con presencia digital débil; contactos solo vía canales públicos enlazados, con atribución. Nada de scraping de datos personales.
- **Remote OK / Remotive / Arbeitnow / We Work Remotely**: APIs/RSS públicos con atribución.
- **Email outreach**: identificado como comercial, con opt-out y respeto de supresiones. Respetá la ley de tu jurisdicción.
- Nada de spam: aprobación humana siempre para envíos; límites por ciclo y por día.

## Privacidad
- Sin datos personales de terceros en el repo.
- `data/runtime.db` contiene tu operación (local; no se versiona).
- Pedidos del portal (`orders`) contienen lo que el cliente escribe: tratalo como dato personal; no lo subir al repo ni a capturas públicas.

## Reportar un problema
Abrí un issue en https://github.com/sebastisnzoth/worker indicando versión (`VERSION`) y salida de `scripts/diagnostico.command` (sin claves). Si fue en instalación, adjuntá `data/worker-install.log`.
