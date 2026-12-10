"""Generación de entregables funcionales por WORKER.

Cada función produce un archivo real en data/deliverables/.
El contenido generado automáticamente es un BORRADOR DE TRABAJO que el
usuario (o QA) debe revisar — no se entrega al cliente sin revisión.
"""
import csv
import os
import re
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DELIVERABLES_DIR = os.path.join(ROOT, "data", "deliverables")


def _slug(text, max_len=48):
    s = re.sub(r"[^a-zA-Z0-9áéíóúñÁÉÍÓÚÑ ]+", "", str(text).lower())
    s = re.sub(r"\s+", "_", s).strip("_")
    return s[:max_len] or "entregable"


def _save(filename, content):
    os.makedirs(DELIVERABLES_DIR, exist_ok=True)
    path = os.path.join(DELIVERABLES_DIR, filename)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def article(topic, lang="es", words=800):
    headers = {
        "es": ("Introducción", "Puntos clave", "Conclusión",
               "Texto base generado automáticamente. Revisar tono, datos y fuentes antes de publicar."),
        "pt": ("Introdução", "Pontos principais", "Conclusão",
               "Texto base gerado automaticamente. Revisar tom, dados e fontes antes de publicar."),
        "en": ("Introduction", "Key points", "Conclusion",
               "Auto-generated base text. Review tone, data and sources before publishing."),
    }
    intro_h, key_h, concl_h, note = headers.get(lang, headers["es"])
    body = (
        f"# {topic}\n\n"
        f"## {intro_h}\n\n"
        f"{topic} — este artículo explica qué es, por qué importa y cómo aplicarlo con resultados medibles.\n\n"
        f"## {key_h}\n\n"
        f"1. **Contexto y definición** de {topic}.\n"
        f"2. **Beneficios concretos** y errores comunes a evitar.\n"
        f"3. **Paso a paso** para implementar en las próximas 2 semanas.\n"
        f"4. **Métricas**: cómo medir si funciona (tiempo, costo, conversión).\n\n"
        f"## {concl_h}\n\n"
        f"Con enfoque constante, {topic} se convierte en una ventaja competitiva. "
        f"Adaptar este borrador a la voz de marca del cliente antes de entregar.\n\n"
        f"---\n_{note} Objetivo: ~{words} palabras. Generado por WORKER el "
        f"{datetime.now().strftime('%Y-%m-%d %H:%M')}_\n"
    )
    return _save(f"articulo_{_slug(topic)}.md", body)


def product_descriptions(products, lang="es"):
    """products: lista de nombres/atributos. Genera descripciones persuasivas base."""
    lines = [f"# Descripciones de producto ({lang})\n"]
    for i, p in enumerate(products, 1):
        name = p if isinstance(p, str) else p.get("name", f"Producto {i}")
        attrs = "" if isinstance(p, str) else " · ".join(f"{k}: {v}" for k, v in p.items() if k != "name")
        lines.append(
            f"## {i}. {name}\n"
            f"{name}: calidad que se nota. {attrs} "
            f"Ideal para quienes buscan fiabilidad y buen precio.\n"
            f"Cómpralo con confianza — envío rápido y garantía.\n"
        )
    lines.append("\n---\n_Borrador automático de WORKER. Ajustar tono por marca antes de publicar._\n")
    return _save(f"descripciones_{_slug('_'.join(str(p) for p in products[:3]))}.md", "\n".join(lines))


def email_sequence(context="bienvenida", lang="es"):
    templates = {
        "es": [
            ("Bienvenida", "Hola [NOMBRE], gracias por tu interés en [PRODUCTO]. Aquí va lo prometido: [VALOR]. Cualquier duda, respondé este email."),
            ("Seguimiento día 3", "Hola [NOMBRE], ¿pudiste revisar [MATERIAL]? Esta semana muchos clientes lograron [RESULTADO] con [PRODUCTO]. ¿Coordinamos 15 minutos?"),
            ("Cierre día 7", "Hola [NOMBRE], último recordatorio: [OFERTA] vence el [FECHA]. Si no es para vos, ningún problema — avisame y te doy de baja."),
        ],
        "pt": [
            ("Boas-vindas", "Olá [NOME], obrigado pelo interesse em [PRODUTO]. Aqui está o prometido: [VALOR]. Qualquer dúvida, responda este email."),
            ("Follow-up dia 3", "Olá [NOME], conseguiu ver [MATERIAL]? Esta semana vários clientes conseguiram [RESULTADO]. Podemos marcar 15 minutos?"),
            ("Fechamento dia 7", "Olá [NOME], último lembrete: [OFERTA] vence em [DATA]. Se não for para você, sem problema — me avise e cancelo."),
        ],
        "en": [
            ("Welcome", "Hi [NAME], thanks for your interest in [PRODUCT]. Here is what you asked for: [VALUE]. Any questions, just reply."),
            ("Day 3 follow-up", "Hi [NAME], did you get a chance to review [MATERIAL]? This week several customers achieved [RESULT]. 15-minute call?"),
            ("Day 7 close", "Hi [NAME], final reminder: [OFFER] ends on [DATE]. If it's not for you, no problem — let me know and I'll unsubscribe you."),
        ],
    }
    seq = templates.get(lang, templates["es"])
    body = f"# Secuencia de emails — {context} ({lang})\n\n"
    for subject, text in seq:
        body += f"## Email: {subject}\nAsunto: {subject}\n\n{text}\n\n"
    body += "---\n_Borrador automático de WORKER. Personalizar variables [ENTRE CORCHETES] antes de enviar._\n"
    return _save(f"emails_{_slug(context)}_{lang}.md", body)


def clean_csv(csv_path):
    """Limpieza real: elimina filas vacías y duplicados exactos; reporte de cambios."""
    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    if not rows:
        raise ValueError("CSV vacío")
    header, data = rows[0], rows[1:]
    seen, cleaned = set(), []
    empties = 0
    for r in data:
        if not any(c.strip() for c in r):
            empties += 1
            continue
        key = tuple(c.strip() for c in r)
        if key in seen:
            continue
        seen.add(key)
        cleaned.append([c.strip() for c in r])
    out_csv = os.path.join(DELIVERABLES_DIR, f"limpio_{_slug(os.path.basename(csv_path))}.csv")
    os.makedirs(DELIVERABLES_DIR, exist_ok=True)
    with open(out_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(cleaned)
    report = (
        f"# Reporte de limpieza de datos\n\n"
        f"- Archivo original: {csv_path}\n"
        f"- Filas originales: {len(data)}\n"
        f"- Filas vacías eliminadas: {empties}\n"
        f"- Duplicados exactos eliminados: {len(data) - empties - len(cleaned)}\n"
        f"- Filas finales: {len(cleaned)}\n"
        f"- Columnas: {', '.join(header)}\n"
        f"- Archivo limpio: {out_csv}\n\n"
        f"_Nota: normalización de fechas/teléfonos requiere reglas por cliente._\n"
    )
    _save(f"reporte_limpieza_{_slug(os.path.basename(csv_path))}.md", report)
    return out_csv


def research_brief(topic, lang="es"):
    body = (
        f"# Brief de investigación — {topic}\n\n"
        f"## Objetivo\nReunir datos verificables sobre {topic} para decisión comercial.\n\n"
        f"## Estructura del informe entregable\n"
        f"1. Resumen ejecutivo (5 líneas)\n"
        f"2. Panorama del mercado y tamaño\n"
        f"3. Competidores directos (tabla: nombre, precio, diferencial)\n"
        f"4. Perfil del cliente objetivo\n"
        f"5. Fuentes consultadas (SIEMPRE con URL y fecha de consulta)\n"
        f"6. Recomendación y próximos pasos\n\n"
        f"## Regla de calidad\n"
        f"Ningún dato sin fuente. Las estimaciones se rotulan como tales.\n\n"
        f"_Plantilla estructurada por WORKER. El contenido real se completa con fuentes web verificadas._\n"
    )
    return _save(f"brief_{_slug(topic)}.md", body)


def social_calendar(brand="marca", days=30, lang="es"):
    lines = [f"# Calendario de contenidos — {brand} ({days} días, {lang})\n"]
    pillars = {
        "es": ["Educativo", "Detrás de cámaras", "Prueba social", "Oferta/CTA"],
        "pt": ["Educativo", "Bastidores", "Prova social", "Oferta/CTA"],
        "en": ["Educational", "Behind the scenes", "Social proof", "Offer/CTA"],
    }.get(lang, ["Educativo", "Detrás de cámaras", "Prueba social", "Oferta/CTA"])
    for day in range(1, days + 1):
        pillar = pillars[day % len(pillars)]
        lines.append(
            f"## Día {day} — {pillar}\n"
            f"- Gancho (3s): [pregunta/dato impactante]\n"
            f"- Desarrollo: 3 puntos de valor sobre {pillar.lower()}\n"
            f"- CTA: guardá / comentá / escribinos\n"
            f"- Hashtags: #{brand.replace(' ', '').lower()} #negocio #comunidad\n"
        )
    lines.append("\n_Borrador automático de WORKER. Ajustar a la voz de la marca antes de publicar._\n")
    return _save(f"calendario_{_slug(brand)}.md", "\n".join(lines))


def qa_review(deliverable_path, checks=None):
    """QA real: verifica que el archivo existe, no está vacío y cumple mínimos."""
    results = []
    ok = os.path.exists(deliverable_path)
    results.append(("existe el archivo", ok))
    if ok:
        with open(deliverable_path, "r", encoding="utf-8") as f:
            content = f.read()
        results.append(("no está vacío", len(content.strip()) > 50))
        results.append(("tiene estructura (encabezados)", "#" in content))
        results.append(("sin placeholders sin resolver críticos",
                        content.count("[PEGAR") == 0 and content.count("TODO") == 0))
    else:
        results.append(("no está vacío", False))
        results.append(("tiene estructura (encabezados)", False))
    passed = all(ok2 for _, ok2 in results)
    report = [f"# Reporte QA — {os.path.basename(deliverable_path)}\n"]
    for name, ok2 in results:
        report.append(f"- {'✅' if ok2 else '❌'} {name}")
    report.append(f"\nResultado: {'APROBADO' if passed else 'REQUIERE REVISIÓN'}")
    _save(f"qa_{_slug(os.path.basename(deliverable_path))}.md", "\n".join(report))
    return passed, results
