# Portal comercial WORKER

## Qué es

Vitrina pública HTTPS con el catálogo de servicios del WORKER. Es **solo catálogo + formulario**:
no procesa pedidos, no cobra, no habla con tu base de datos. Toda la operación real ocurre dentro
de WORKER **en tu Mac** (SQLite local): pedidos, anticipos, producción, QA, entrega y cobros.

## Dos portales que no hay que confundir

| | Local (`/portal` en tu Mac) | Nube (estático, Vercel) |
|---|---|---|
| Archivo | `dashboard/portal.html` | `cloud/portal/index.html` |
| Qué hace | Catálogo + crea pedido contra tu servidor local (`/api/catalog`, `/api/portal/order`) | Catálogo publicado con HTTPS para clientes que aún no te conocen |
| Datos | SQLite local (`data/runtime.db`) | Ninguno: no hay backend, no hay base externa |
| Cobros | Stripe/Mercado Pago configurados en tu Mac | No cobra: el pedido se cierra por el canal de contacto que configures |

El panel, SQLite y FreeLLMAPI **nunca** se publican. Solo se publica `cloud/portal/index.html`.

## Contacto público

Hoy `CFG.contact_email` y `CFG.whatsapp` están **vacíos a propósito** en `cloud/portal/index.html`.
Hasta que configures un canal, el formulario muestra un resumen copiable del pedido
(no inventa emails ni números). Cuando definas tu canal público, se edita ese único bloque `CFG`
y se vuelve a desplegar.

## Costo y pasarelas

El portal publicado **no menciona links de pago**: el cobro lo emite tu Mac
(Stripe Checkout o Pix Mercado Pago, `data/runtime.db`) una vez que hay pedido confirmado.
Sin credenciales en tu Mac, el pedido queda `pending_payment` y tú decides.

## Cómo se despliega

Proyecto Vercel `worker-portal` (repo `sebastisnzoth/worker`, root `cloud/portal/`).
Cada push a la rama de trabajo dispara un deploy; el primero se promueve a producción.
No requiere Supabase ni ninguna base de datos externa.

## Reglas del pedido público

1. El catálogo publicado muestra **precio y plazo del catálogo**, nunca valores inventados.
2. El flujo de pago funciona solo con Stripe/Mercado Pago configurados en tu Mac;
   sin ellos no se genera ningún link de cobro.
3. Ningún dato del cliente se almacena en Vercel. Llega por tu canal de contacto y lo cargas
   con `python -m worker.cli portal-order …` (o el panel).
4. Producción y cobro siguen las mismas salvaguardas que el resto de WORKER:
   modo Supervisado por defecto, aprobación humana para contratos y pagos,
   verificación del depósito antes de producir y del saldo antes de entregar.

## Acceso público del alias (Vercel)

El proyecto Vercel `worker-portal` (plan Hobby) tiene **Vercel Authentication** activa por
defecto (`ssoProtection: all_except_custom_domains`): el alias `worker-portal-*.vercel.app`
responde con una pantalla de login aunque el deploy sea READY. Para que sea público:

1. Vercel → proyecto **worker-portal** → **Settings → Deployment Protection** →
   **Vercel Authentication → desactivar** (o limitar a Preview), o
2. **Settings → Domains** → agregar un dominio propio (la protección no aplica a dominios propios).

Nigún tool disponible puede alternar este ajuste por vos; es una acción del dueño en el panel.
El panel administrativo, SQLite y FreeLLMAPI nunca se publican en ningún caso.
