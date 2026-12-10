"""HUNTER — leads directos de negocios con necesidad digital VERIFICABLE.

Fuente: OpenStreetMap (Overpass API pública, sin clave, datos abiertos ODbL).
Criterio verificable: negocios listados en OSM SIN la etiqueta `website`
(o `contact:website`) → indicio objetivo de ausencia de sitio propio.
Cada lead lleva URL de evidencia (el propio elemento OSM + Overpass turbo).

No se envía nada todavía: los leads quedan en la tabla `leads` para
clasificación y, con tu aprobación, para outreach por correo autorizado.
"""
import json
import re
import urllib.parse
import urllib.request
import urllib.error
import time

from ..db import Database  # noqa: F401 (re-export para tests)

OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# Áreas típicas por defecto: Santa Catarina (Florianópolis) — ajustable en config: lead_area
DEFAULT_QUERY_AREA = "Florianópolis"

CATEGORIES = {
    "restaurant": "amenity=restaurant",
    "cafe": "amenity=cafe",
    "bar": "amenity=bar",
    "hotel": "tourism=hotel",
    "dentist": "amenity=dentist",
    "hairdresser": "shop=hairdresser",
    "beauty": "shop=beauty",
    "bakery": "shop=bakery",
    "butcher": "shop=butcher",
    "clothes": "shop=clothes",
    "mechanic": "shop=car_repair",
}


def _build_query(area_name, filters, limit):
    selectors = "\n".join(
        f'  node["{tag.split("=",1)[0]}"="{tag.split("=",1)[1]}"]["website" !~ "."]["contact:website" !~ "."](area.searchArea);'
        for tag in filters)
    return f"""[out:json][timeout:25];
area["name"="{area_name}"]["boundary"="administrative"]->.searchArea;
(
{selectors}
);
out center {int(limit)};
"""


def fetch_osm_leads(area=DEFAULT_QUERY_AREA, categories=None, limit=60, timeout=40):
    """Devuelve (leads, error). Sin red o error → ([], mensaje). Nunca inventa."""
    cats = categories or list(CATEGORIES)
    filters = [CATEGORIES[c] for c in cats if c in CATEGORIES]
    if not filters:
        return [], f"categorías desconocidas: {categories}"
    query = _build_query(area, filters, limit)
    data = urllib.parse.urlencode({"data": query}).encode("utf-8")
    req = urllib.request.Request(OVERPASS_URL, data=data, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    req.add_header("User-Agent", "WORKER/1.1 (+https://github.com/sebastisnzoth/worker)")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return [], f"overpass: HTTP {e.code} — {e.read().decode('utf-8', errors='replace')[:200]}"
    except Exception as e:
        return [], f"overpass: error de red — {e}"
    leads = []
    for el in payload.get("elements", []):
        tags = el.get("tags", {})
        name = tags.get("name")
        if not name:
            continue
        osm_url = f"https://www.openstreetmap.org/{el.get('type','node')}/{el.get('id')}"
        cat = None
        for k, v in CATEGORIES.items():
            tk, tv = v.split("=", 1)
            if tags.get(tk) == tv:
                cat = k
                break
        addr = " ".join(filter(None, [tags.get("addr:street"), tags.get("addr:housenumber")]))
        # Email SOLO si la etiqueta pública OSM lo declara (nunca inventado)
        email = (tags.get("contact:email") or tags.get("email") or tags.get("e-mail") or "").strip().lower()
        if email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            email = ""
        leads.append({
            "source": "osm",
            "ref": f"osm/{el.get('type','node')}/{el.get('id')}",
            "name": name[:200],
            "category": cat or "negocio",
            "phone": tags.get("contact:phone") or tags.get("phone"),
            "website": "",
            "email": email or None,
            "address": addr or None,
            "city": area,
            "lat": el.get("lat") or (el.get("center") or {}).get("lat"),
            "lon": el.get("lon") or (el.get("center") or {}).get("lon"),
            "evidence": osm_url,
            "digital_need": "sin_sitio_web",
        })
    return leads, None


def store_leads(db, leads):
    inserted = 0
    for lead in leads:
        try:
            db.execute(
                """INSERT OR IGNORE INTO leads
                   (source, ref, name, category, phone, website, address, city, lat, lon, evidence, digital_need, email)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (lead["source"], lead["ref"], lead["name"], lead["category"], lead["phone"],
                 lead["website"], lead["address"], lead["city"], lead["lat"], lead["lon"],
                 lead["evidence"], lead["digital_need"], lead.get("email")))
            inserted += 1
        except Exception:
            pass
    return inserted
