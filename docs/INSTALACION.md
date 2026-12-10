# Instalación en macOS 10.15 Catalina (Intel)

## Requisitos
- macOS 10.15 Catalina, Intel.
- Python 3.8+ — si falta: `xcode-select --install` (Command Line Tools) o python.org.
- Sin dependencias pip: WORKER usa solo la biblioteca estándar.
- Opcional: FreeLLMAPI local en `http://127.0.0.1:3001/v1` (recomendado) o FCC
  (Free Claude Code) como alternativa compatible OpenAI. Cualquiera de los dos
  se autodetecta (puerto /v1 o /v1版), Bearer auth, y selección automática de
  modelos **gratuitos**. Sin IA disponible, WORKER usa plantillas locales
  rotuladas y no inventa salidas.

## Pasos (un solo comando)

1. Descargá `WORKER-installer-v1.2.1.zip` desde GitHub Releases (o cloná el repo).
2. Descomprimí y ejecutá **doble clic en `scripts/instalar.command`**
   (si Gatekeeper lo bloquea: clic derecho → Abrir → Abrir).
3. Listo. `instalar.command` hace TODO, sin interacción técnica:
   - verifica Python 3.8+;
   - detecta instalaciones anteriores en `~/WORKER` y **respalda** `data/runtime.db` y config en `data/backups/`;
   - detiene procesos WORKER previos y libera la parada de emergencia si corresponde;
   - copia el código preservando `data/` y `config.local.json`;
   - registra el servicio launchd `com.worker.agent` (arranque automático al iniciar sesión, `KeepAlive`,
     `LowPriorityIO`, `Nice 10`, opcionalmente bajo `caffeinate -i` para no dormir mientras trabaja);
   - corre el diagnóstico (`agent.py status` + IA + cotizaciones) y lo guarda en `data/worker-install.log`.
4. Abrí http://127.0.0.1:8000 — panel de control. El sistema funciona **sin abrir el navegador**; el panel es opcional.
5. (Opcional) `scripts/conectar.command` — pegá la API key de FreeLLMAPI o FCC.
   (Opcional) `scripts/pagos.command` — configurá Stripe y/o Mercado Pago (sandbox o producción).

## Actualizar sin perder nada
```bash
cd ~/WORKER && ./scripts/actualizar.command
```
Respalda `data/runtime.db` y config → detiene el agente → `git pull --ff-only`
(o instrucciones ZIP si no hay Git) → reinstala (`instalar.command --quiet`) →
te dice cómo hacer rollback con el backup creado.

## Scripts

| Script | Acción |
|---|---|
| instalar.command | Instala en ~/WORKER + launchd. Preserva data/ y config.local.json. Detecta instalaciones previas |
| iniciar.command | Libera emergencia y carga launchd. **Nunca duplica**: si ya corre, no inicia otra instancia |
| detener.command | Detiene launchd y ACTIVA la parada de emergencia |
| actualizar.command | Backup + git pull --ff-only + reinstalar. Conserva todo |
| diagnostico.command | Diagnóstico: python, IA (provee→modelo), puerto, heartbeat, launchd, disco, errores recientes |
| conectar.command | Configura la clave de FreeLLMAPI/FCC en config.local.json |
| pagos.command | Configura Stripe / Mercado Pago / PayPal en sandbox |

## Verificación
```bash
cd ~/WORKER
python3 -m worker.cli diagnose     # IA + cotizaciones + guardas
python3 -m worker.cli status       # progreso hacia USD 2.000 (dinero real verificado)
python3 -m pytest tests/ -q        # (requiere pytest: pip3 install pytest)
```

## Datos persistentes
`data/runtime.db` (SQLite, WAL) contiene memoria, cola de tareas pendientes,
oportunidades, propuestas, clientes, contratos, pedidos, entregas, ledger y
actividad. Sobrevivir a un reinicio es parte del diseño: la cola y la base se
releen en cada arranque, las tareas que quedaron en `running` se reencolan
automáticamente (crash recovery) y un pidfile (`data/.worker.pid`) impide
instancias duplicadas. `actualizar.command` y `instalar.command` nunca tocan
`data/` ni `config.local.json` (siempre respaldan antes).

## Diagnóstico y logs
- `data/worker-install.log` — qué hizo el último instalar.command.
- `data/worker.log` — errores/avisos del agente (también visibles en `diagnostico.command`).
- `data/.heartbeat` — timestamp del último ciclo completado del motor.
- El panel muestra actividad en vivo; el motor también corre desacoplado del navegador.

## Desinstalar
```bash
launchctl unload ~/Library/LaunchAgents/com.worker.agent.plist
rm ~/Library/LaunchAgents/com.worker.agent.plist
rm -rf ~/WORKER
```
