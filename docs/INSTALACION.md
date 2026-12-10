# Instalación en macOS 10.15 Catalina (Intel)

## Requisitos
- macOS 10.15 Catalina, Intel.
- Python 3.8+ — si falta: `xcode-select --install` (Command Line Tools) o python.org.
- Sin dependencias pip: WORKER usa solo la biblioteca estándar.

## Pasos (ZIP descargable)

1. Descargá `WORKER-installer-v1.0.0.zip` desde GitHub Releases.
2. Descomprimí y ejecutá **doble clic en `scripts/instalar.command`**
   (si Gatekeeper lo bloquea: clic derecho → Abrir → Abrir).
3. `scripts/conectar.command` — pegá tu API key de FreeLLMAPI
   (http://127.0.0.1:3001 debe estar corriendo con modelos gratuitos).
4. `scripts/iniciar.command` — libera la parada de emergencia y carga `com.worker.agent` en launchd
   (WORKER arranca solo al iniciar sesión y se reinicia si cae).
5. Abrí http://127.0.0.1:8000 — el panel de control.

## Scripts

| Script | Acción |
|---|---|
| instalar.command | Instala en ~/WORKER + launchd. Preserva data/ y config.local.json |
| iniciar.command | Arranca WORKER (launchd) y libera la emergencia |
| detener.command | Detiene launchd y ACTIVA la parada de emergencia |
| actualizar.command | git pull (se conservan datos) o instrucciones ZIP |
| diagnostico.command | Diagnóstico completo: python, IA, puerto, launchd, disco |
| conectar.command | Configura la clave de FreeLLMAPI en config.local.json |
| pagos.command | Configura Stripe / Mercado Pago / PayPal en sandbox |

## Verificación
```bash
cd ~/WORKER
python3 -m worker.cli diagnose   # IA + cotizaciones + guardas
python3 -m worker.cli status     # progreso hacia USD 2.000
python3 -m pytest tests/ -q      # (requiere pytest: pip3 install pytest)
```

## Datos persistentes
`data/runtime.db` (SQLite) contiene memoria, oportunidades, propuestas, clientes,
contratos, ledger y actividad. `actualizar.command` nunca lo toca.
`config.local.json` guarda secretos locales y jamás se sube a GitHub.

## Desinstalar
```bash
launchctl unload ~/Library/LaunchAgents/com.worker.agent.plist
rm ~/Library/LaunchAgents/com.worker.agent.plist
rm -rf ~/WORKER
```
