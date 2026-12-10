# LIMITACIONES Y PENDIENTES (transparencia obligatoria)

Este documento lista lo que WORKER **no** puede o **no** está garantizado aún.
Actualizado: 2026-12-10 · Versión 1.0.0

## Lo que funciona y está verificado en este entorno de desarrollo
- ✅ Pipeline completo buscar→evaluar→proponer con datos de prueba (32 tests automatizados).
- ✅ Lógica de conexión FreeLLMAPI probada contra un servidor simulado local (auth, 401, selección de modelo gratuito, límites de consumo).
- ✅ Firma de webhooks Stripe y Mercado Pago verificada por tests unitarios.
- ✅ Idempotencia de cobros (sin duplicados) verificada por tests.
- ✅ Parada de emergencia, presupuesto USD 0 y bloqueo de retiros: verificados por tests.
- ✅ Sintaxis de los scripts macOS verificada (`bash -n`).

## Lo que requiere TU máquina / TUS cuentas (no verificable desde aquí)
1. **Conexión real con FreeLLMAPI**: en este entorno de desarrollo no había una instancia en `http://127.0.0.1:3001` ni red general abierta. La conexión autenticada contra tu FreeLLMAPI real (criterio 1 de aceptación) la validás con `scripts/conectar.command` + `scripts/diagnostico.command`.
2. **Búsqueda real de oportunidades**: el código llama en vivo a las APIs/RSS públicas (Remote OK, Remotive, Arbeitnow, WWR). En este entorno la red saliente está restringida, así que **no pude comprobar resultados en vivo**; los tests usan fixtures y el código maneja errores de red sin inventar datos. En tu Mac con Internet debería funcionar; si una fuente está caída o cambia su API, SCOUT lo registra en `activity` sin romper el ciclo.
3. **Propuestas generadas por IA real**: sin IA disponible, WORKER usa plantillas rotuladas `[Propuesta generada por plantilla local — revisar y personalizar]`.
4. **Cobros en sandbox reales**: falta ejecutar al menos una transacción de prueba con TUS credenciales sandbox (criterio 7). La matemática de firmas está probada; la llamada real a Stripe/MP/PayPal no se ejecutó aquí.
5. **Instalador en Catalina real**: los scripts pasan `bash -n` pero no se ejecutaron en una Mac con 10.15 (criterio 8). Probalo en tu Mac; reportá cualquier diferencia de rutas.

## Limitaciones estructurales (por diseño, no errores)
6. **Workana** no tiene API pública → WORKER no raspa (ToS). La búsqueda allí es manual; WORKER prepara propuestas.
7. **Upwork / Freelancer** requieren credenciales OAuth tuyas; deshabilitados por defecto. Fiverr no tiene API de búsqueda → sin conector.
8. **Ningún ingreso cuenta como verificado sin confirmación.** Lo registrado desde el panel sin tildar "verificado" queda `verified=0` y no suma al progreso.
9. **Entregables = borradores de trabajo.** QA verifica existencia, estructura y placeholders — no la corrección factual del contenido (eso lo hacés vos o un humano).
10. **Cotizaciones**: Frankfurter/ECB (referencias oficiales EUR-based). No reflejan Dólar Blue/MEP ni tipos de cambio paralelos ARS. Si querés otra fuente, editá `worker/rates.py`.
11. **El panel no tiene autenticación**: usalo en localhost o red privada. No lo expongas a Internet sin un reverse proxy con auth (p.ej. Caddy + basic auth) y HTTPS.
12. **Sin garantías de ingresos**: ninguna herramienta puede garantizar USD 2.000/mes. WORKER multiplica tu capacidad de buscar y proponer; el cierre y cobro dependen de vos, tus perfiles y los clientes. La primera venta real es un hito comercial independiente.
13. **macOS**: los launchd plists usan rutas `~/WORKER`; si movés la carpeta, reinstalá con `instalar.command`.
14. **Creativo**: CREATIVE genera guiones/copies/prompts; no renderiza video ni imágenes (sin GPU ni cuenta de diseño en este entorno).

## Pendientes para v1.1
- [ ] Verificación en vivo de las 4 fuentes públicas (con tu Mac + Internet).
- [ ] Una transacción sandbox real end-to-end (Stripe test) registrada en el ledger.
- [ ] Emparejamiento automático de respuestas de clientes (SUPPORT con IA real).
- [ ] Métricas de conversión propuesta→contrato en el panel.
- [ ] Exportación contable CSV/Excel del ledger para tu contador.

## Cómo reportar
Issue en https://github.com/sebastisnzoth/worker — incluí `scripts/diagnostico.command` (sin claves) y el contenido del log `data/worker.log`.
