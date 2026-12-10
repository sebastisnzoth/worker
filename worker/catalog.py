"""Catálogo propio de servicios digitales de WORKER.

Precios autorizados previamente (política comercial): los agentes NO pueden
vender por debajo de `min_price_usd` ni ofrecer más descuento que
`max_discount_pct` sin autorización humana.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL_CATALOG = os.path.join(ROOT, "config.local.json")

DEFAULT_CATALOG = [
    {"key": "seo_articles_pack", "name": "Pack de 5 artículos SEO (800–1000 palabras)",
     "description": "Investigación de keywords, 5 artículos optimizados, entrega en MD/DOCX, 1 revisión.",
     "price_usd": 190, "min_price_usd": 150, "max_discount_pct": 10, "delivery_days": 5,
     "currency": "USD", "tags": ["contenido", "seo"]},
    {"key": "product_descriptions_30", "name": "30 descripciones de producto persuasivas",
     "description": "Descripciones originales para e-commerce (ES/PT/EN), tono de marca, 1 revisión.",
     "price_usd": 120, "min_price_usd": 95, "max_discount_pct": 10, "delivery_days": 3,
     "currency": "USD", "tags": ["copywriting", "ecommerce"]},
    {"key": "email_sequence_3", "name": "Secuencia de 3 emails de venta/bienvenida",
     "description": "Bienvenida + seguimiento + cierre, con A/B de asunto. ES/PT/EN.",
     "price_usd": 110, "min_price_usd": 90, "max_discount_pct": 10, "delivery_days": 2,
     "currency": "USD", "tags": ["email", "marketing"]},
    {"key": "csv_cleanup", "name": "Limpieza y normalización de datos (hasta 1000 filas)",
     "description": "Duplicados, formatos, reporte de consistencia, CSV/Excel final.",
     "price_usd": 90, "min_price_usd": 70, "max_discount_pct": 10, "delivery_days": 2,
     "currency": "USD", "tags": ["datos", "excel", "csv"]},
    {"key": "social_calendar_30", "name": "Calendario de contenido 30 días para redes",
     "description": "30 ideas con copy, gancho, CTA y hashtags; pilares de contenido; 1 revisión.",
     "price_usd": 150, "min_price_usd": 120, "max_discount_pct": 10, "delivery_days": 4,
     "currency": "USD", "tags": ["redes", "contenido"]},
    {"key": "landing_page_copy", "name": "Copy completo para landing page",
     "description": "Hero, beneficios, prueba social, oferta, FAQ y CTA. ES/PT/EN.",
     "price_usd": 160, "min_price_usd": 130, "max_discount_pct": 10, "delivery_days": 3,
     "currency": "USD", "tags": ["copywriting", "landing"]},
    {"key": "translation_technical", "name": "Traducción técnica EN/ES/PT (hasta 3000 palabras)",
     "description": "Borrador + revisión de terminología con glosario del cliente.",
     "price_usd": 140, "min_price_usd": 110, "max_discount_pct": 10, "delivery_days": 4,
     "currency": "USD", "tags": ["traducción"]},
    {"key": "virtual_assistant_month", "name": "Asistente virtual — 20h mensuales",
     "description": "Emails, agenda, archivos y soporte de chat. Primer mes con seguimiento bisemanal.",
     "price_usd": 240, "min_price_usd": 200, "max_discount_pct": 10, "delivery_days": 30,
     "currency": "USD", "tags": ["asistente", "soporte"]},
]


def load_catalog():
    catalog = list(DEFAULT_CATALOG)
    # Permite sobreescribir precios localmente (config.local.json), sin tocar el repo
    try:
        if os.path.exists(LOCAL_CATALOG):
            with open(LOCAL_CATALOG, "r", encoding="utf-8") as f:
                local = json.load(f)
            overrides = {item["key"]: item for item in (local.get("services_catalog") or [])
                         if isinstance(item, dict) and item.get("key")}
            catalog = [overrides.get(item["key"], item) for item in catalog]
    except Exception:
        pass
    return catalog


def find_service(key):
    for item in load_catalog():
        if item["key"] == key:
            return item
    return None


def public_list():
    """Lista pública para el portal (sin campos internos mínimos)."""
    return [{"key": i["key"], "name": i["name"], "description": i["description"],
             "price_usd": i["price_usd"], "delivery_days": i["delivery_days"],
             "currency": i.get("currency", "USD"), "tags": i.get("tags", [])}
            for i in load_catalog()]
