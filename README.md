# WORKER

**Sistema autónomo de generación de ingresos online** — busca oportunidades
reales, evalúa rentabilidad, prepara propuestas comerciales (ES/PT/EN),
produce entregables, controla calidad, entrega y contabiliza cobros.

**Meta: USD 2.000 / mes** · Presupuesto inicial: **USD 0** · 14 agentes · macOS Catalina (Intel)

> Ningún agente puede retirar ni transferir fondos. Ninguna propuesta se envía
> sin tu aprobación. Ningún ingreso cuenta como cobrado hasta verificarlo.
> El progreso hacia la meta usa SOLO dinero real verificado (el sandbox se muestra aparte).

## Inicio rápido

```bash
# 1) Instalar (macOS 10.15 Intel) — un solo comando, sin pasos técnicos
./scripts/instalar.command        # instala en ~/WORKER + launchd + diagnóstico

# 2) (Opcional) Conectar la IA — FreeLLMAPI local o FCC, modelos gratuitos autodetectados
./scripts/conectar.command

# 3) (Opcional) Configurar cobros sandbox o producción
./scripts/pagos.command           # Stripe / Mercado Pago / PayPal

# 4) Abrir el panel (opcional — el sistema funciona sin navegador)
open http://127.0.0.1:8000
```

Sin Mac todavía: `python3 agent.py` ejecuta un ciclo; `python3 agent.py serve --port 8000` abre el panel.

## Los 14 agentes

| Agente | Rol |
|---|---|
| CEO | Dirección estratégica: lee el estado y prioriza (encola HUNTER si no hay leads; MAILER en cada ciclo) |
| SCOUT | Búsqueda permanente en fuentes reales (Remote OK, Remotive, Arbeitnow, We Work Remotely + plataformas autorizadas) |
| ANALYST | Score de rentabilidad 0–100 y viabilidad |
| SALES | Propuestas ES/PT/EN vía IA (o plantilla marcada); aprobación humana siempre |
| HUNTER | Búsqueda directa de negocios con presencia digital débil (OSM/Overpass, con atribución; captura email SOLO si OSM lo publica) |
| MAILER | Email comercial 1:1 (ES/PT/EN), dry-run por defecto, tope diario, supresiones, lectura de respuestas SOLO en la etiqueta IMAP WORKERIA (tu correo personal jamás se abre) |
| NEGOTIATOR | Respuestas comerciales con piso de precio del catálogo y aprobación humana bajo el piso |
| BUILDER | Entregas reales: artículos, descripciones, emails, limpieza de CSV, investigación, calendarios |
| CREATIVE | Copies, guiones de video, calendarios de contenido |
| QA | Control de calidad antes de entregar |
| DELIVERY | Entrega efectiva: archivo validado + link privado `/deliver/<token>` o método configurado; registro en `deliveries` |
| FINANCE | Cobros y libro mayor USD/BRL/ARS; separa real verificado / pendiente / sandbox |
| SUPPORT | Atención al cliente (borradores, nunca envío automático) |
| GUARDIAN | Seguridad: emergencia, permisos, presupuesto, contratos sobre límite, cumplimiento |

## Venta directa y portal público

- **`/portal`** — catálogo de servicios con precio fijo (5 artículos SEO USD 190,
  30 descripciones USD 120, secuencia de 3 emails USD 110, pack de ventas
  USD 150, limpieza CSV USD 90, chatbot FAQ USD 250, calendario de contenidos
  USD 140). El cliente elige, deja sus datos y el pedido queda `pending_payment`.
- **Anticipo 50 %** → webhook verificado activa producción; **saldo contra
  entrega** → webhook verificado marca `completed`; link privado para el
  entregable; reconciliación pedido↔ledger en vivo.
- **HUNTER** genera leads reales (OpenStreetMap/Overpass) con evidencia pública;
  nada inventado, nada de scraping de datos personales.
- **MAILER** (opcional, apagado por defecto): outreach honesto 1:1 con opt-out.

## Fuentes de búsqueda (reales, sin datos fabricados)

- **Remote OK** — API pública · **Remotive** — API pública · **Arbeitnow** — API pública · **We Work Remotely** — RSS público
- **OpenStreetMap Overpass** — HUNTER (negocios a contactar; con atribución)
- **Freelancer.com / Upwork** — API oficial con TUS credenciales (apagados por defecto)
- **Workana** — sin API pública: buscás vos en workana.com, WORKER arma la propuesta (no raspa: ToS)
- Oportunidades caídas se detectan (HEAD/GET); duplicados eliminados por fuente y por título
- Cada oportunidad guarda URL original, fecha, presupuesto y evidencia

## Cobros reales (circuito completo)

Mercado Pago (Pix) · Stripe · PayPal — en sandbox por defecto. **Checkout Session
con `client_reference_id = W-…`** / Pix con `external_reference` para conciliar
pedido↔cobro. Webhooks con firma verificada, sin duplicados (`external_id UNIQUE`),
comisiones separadas, libro mayor con cotización real (Frankfurter/ECB).
Instrucciones en [docs/PAGOS.md](docs/PAGOS.md). Ningún agente retira fondos.

## Panel de control

http://127.0.0.1:8000 — agentes activos, estado de la IA, oportunidades, fuentes
y errores, propuestas, clientes, contratos, pedidos del portal y conciliación,
entregas con link privado, captación directa (HUNTER), pagos verificados /
pendientes / sandbox, progreso hacia USD 2.000, actividad y autorizaciones.
**Botón de parada de emergencia.** El panel es opcional: el motor corre sin navegador.

## Comandos

```bash
python3 agent.py            # un ciclo completo
python3 agent.py daemon     # demonio persistente (Ctrl+C para salir)
python3 agent.py status     # estado e IA
python3 agent.py serve      # panel (puerto 8000)
python3 -m worker.cli diagnose   # diagnóstico IA + cotizaciones + guardas
python3 -m worker.cli search     # solo búsqueda
python3 -m worker.cli status     # progreso (dinero real verificado)
python3 -m worker.cli agents     # lista los 14 agentes
python3 -m worker.cli emergency stop|release
python3 -m pytest tests/ -q      # 43 pruebas automatizadas
```

## Persistencia y arranque

- launchd `com.worker.agent`: arranca con la sesión, se reinicia si cae (`KeepAlive`), prioridad de E/S baja, nice 10, opcional `caffeinate -i` (`prevent_sleep_while_working`).
- Cola y memoria en SQLite (WAL): sobreviven a reinicios; tareas huérfanas en `running` se reencolan al arrancar.
- Pidfile anti-duplicados; actualizar (`actualizar.command`) respalda y conserva `data/` y `config.local.json`.

## Estructura

```
worker/            paquete principal (agentes, motor, cobros, seguridad, IA, pedidos)
dashboard/         panel + portal público (sin frameworks; stdlib)
scripts/           .command para macOS Catalina (instalar/iniciar/detener/...)
installer/         construcción del ZIP descargable
docs/              arquitectura, instalación, pagos, seguridad, LIMITACIONES
tests/             pruebas automatizadas
data/              runtime (SQLite, entregables) — no se versiona
```

## Documentación

- [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md) — cómo está hecho
- [docs/INSTALACION.md](docs/INSTALACION.md) — macOS Catalina paso a paso
- [docs/PAGOS.md](docs/PAGOS.md) — cobros sandbox y producción
- [docs/SEGURIDAD.md](docs/SEGURIDAD.md) — guardas y cumplimiento
- [docs/LIMITACIONES.md](docs/LIMITACIONES.md) — **qué falta y qué no está verificado**
- [CHANGELOG.md](CHANGELOG.md) — historial

## Aceptación de la v1.2.3

Postulación real en Freelancer (API oficial, aprobación humana, evidencia externa — bid id),
encabezado oficial `Freelancer-OAuth-V1`, sandbox por defecto, `bidder_id` en el body,
`uncertain` ante ambigüedad (nunca reintento ciego), funnel comercial real en el panel
(proyectos → postuladas → contactados → respuestas → contratos → entregas → cobros
verificados), `agent.py funnel` y `agent.py bid --proposal-id`.
Docs/POSTULACIONES.md documenta cada plataforma (qué vía es viable y cuál no, con porqués).

## Aceptación de la v1.2.2

Canal WORKERIA end-to-end: correo comercial conectable vía app password
(`scripts/conectar-gmail.command`, IMAP+SMTP preverificados, etiqueta WORKERIA),
captación 1:1 de leads OSM con email real, envío de propuestas aprobadas con
Message-ID + etiqueta, respuestas vinculadas SOLO a propuestas WORKERIA,
negociación con aprobación humana, anticipo PayPal enviado por email al aceptar
y entrega por email/link privado. Nada toca tu correo personal.
Fase 3 + v1.2.1: PayPal como proveedor principal con captura y
conciliación por sondeo local, seguimientos persistentes, botón ACTIVAR OPERACIÓN
COMERCIAL, actualizador sin .git, portal estático publicado.
Fase 3: circuito comercial completo (selección digital → postulación → negociación por
políticas → contrato → anticipo verificado → producción → QA → entrega → saldo verificado).
Todo lo que requiere cuentas/credenciales tuyas sigue **pendiente de verificación en tu Mac**.

| Criterio | Estado |
|---|---|
| Portal comercial publicado (HTTPS) | ✅ Desplegado en Vercel (`worker-portal`); **hoy detrás del login de Vercel Authentication** — desactivá "Deployment Protection" del proyecto o agregá un dominio propio para que sea público |
| Postulaciones Freelancer | ✅ Código dry-run + tope diario + HTTP real; **falta tu token OAuth** y confirmación en vivo |
| Upwork/Workana | ⚠️ Sin API pública/OAuth aprobado aún — no se postula (honesto) |
| Negociación autónoma | ✅ Código + tests; borradores siempre detrás de aprobación humana salvo `negotiation.auto_reply=true` |
| Cobros Stripe/MP | ✅ Polling local idempotente (sin webhooks públicos); **falta transacción real tuya** |
| Producción en workspaces aislados | ✅ Workspaces por pedido, sha256, versiones, nunca ejecuta código del cliente — verificado por tests |
| Entregas con link privado | ✅ Verificado (archivo + token + anti-traversal) |
| Modo Supervisado/Autónomo/Pausado | ✅ Código + tests; contratos/gastos siempre piden humano |
| Catalina 10.15 real | ❌ **Nunca ejecutado en 10.15** — `instalar.command` te toca a vos |


| Criterio | Estado |
|---|---|
| Conexión IA autenticada con modelo real | ⚠️ Verificada contra simulador local (FreeLLMAPI y fallback FCC); **falta tu instancia real** (`conectar.command`) |
| Búsqueda real de oportunidades | ⚠️ Código real con manejo honesto de errores; red saliente restringida aquí — **verificá en tu Mac** |
| Venta directa (HUNTER/OSM) y portal | ✅ Código + API + panel verificados en este entorno (resultados en vivo requieren tu red) |
| Circuito anticipo→saldo→entrega | ✅ Verificado en sandbox manual vía API; al aprobar una aceptación en el panel, WORKER genera el anticipo (PayPal principal) y lo envía por email con evidencia |
| Entregas efectivas con link privado | ✅ Verificado (archivo validado, token 404 inválido, anti-traversal) |
| Cobros en sandbox | ⚠️ Firmas verificadas por tests; **falta transacción sandbox real tuya** |
| Propuestas por IA | ✅ Lógica probada; con tu IA real o plantillas marcadas |
| Ejecución autónoma persistente | ✅ `daemon` + crash recovery + launchd (launchd **no probado en Catalina real**) |
| Instalador `instalar.command` | ⚠️ Sintaxis verificada; **falta correrlo en Catalina real** |
| Correo comercial 1:1 (sebastianzoth@gmail.com) | ✅ Código completo (envío/captura/etiqueta IMAP WORKERIA, Message-ID, tope 10/día); **falta correr `scripts/conectar-gmail.command` en tu Mac y tu app password** |
| Postulación real Freelancer | ✅ Código + tests (79/79); **falta tu token sandbox/producción** (`accounts.freelancer[-sandbox].com/settings/develop`) |

| Limitaciones documentadas | ✅ [docs/LIMITACIONES.md](docs/LIMITACIONES.md) |

La primera venta real es un hito comercial independiente y no está garantizada.

## Licencia

MIT — ver [LICENSE](LICENSE).
