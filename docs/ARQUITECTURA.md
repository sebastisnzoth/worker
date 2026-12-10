# WORKER — Arquitectura

WORKER es una operación freelance autónoma y auditable. Todo pasa por una
SQLite local (`data/runtime.db`): memoria, cola de trabajos, pipeline
comercial y libro mayor.

```
                ┌────────────┐
                │    CEO     │  estrategia y prioridades
                └─────┬──────┘
                      │ encola
                      ▼
   ┌──────────────────────────────────────────┐
   │   COLA DE TRABAJOS (SQLite, prioridad)   │
   └──────────────────────────────────────────┘
                      │
     ┌────────┬───────┼───────┬─────────┬──────────┐
     ▼        ▼       ▼       ▼         ▼          ▼
  SCOUT   ANALYST   SALES   BUILDER  CREATIVE     QA
  busca   puntúa    propone produce   copies/     revisa
  fuentes  rentab.  ES/PT/EN entregables guiones   antes de entregar
     │        │       │       │         │          │
     └────────┴───┬───┴───────┴─────────┴──────────┘
                  ▼
   DELIVERY (entrega)  →  FINANCE (cobro/ledger)  →  SUPPORT (cliente)
      HUNTER  MAILER  NEGOTIATOR (venta directa y respuestas comerciales)
                      GUARDIAN vigila todo (permisos, emergencia, presupuesto, contratos)
```

## Componentes

| Módulo | Responsabilidad |
|---|---|
| `worker/db.py` | Esquema SQLite + WAL; memoria, cola, oportunidades, propuestas, clientes, contratos, ledger, webhooks, actividad, autorizaciones |
| `worker/security.py` | Guard: presupuesto USD 0, parada de emergencia, operaciones prohibidas (retiros/transferencias), límites de ejecución |
| `worker/llm.py` | Cliente FreeLLMAPI (compatible OpenAI) con autodetección de endpoint, Bearer auth, selección GRATUITA automática, circuit breaker y fallback FCC |
| `worker/rates.py` | USD→BRL/ARS vía Frankfurter (ECB), caché 12h, fallback rotulado NO VERIFICADO |
| `worker/search/` | Conectores reales: remoteok, remotive, arbeitnow, weworkremotely (APIs/RSS públicas); workana/upwork/freelancer con autorización |
| `worker/agents/` | Los 14 agentes especializados (incl. HUNTER, MAILER, NEGOTIATOR) |
| `worker/catalog.py` | Catálogo de servicios con precio fijo + piso de negociación |
| `worker/orders.py` | Pedidos del portal: pending_payment → anticipo → producción → saldo → completed/delivered |
| `worker/policy.py` | Contratos sobre `max_contract_usd` requieren autorización GUARDIAN |
| `worker/emailer.py` | Email 1:1 stdlib (smtplib/imaplib), dry-run por defecto, supresiones |
| `worker/negotiator.py` | Contrapropuestas con piso de precio; inputs no confiables delimitados |
| `worker/engine.py` | Ciclo CEO→agentes en cadena (buscar→evaluar→proponer), demonio persistente |
| `worker/payments.py` | Stripe + Mercado Pago (Pix) + PayPal: webhooks con firma, idempotencia, sin retiros |
| `worker/server.py` | Panel de control + API + webhooks |

## Ciclo de un ciclo autónomo

1. **GUARDIAN** audita (emergencia, presupuesto, autorizaciones).
2. **CEO** lee el estado real y encola (SCOUT si no hay nada nuevo; HUNTER si no hay leads; MAILER para revisar respuestas; ANALYST/SALES en cadena).
3. Los agentes vacían la cola. SCOUT inserta oportunidades de fuentes públicas (deduplicadas por `source_id` y por título entre fuentes); ANALYST les asigna score 0–100; SALES redacta propuestas **siempre en `pending_approval`**.
4. **FINANCE** consolida ingresos verificados vs pendientes y el progreso hacia USD 2.000.

## Reglas duras (no configurables en caliente)

- Ningún agente retira ni transfiere fondos (funciones inexistentes; GUARD las bloquea igualmente).
- Ninguna propuesta ni email se envía sin aprobación humana.
- Ningún ingreso se registra como cobrado sin `verified=1` (verificación con proveedor o confirmación del usuario).
- Presupuesto por defecto: **USD 0**.
