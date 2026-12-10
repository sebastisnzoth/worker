# WORKER

**Sistema autónomo de generación de ingresos online** — busca oportunidades
reales, evalúa rentabilidad, prepara propuestas comerciales (ES/PT/EN),
produce entregables, controla calidad, entrega y contabiliza cobros.

**Meta: USD 2.000 / mes** · Presupuesto inicial: **USD 0** · 11 agentes · macOS Catalina

> Ningún agente puede retirar ni transferir fondos. Ninguna propuesta se envía
> sin tu aprobación. Ningún ingreso cuenta como cobrado hasta verificarlo.

## Inicio rápido

```bash
# 1) Instalar (macOS 10.15 Intel)
./scripts/instalar.command        # instala en ~/WORKER + launchd

# 2) Conectar la IA (FreeLLMAPI local, modelos gratuitos)
./scripts/conectar.command        # pega tu API key — se guarda en config.local.json

# 3) Arrancar
./scripts/iniciar.command         # segundo plano vía launchd (com.worker.agent)

# 4) Abrir el panel
open http://127.0.0.1:8000        # o python3 server.py
```

Sin Mac todavía: `python3 agent.py` ejecuta un ciclo; `python3 server.py` abre el panel.

## Los 11 agentes

| Agente | Rol |
|---|---|
| CEO | Dirección estratégica: lee el estado y prioriza |
| SCOUT | Búsqueda permanente en fuentes reales (Remote OK, Remotive, Arbeitnow, We Work Remotely + plataformas autorizadas) |
| ANALYST | Score de rentabilidad 0–100 y viabilidad |
| SALES | Propuestas ES/PT/EN vía IA (o plantilla marcada); aprobación humana siempre |
| BUILDER | Entregas reales: artículos, descripciones, emails, limpieza de CSV, investigación, calendarios |
| CREATIVE | Copies, guiones de video, calendarios de contenido |
| QA | Control de calidad antes de entregar |
| DELIVERY | Registro de entregas y seguimiento de contratos |
| FINANCE | Cobros y libro mayor USD/BRL/ARS; progreso hacia la meta |
| SUPPORT | Atención al cliente (borradores, nunca envío automático) |
| GUARDIAN | Seguridad: emergencia, permisos, presupuesto, cumplimiento |

## Fuentes de búsqueda (reales, sin datos fabricados)

- **Remote OK** — API pública · **Remotive** — API pública · **Arbeitnow** — API pública · **We Work Remotely** — RSS público
- **Freelancer.com / Upwork** — API oficial con TUS credenciales (apagados por defecto)
- **Workana** — sin API pública: buscás vos en workana.com, WORKER arma la propuesta (no raspa: ToS)
- Oportunidades caídas se detectan (HEAD/GET); duplicados eliminados por fuente y por título
- Cada oportunidad guarda URL original, fecha, presupuesto y evidencia

## Cobros reales

Mercado Pago (Pix) · Stripe · PayPal — en sandbox por defecto. Webhooks con
firma verificada, cobros sin duplicados (`external_id UNIQUE`), comisiones
separadas, libro mayor con cotización real (Frankfurter/ECB) y fecha/fuente.
Instrucciones en [docs/PAGOS.md](docs/PAGOS.md). Ningún agente retira fondos.

## Panel de control

http://127.0.0.1:8000 — agentes activos, estado de la IA, oportunidades,
fuentes consultadas y errores, propuestas, clientes, contratos, entregas,
pagos pendientes verificados/no verificados, costos, progreso hacia USD 2.000,
registro de actividad y autorizaciones pendientes. **Botón de parada de emergencia.**

## Comandos

```bash
python3 agent.py            # un ciclo completo
python3 agent.py daemon     # demonio persistente (Ctrl+C para salir)
python3 -m worker.cli diagnose   # diagnóstico IA + cotizaciones + guardas
python3 -m worker.cli search     # solo búsqueda
python3 -m worker.cli status     # progreso
python3 -m worker.cli agents     # lista los 11 agentes
python3 -m worker.cli emergency stop|release
python3 -m pytest tests/ -q      # 32 pruebas automatizadas
```

## Estructura

```
worker/            paquete principal (agentes, motor, cobros, seguridad, IA)
dashboard/         panel de control (sin frameworks; stdlib)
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

## Aceptación del v1.0.0

| Criterio | Estado |
|---|---|
| Conexión IA autenticada con modelo real | ⚠️ Verificada contra simulador local; **falta tu FreeLLMAPI real** (`conectar.command`) |
| Búsqueda real de oportunidades | ⚠️ Código real con manejo honesto de errores; en este entorno la red saliente está restringida — **verificá en tu Mac** |
| Propuestas por IA | ✅ Lógica probada; con tu IA real o plantillas marcadas |
| Ejecución autónoma persistente | ✅ `run_forever` + launchd |
| Entregables funcionales | ✅ Generados y revisados por QA del sistema |
| Flujo comercial completo en pruebas | ✅ Ciclo buscar→proponer→aceptar→contrato (test) |
| Cobros en sandbox | ⚠️ Firmas verificadas por tests; **falta transacción sandbox real tuya** |
| Instalador funcional | ⚠️ Sintaxis verificada; **falta correrlo en Catalina real** |
| Código en GitHub | ✅ Rama `arena/4309255d-worker` + PR |
| Limitaciones documentadas | ✅ [docs/LIMITACIONES.md](docs/LIMITACIONES.md) |

La primera venta real es un hito comercial independiente y no está garantizada.

## Licencia

MIT — ver [LICENSE](LICENSE).
