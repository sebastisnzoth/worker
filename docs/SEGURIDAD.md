# Seguridad y cumplimiento

## Principios
1. **Presupuesto USD 0** hasta que el usuario autorice gasto (config `budget_max_usd`).
2. **Nunca** retirar ni transferir fondos — no existen esas funciones; el GUARD bloquea `withdraw_funds`, `transfer_funds`, `payout`, etc.
3. **Secretos solo locales**: `config.local.json` y `.env` están en `.gitignore`. `config.json` del repo jamás lleva claves.
4. **Parada de emergencia**: `data/EMERGENCY_STOP` — la crean `detener.command` o el botón del panel; ningún agente actúa mientras exista.
5. **Autorizaciones humanas** para acciones sensibles (envios, reembolsos, publicación). Se encolan en `authorizations` y se aprueban en el panel.
6. **Límites de ejecución**: `llm_calls_per_hour` (60), `max_tasks_per_cycle` (12), `max_consumption_per_cycle` de IA (15).

## Cumplimiento de plataformas
- **Workana**: no tiene API pública de búsqueda. WORKER NO raspa (viola ToS):
  vos buscás en workana.com, WORKER prepara la propuesta y vos la enviás.
- **Upwork / Freelancer**: solo APIs oficiales con tus credenciales OAuth
  (deshabilitado por defecto).
- **Remote OK / Remotive / Arbeitnow / We Work Remotely**: APIs/RSS públicos
  usados con atribución (URL de evidencia en cada oportunidad).
- Nada de spam: límite de propuestas por ciclo y aprobación humana siempre.

## Privacidad
- Sin datos personales de terceros en el repo.
- `data/runtime.db` contiene tu operación (local; no se versiona).
- Los webhooks solo aceptan tráfico con firma válida.

## Reportar un problema
Abrí un issue en https://github.com/sebastisnzoth/worker indicando versión (`VERSION`) y salida de `scripts/diagnostico.command`. No pegues claves ni secretos.
