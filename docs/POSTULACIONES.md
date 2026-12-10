# Postulaciones reales — qué integra WORKER, qué no, y por qué

> Verificado contra documentación oficial y fuentes públicas el **2026-12-10**.
> Regla permanente: **una postulación cuenta como enviada únicamente con evidencia externa
> verificable** (bid id de Freelancer o Message-ID del correo). Nada más cuenta.
> Restricciones de plataforma se respetan siempre; donde no hay vía oficial, se postula a mano.

## Resumen ejecutivo

| Plataforma | Vía permitida por WORKER | Estado | Evidencia |
|---|---|---|---|
| **Freelancer.com** | API oficial (`POST /api/projects/0.1/bids/`) con aprobación humana | ✅ Integrado (v1.2.3) — requiere tu token | bid id (`external_id`) |
| **HUNTER captación directa** (email 1:1 a leads con email real de OSM) | Canal propio, etiqueta IMAP WORKERIA | ✅ Integrado (v1.2.2) — requiere tu app password | Message-ID (`outreach_log`) |
| Upwork | ❌ Sin API de postulación (verificado) — manual asistida | ⚠️ Pendiente de que tu cuenta sea elegible | nunca automática |
| PeoplePerHour | ❌ Sin API oficial — manual (15 propuestas gratis/mes) | ⚠️ Manual | nunca automática |
| Guru.com | ❌ Sin API pública de escritura — manual | ⚠️ Manual | nunca automática |
| Workana | ❌ Sin API pública/permitida — manual | ⚠️ Manual | nunca automática |
| Remote OK / Remotive / Arbeitnow / We Work Remotely | No son plataformas de puja: postulación = formulario externo del empleador | ⚠️ Manual (drafts de WORKER + link directo) | nunca automática |
| Fiverr | ❌ Sin API de postulación a briefs | ⚠️ Manual | nunca automática |

**Lo que WORKER hace hoy de forma autónoma (con aprobación humana donde corresponde):**
buscar → evaluar → redactar → **enviar (con evidencia)** → negociar → contrato → producción → entrega → cobrar.
**Lo que nunca hará:** postular por vías no autorizadas, evadir ToS, inventar identidades o métricas.

---

## 1. Freelancer.com — la vía oficial que sí funciona

**Por qué es la única plataforma de puja con API oficial abierta a cuentas nuevas:**
cuenta gratuita, pujas gratis limitadas por membresía (free tier mensual), sandbox gratuito,
y la API pública documentada (developers.freelancer.com). Upwork exige $25k+ en ganancias
de por vida y 90% JSS para credenciales API — no aplica a una cuenta nueva. Freelancer no.

### Cómo crear la cuenta
1. Registrate gratis en https://www.freelancer.com (email, nombre real, contraseña).
   - **No inventes identidad**: usa tu nombre y tu perfil — WORKER no crea perfiles falsos.
2. Completá el perfil (foto, título, habilidades, portafolio). Sin perfil completo, las pujas no compiten.
3. Verificá el email y, si la cuenta lo pide, el teléfono/identidad (obligatorio para cobrar).

### Cómo obtener credenciales (una vez)
1. **Sandbox (probar sin tocar producción)**: https://accounts.freelancer-sandbox.com/settings/develop
   → "Create Personal Access Token" (scopes: `basic`, `fln:user_information`, `fln:project_manage`).
   Cuenta sandbox separada de la de producción.
2. **Producción**: https://accounts.freelancer.com/settings/develop → mismo proceso.
   El token personal vence ~30 días (hay que renovarlo; no auto-renovable en WORKER).
   **Alternativa para apps**: OAuth2 app (id+secret) con redirect — WORKER usa PAT por simplicidad.
3. Guardá el token SOLO en `config.local.json` (gitignored) o variable de entorno:

```json
{
  "platforms": {
    "freelancer": {
      "enabled": true,
      "api_key": "TU_TOKEN_PERSONAL",
      "sandbox": true
    }
  },
  "bidding": { "enabled": true, "live": false, "daily_cap": 5 }
}
```

(o `WORKER_FREELANCER_TOKEN` como variable de entorno del shell / launchd.)

### Cómo WORKER envía postulaciones
1. SCOUT busca proyectos activos vía `GET /projects/0.1/projects/active` (fuentes con token;
   sin token no hay datos inventados — reporta el bloqueo).
2. ANALYST puntúa (0–100) y SALES redacta la propuesta (IA o plantilla marcada).
3. **Vos aprobás** en el panel (botón *Aprobar* en la propuesta) o por CLI
   (`python3 agent.py bid <opportunity_id> --proposal-id <id>`).
4. La aprobación ejecuta `POST /projects/0.1/bids/` con header oficial
   `Freelancer-OAuth-V1: <token>` y body `{project_id, bidder_id, amount, period,
   milestone_percentage, description}`.
5. **Evidencia**: el `bid id` devuelto se guarda en `proposals.external_id` + `bid_meta`.
   Sin ese id no hay postulación. Ante error/timeout/5xx → status `uncertain`,
   **jamás reintento automático** (revisar la plataforma antes de repetir).
6. `bidding.live=false` (default): dry-run total, solo muestra el payload. `sandbox=true`
   (default en config.json): la puja va al sandbox y NO llega a clientes reales.
   Poné ambos en `false`/`true` solo cuando auditemos la primera puja juntos.

### Topes y costos
- **Gratis**: las pujas de membresía (el cupo mensual depende del nivel; `/self` puede
  reportar `bids_remaining`). WORKER 1.2.3 muestra el entorno y el cupo en ACTIVAR y en el panel.
- **No gratis**: pujas adicionales. WORKER **nunca compra** pujas (USD 0) — al agotarse el cupo, para.
- Tope operativo: `bidding.daily_cap` (default 5/día) además del cupo de la membresía.
- Header/endpoints verificados contra el SDK oficial `freelancer/freelancer-sdk-python`.

### Cómo recibir respuestas y conseguir contratos
- Freelancer notifica por email/notifications cuando el cliente acepta o puja. Las
  respuestas **no llegan hoy al hilo WORKERIA** (son de la plataforma, no de sebastianzoth@gmail.com):
  revisar notifications de Freelancer (o su email de cuenta). Límite honesto documentado.
- Si el cliente acepta tu bid: Milestone/contrato creado en Freelancer → el pedido/contrato
  se registra en WORKER (botón *Cliente aceptó* en la propuesta) → producción.

### Cómo entregar y cobrar
- Entrega: por la plataforma (archivos vía chat/milestone) o link privado WORKER
  (`/deliver/<token>`) con registro en `deliveries`.
- Cobro: **milestone** en Freelancer (el cliente deposita, vos entregás y liberás el
  milestone) → saldo llega a tu cuenta Freelancer → **retirás vos** (banco/PayPal) desde la
  plataforma. WORKER nunca retira ni mueve fondos: solo registra el ingreso verificado en el ledger.

### Riesgo ToS — leído y asumido
Los docs de Freelancer listan "Automatic Bidders" como integración prohibida, con excepciones
a veces para herramientas internas. Decisión de diseño de WORKER:
**nunca postula sin tu aprobación explícita** (panel/CLI), volumen bajo, cupo diario, y
sandbox por defecto. No es un autobidder ciego — es un asistente con aprobación humana y evidencia.

---

## 2. Upwork — NO es viable por API (verificado)

- El API público oficial (GraphQL, `https://api.upwork.com/graphql`, OAuth2) **no tiene
  mutación para enviar propuestas** — solo lectura (búsqueda, perfiles, mensajes de contratos ya
  existentes). Los Connects se gastan solo desde la UI. (Fuentes: Upwork Developers, gigradar.io
  2026-08, api-evangelist/upwork, getmany.com 2025-12.)
- Para crear credenciales API: cuenta verificada (nombre/dirección/foto/método de pago/identidad)
  con **≥ USD 25.000 de ganancias o gasto de por vida y Job Success Score ≥ 90%**, y revisión de Upwork.
- Automatizar postulaciones (bots, browser automation, extensiones) viola sus términos →
  suspensión permanente de la cuenta. Los "auto-apply" de terceros dependen de huecos de
  "Business Manager" y ToS grises, cuestan dinero y violan nuestras restricciones (USD 0, sin evasión).

**Lo que WORKER hace con Upwork:** el conector de búsqueda trae oportunidades y SALES redacta
la propuesta; **la postulación es manual** (abrís el link, pegás el texto). Sin token no hay
datos inventados. Cuando tu cuenta alcance elegibilidad, la vía será OAuth + revisión de Upwork, nunca scraping.

---

## 3. PeoplePerHour — sin API oficial

- Sin API pública para postular (verificado 2026-10: no hay developer docs ni endpoint de propuestas).
- 15 propuestas gratis por mes (1 crédito c/u; adicionales de pago). Trial de 3 meses (2 proyectos, 4★).
- Las "APIs" de terceros (Cotlet, Parse) son servicios no oficiales previo signup, contra sus
  términos; costos; descartados.

**Lo que WORKER hace:** drafts listos para pegar + link directo. Postulación manual.

## 4. Guru.com — sin API pública de escritura

- Sus "APIs" públicas no exponen envío de cotizaciones; los bids se acreditan según membresía
  (mensual, con rollover según plan) y las adicionales cuestan dinero. Las APIs de terceros son
  scrapers de pago (Apify/ReefAPI), no canal oficial. Ambos caminos descartados.

**Lo que WORKER hace:** drafts + postulación manual.

## 5. Workana — sin API permitida

- Sin API pública/OAuth aprobado para postular. El conector queda en **deshabilitado real**:
  nunca auto-postula. Drafts + postulación manual en workana.com.

## 6. Job boards (Remote OK, Remotive, Arbeitnow, We Work Remotely)

- No son plataformas de puja: "postular" exige formulario externo del empleador (ATS) o email.
  No hay API de postulación ni evidencia verificable uniforme; automatizar formularios arbitrarios
  rompe ToS ajenos y no deja rastro auditable.

**Lo que WORKER hace:** encuentra y evalúa; vos postulás con el draft (un click menos, no cero).

## 7. Fiverr — sin API de postulación

- "Briefs"/ofertas de Fiverr Business no tienen API pública de aplicación. Manual.

---

## Cómo activar Freelancer en tu Mac (de cero a 1ª puja)

```bash
# 1. Cuenta + token sandbox (probá acá primero)
#    https://accounts.freelancer-sandbox.com/settings/develop → PAT (scopes basic, fln:user_information, fln:project_manage)

# 2. En ~/WORKER/config.local.json:
{
  "platforms": { "freelancer": { "enabled": true, "api_key": "TOKEN", "sandbox": true } },
  "bidding":   { "enabled": true, "live": false }
}

# 3. Verificación
python3 agent.py diagnose        # token válido? entorno?
python3 agent.py funnel          # bloqueos y evidencia
python3 agent.py search          # proyectos reales (sandbox)

# 4. Primera puja de PRUEBA (sandbox, sin clientes reales)
python3 agent.py bid <opportunity_id> --proposal-id <id>   # dry-run
#    revisar payload → poner live=true → repetir → revisar en el panel sandbox

# 5. Producción: token de https://accounts.freelancer.com/settings/develop
#    "sandbox": false — y recién ahí las pujas llegan a clientes reales
```

## Criterio de aceptación (panel y CLI)

| Métrica | Dónde se ve | Fuente |
|---|---|---|
| Proyectos encontrados | Funnel · `fnFound` | `opportunities` |
| Postulaciones enviadas | Funnel · `fnBids` | `proposals` con `external_id` (bid id) + fuente freelancer |
| Propuestas email enviadas | Funnel · `fnEmail` | `proposals` con Message-ID |
| Clientes contactados | Funnel · `fnContacted` | `outreach_log status='sent'` |
| Respuestas recibidas | Funnel · `fnReplies` | `negotiations` (etiqueta IMAP WORKERIA) |
| Contratos conseguidos | Funnel · `fnContracts` | `contracts` |
| Trabajos completados | Funnel · `fnJobs` | `contracts delivered/paid` + `orders completed` |
| Entregas efectivas | Funnel · `fnDeliveries` | `deliveries` |
| Cobrado REAL verificado | Funnel · `fnCollected` | `ledger verified=1 AND sandbox=0` |

Bloqueos y pendientes se muestran siempre; el éxito comercial **nunca** se declara con simulaciones.

## Estado honesto actual (2026-12-10)

- Freelancer está integrado **y probado con HTTP mockeado** (79/79 tests). La primera puja real
  (sandbox) la hace el dueño con su token: en este entorno no hay red saliente a freelancer.com.
- Upwork/PPH/Guru/Workana: **no integrados por diseño** (sin vía oficial) — no es un olvido, es una decisión.
- USD 0 cobrados. Ningún contrato conseguido hasta que una respuesta real lo pruebe.
