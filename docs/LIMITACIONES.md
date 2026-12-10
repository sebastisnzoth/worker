# Limitaciones y pendientes (transparencia obligatoria)

Este documento lista lo que WORKER **no** puede o **no** está garantizado aún.
Actualizado: 2026-12-10 · Versión 1.2.3

## Lo que funciona y está verificado en este entorno de desarrollo
- ✅ Pipeline completo buscar→evaluar→proponer con datos de prueba (56 tests automatizados, CI en GitHub Actions sobre Ubuntu 22.04 y macOS 13 Intel).
- ✅ Lógica de conexión FreeLLMAPI/FCC probada contra un servidor simulado local (auth Bearer, 401/403, selección de modelo gratuito, circuit breaker, límites de consumo, fallback FreeLLMAPI→FCC).
- ✅ Circuito comercial completo (portal→pedido→anticipo→producción→saldo→entrega) verificado en sandbox manual vía API (órdenes de prueba eliminadas del repo).
- ✅ Firma de webhooks Stripe y Mercado Pago verificada por tests unitarios.
- ✅ Idempotencia de cobros (sin duplicados) verificada por tests y por el estado `pending_payment` sin pago.
- ✅ Entregas efectivas: validación de archivo, link privado `/deliver/<token>`, registro en `deliveries` — verificado en vivo (token inválido → 404, path traversal → 404).
- ✅ Crash recovery de la cola (`running` huérfanos se reencolan al arrancar) y pidfile anti-duplicados — verificado en tests.
- ✅ Parada de emergencia, presupuesto USD 0 y bloqueo de retiros: verificados por tests.
- ✅ Sintaxis de los scripts macOS verificada (`bash -n`).

## Lo que requiere TU máquina / TUS cuentas (no verificable desde aquí)
1. **Catalina 10.15 real**: WORKER **no declara compatibilidad con macOS 10.15 verificada**. El código es Python 3.8 puro (stdlib, `vermin --target=3.8` sin violaciones), CI corre en macos-13 Intel, y los scripts pasan `bash -n`, pero **nunca se ejecutó en una Mac Intel con 10.15**. La compatibilidad real la validás vos con `scripts/instalar.command` + `scripts/diagnostico.command`. Si algo falla, reportá el log.
2. **Conexión real con FreeLLMAPI / FCC**: no hay instancia accesible desde este entorno. Autodetección de endpoint, Bearer auth y selección de modelo gratuito se probaron contra un simulador; la validación contra tus instancias reales la hacés con `scripts/conectar.command` + `scripts/diagnostico.command`.
3. **Búsqueda real de oportunidades**: el código llama en vivo a las APIs/RSS públicas (Remote OK, Remotive, Arbeitnow, WWR, OSM Overpass, Freelancer con token). En este entorno la red saliente está restringida, así que **no se comprobaron resultados en vivo**; los tests usan fixtures/simuladores y el código maneja errores de red sin inventar datos. En tu Mac con Internet debería funcionar; si una fuente está caída o cambia su API, SCOUT/HUNTER lo registran en `activity` sin romper el ciclo.
4. **Cobros en sandbox reales**: falta ejecutar al menos una transacción de prueba con TUS credenciales sandbox (criterio 7). La matemática de firmas está probada; la llamada real a Stripe/MP/PayPal no se ejecutó aquí.
5. **Envío real de email**: `worker/emailer.py` usa solo stdlib (smtplib/imaplib), dry-run por defecto, `auto_send=false`, tope diario (`daily_cap`) y lista de supresiones. No envió ningún correo real; activalo solo tras probarlo con tu SMTP.
6. **Upwork**: requiere OAuth marketplace (aprobación de Upwork); deshabilitado por defecto y nunca simulado. **Freelancer**: requiere token; las búsquedas no ejecutaron en este entorno.

## Limitaciones estructurales (por diseño, no errores)
7. **Workana** no tiene API pública → WORKER no raspa (ToS). La búsqueda allí es manual; WORKER prepara propuestas.
8. **Fiverr** no tiene API de búsqueda → sin conector.
9. **Ningún ingreso cuenta como verificado sin confirmación.** El progreso hacia la meta usa SOLO ingresos `verified=1` y no-sandbox; el sandbox se muestra aparte y nunca suma a la meta.
10. **Entregables = borradores de trabajo.** QA verifica existencia, estructura y placeholders — no la corrección factual del contenido (eso lo hacés vos o un humano).
11. **Cotizaciones**: Frankfurter/ECB (referencias oficiales EUR-based). No reflejan Dólar Blue/MEP ni tipos paralelos ARS. Sin red ni caché se usa un fallback claramente rotulado NO VERIFICADO.
12. **El panel no tiene autenticación**: usalo en localhost o red privada. El link privado `/deliver/<token>` es de solo lectura para un archivo concreto, pero el panel completo no debe exponerse a Internet sin un reverse proxy con auth y HTTPS.
13. **Sin garantías de ingresos**: ninguna herramienta puede garantizar USD 2.000/mes. WORKER multiplica tu capacidad de buscar, proponer y entregar; el cierre y cobro dependen de vos, tus perfiles y los clientes.
14. **macOS**: los launchd plists usan `~/WORKER`; si movés la carpeta, reinstalá con `instalar.command`.
15. **Creativo**: CREATIVE genera guiones/copies/prompts; no renderiza video ni imágenes (sin GPU ni cuenta de diseño en este entorno).
16. **Negociación autónoma**: NEGOTIATOR jamás ofrece por debajo del piso (`min_price_usd` del catálogo) ni cierra acuerdos sobre `max_contract_usd` (default USD 5.000) sin aprobación humana vía GUARDIAN. Las contrapropuestas quedan en `pending_approval`.
17. **Email autónomo**: con `auto_send=false` (default) nada sale sin que vos lo dispareis; con `daily_cap` nunca supera el tope diario. Respetá la ley de tu jurisdicción (opt-out, identificación).

## Pendientes para próximas versiones
- [ ] Verificación en vivo de las fuentes públicas y de HUNTER/OSM (con tu Mac + Internet).
- [ ] Una transacción sandbox real end-to-end (Stripe test) registrada en el ledger.
- [ ] Verificación real de Catalina 10.15 Intel con `instalar.command` en tu Mac.
- [ ] Envío real de email de outreach (tras prueba SMTP propia).
- [ ] Métricas de conversión propuesta→contrato en el panel.
- [ ] Exportación contable CSV/Excel del ledger para tu contador.

## Cómo reportar
Issue en https://github.com/sebastisnzoth/worker — incluí `scripts/diagnostico.command` (sin claves), `data/worker-install.log` si falló la instalación, y el contenido relevante de `data/worker.log`.

## Fase 3 (v1.2.0) — adicional
- ⚠️ **Portal público en Vercel detrás de Vercel Authentication** (plan Hobby): el alias responde con la pantalla de login hasta que desactives "Deployment Protection" del proyecto o agregues un dominio propio. No es un bug del portal; es la protección por defecto de Vercel.
- ⚠️ **Freelancer**: código real (API oficial, dry-run por defecto) pero **sin token OAuth tuyo no se postula nada**. Ningún bot ni costo por postular.
- ⚠️ **Upwork**: requiere OAuth aprobado por Upwork (permisos comerciales). **Workana**: no existe API pública — no se postula hasta tener mecanismo permitido por ellos.
- ⚠️ **Email comercial real**: requiere OAuth/credenciales tuyas; sin ellas el MAILER no envía (dry-run).
- ⚠️ **Cobros Stripe/MP**: solo polling local y registro en ledger; **no hay producción financiera** hasta sandbox verificado + tus cuentas verificadas. USD 0 cobrados hasta que ocurra.
- ℹ️ **Supabase**: descartado por el dueño — WORKER y su SQLite corren local en el Mac; ninguna base externa guarda datos de clientes. `cloud_orders` queda desactivado.
- ✅ 56/56 tests automatizados pasan en este entorno; **Catalina 10.15 real sigue sin verificar**.

## Fase 3 activación (v1.2.1) — adicional
- ✅ **PayPal es el proveedor principal**: creación de órdenes, captura automática vía sondeo local de APPROVED y conciliación en el ledger (`poll-paypal-<capture_id>`), verificado por tests con HTTP mockeado. **El usuario confirmó en su Mac (Catalina): autenticación PayPal OK, orden sandbox creada (7RD75161J8529160S) y enlace de pago generado** — la captura en sandbox la valida el usuario con comprador de prueba; producción bloqueada hasta `production_approved=true`.
- ✅ **ACTIVAR OPERACIÓN COMERCIAL**: botón en el panel + `worker activate` CLI; verifica requisitos (modo, cobro, email, IA, bandeja) y ejecuta el circuito bajo políticas; contratos/gastos/piso siguen pidiendo humano.
- ✅ **Seguimientos persistentes** (`followups`): máx. 2, responde/baja detiene la cadencia, dedup por (email, campaña), tope diario del MAILER, dry-run no consume intentos.
- ✅ **`actualizar.command`** ahora soporta instalaciones desde ZIP (sin .git): descarga el snapshot del branch (codeload.github.com), copia código preservando `data/`, `config.local.json`, `.env` y respaldando `data/backups/`; verificado en simulación local.
- ✅ **Selección por IA** (veto de no ejecutables, fail-open controlado) + regla determinista como base.
- ⚠️ **Portal público**: sigue detrás de Vercel Authentication (plan Hobby) — requiere desactivar Deployment Protection en el proyecto o agregar dominio propio (acción del dueño, 2 minutos). WORKER no expone el panel ni SQLite.
- ⚠️ Sin email comercial configurado (`scripts/conectar-gmail.command`) el MAILER opera en dry-run y no hay captación/ outreach real.
- Los 65 tests automatizados no reemplazan la verificación en tu Mac (Catalina) ni tus cuentas reales.

## Fase 4 (v1.2.3) — postulación real

- ⚠️ **Freelancer integrado y probado con HTTP mockeado** (79/79 tests); **primera puja real (sandbox) pendiente del token del dueño**. En el entorno de desarrollo no hay red saliente a freelancer.com ni token.
- ⚠️ **Las respuestas a pujas viven en la plataforma**, no en la etiqueta IMAP WORKERIA: el panel no ve aún respuestas de Freelancer (se revisan en freelancer.com/notifications). Los mensajes de Freelancer por API/email siguen fuera de alcance.
- ⚠️ **BID_LIMIT / membresía**: el cupo de pujas gratis depende del nivel; WORKER no compra pujas adicionales (USD 0). Al agotarse, el canal se bloquea solo.
- ⚠️ **Upwork NO tiene API de propuestas** (GraphQL público sin mutación; elegibilidad ≥ USD 25k + 90% JSS). **PeoplePerHour/Guru sin API oficial. Workana sin vía permitida.** Son manuales listados en docs/POSTULACIONES.md — no son limitaciones del código, son de las plataformas.
- ⚠️ **Automatic Bidders**: Freelancer lista la automatización de pujas como integración prohibida. WORKER mitiga: jamás postula sin aprobación explícita, cupo bajo, sandbox por defecto. El riesgo ToS residual existe y es del dueño.
- ⚠️ **Funnel del panel = SQLite local**: conteos reales, pero respuestas de plataformas externas (Freelancer/Upwork/...) no ingresan a menos que se registren a mano (botón "Cliente aceptó", confirmación PayPal, etc.).
