#!/usr/bin/env python3
"""
scraper_viabilidad.py
─────────────────────────────────────────────────────────────────────────────
Descarga análisis de VIABILIDAD de las propuestas presidenciales desde centros
de investigación y think tanks neutrales — NO columnistas de opinión, solo
producción verificable de centros académicos y económicos.

Salida → backend/documents/analisis-independientes/  (tipo=referencia)

Complementa a scraper_analisis.py (prensa general): este se enfoca en fuentes
técnicas de viabilidad fiscal/económica (Fedesarrollo, ANIF, Razón Pública, …).

IMPORTANTE: el contenido raspado NO está verificado. Revísalo (veracidad +
balance entre candidatos + relevancia) y borra lo que no sirva ANTES de indexar.

Uso (desde la raíz del repo o desde backend/):
  python backend/scraper_viabilidad.py

Dependencias: requests, beautifulsoup4
─────────────────────────────────────────────────────────────────────────────
"""

import os
import re
import time
import random
from datetime import datetime
from typing import Optional
from urllib.parse import urljoin, quote_plus

import requests
from bs4 import BeautifulSoup

# Este script vive en backend/; documents/ cuelga de aquí.
BASE_DIR      = os.path.dirname(os.path.abspath(__file__))
ANALISTAS_DIR = os.path.join(BASE_DIR, "documents", "analisis-independientes")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-CO,es;q=0.9",
}

# Solo centros de investigación con producción verificable.
# NO columnistas individuales, NO medios con sesgo conocido.
FUENTES_ANALISTAS = [
    {
        "nombre":  "Fedesarrollo",
        "nivel":   "Máxima — centro de investigación económica, centrista",
        "tipo":    "think_tank",
        "search_url":       "https://www.fedesarrollo.org.co/?s={query}",
        "result_selector":  "article a, h2 a, h3 a, .entry-title a",
        "content_selector": ".entry-content, article p, .post-content",
        "base_url":         "https://www.fedesarrollo.org.co",
        "max_articulos":    3,
        "terminos": [
            "programa gobierno Colombia 2026 viabilidad fiscal",
            "candidatos presidenciales propuestas economía",
        ],
    },
    {
        "nombre":  "Razón Pública",
        "nivel":   "Alta — análisis académico de políticas públicas",
        "tipo":    "think_tank",
        "search_url":       "https://razonpublica.com/?s={query}",
        "result_selector":  "article a, h2 a, .entry-title a",
        "content_selector": ".entry-content, article p",
        "base_url":         "https://razonpublica.com",
        "max_articulos":    4,
        "terminos": [
            "segunda vuelta presidencial Colombia 2026 análisis",
            "viabilidad propuestas candidatos presidenciales Colombia",
            "programa gobierno economía fiscal Colombia 2026",
        ],
    },
    {
        "nombre":  "ANIF",
        "nivel":   "Alta — análisis financiero y fiscal, sin agenda electoral",
        "tipo":    "think_tank",
        "search_url":       "https://www.anif.com.co/?s={query}",
        "result_selector":  "article a, h2 a, .entry-title a",
        "content_selector": ".entry-content, article p, .post-content",
        "base_url":         "https://www.anif.com.co",
        "max_articulos":    3,
        "terminos": [
            "elecciones Colombia 2026 análisis fiscal",
            "propuestas presidenciales Colombia sostenibilidad",
        ],
    },
    {
        "nombre":  "La Silla Vacía — Análisis",
        "nivel":   "Alta — piezas de análisis (no noticias)",
        "tipo":    "prensa_analitica",
        "search_url":       "https://lasillavacia.com/buscar/{query}/",
        "result_selector":  "article a, h2 a, h3 a",
        "content_selector": ".article-body, .entry-content, article p",
        "base_url":         "https://lasillavacia.com",
        "max_articulos":    3,
        "terminos": [
            "análisis programa gobierno segunda vuelta 2026",
            "viabilidad propuestas presidenciales Colombia fiscal",
        ],
    },
    {
        "nombre":  "El Espectador — Economía",
        "nivel":   "Media-alta — sección económica con análisis de policy",
        "tipo":    "prensa_analitica",
        "search_url":       "https://www.elespectador.com/buscador/?keyword={query}",
        "result_selector":  "article a, .Card-title a, h2 a",
        "content_selector": ".article-content, article p",
        "base_url":         "https://www.elespectador.com",
        "max_articulos":    3,
        "terminos": [
            "análisis económico candidatos presidenciales Colombia 2026",
            "propuestas fiscales segunda vuelta viabilidad economistas",
        ],
    },
]

# ─────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────

def esperar():
    time.sleep(random.uniform(2.0, 4.5))


def slugify(texto: str, max_len: int = 60) -> str:
    s = texto.lower()
    for a, b in (("á","a"),("à","a"),("ä","a"),("é","e"),("è","e"),("ë","e"),
                 ("í","i"),("ì","i"),("ï","i"),("ó","o"),("ò","o"),("ö","o"),
                 ("ú","u"),("ù","u"),("ü","u"),("ñ","n")):
        s = s.replace(a, b)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s[:max_len] or "articulo"


def get_page(url: str, timeout: int = 15) -> Optional[BeautifulSoup]:
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout)
        r.raise_for_status()
        return BeautifulSoup(r.text, "html.parser")
    except Exception as e:
        print(f"    ⚠️  No se pudo acceder: {url[:60]}... → {e}")
        return None


def limpiar(texto: str) -> str:
    return re.sub(r"\s+", " ", texto).strip()


def extraer_links(soup: BeautifulSoup, selector: str, base_url: str, max_n: int) -> list[dict]:
    links, seen = [], set()
    for a in soup.select(selector):
        href   = a.get("href", "")
        titulo = a.get_text(strip=True)
        if not href or not titulo or len(titulo) < 10:
            continue
        if href.startswith("/"):
            href = urljoin(base_url, href)
        if not href.startswith("http") or href in seen:
            continue
        seen.add(href)
        links.append({"url": href, "titulo": titulo})
        if len(links) >= max_n:
            break
    return links


def extraer_cuerpo(soup: BeautifulSoup, selector: str) -> str:
    bloques = soup.select(selector) or soup.find_all("p")
    return limpiar("\n".join(b.get_text() for b in bloques))


def scrape_articulos(fuente: dict, termino: str) -> list[dict]:
    url_busqueda = fuente["search_url"].format(query=quote_plus(termino))
    print(f"  🔍 [{fuente['nombre']}] '{termino[:50]}'")

    soup = get_page(url_busqueda)
    if not soup:
        return []
    esperar()

    links = extraer_links(soup, fuente["result_selector"], fuente["base_url"], fuente["max_articulos"])
    if not links:
        print("     ℹ️  Sin resultados")
        return []

    articulos = []
    for link in links:
        art_soup = get_page(link["url"])
        if not art_soup:
            esperar()
            continue
        texto = extraer_cuerpo(art_soup, fuente["content_selector"])
        if len(texto) < 150:
            esperar()
            continue
        articulos.append({
            "fuente":         fuente["nombre"],
            "nivel":          fuente["nivel"],
            "titulo":         link["titulo"],
            "url":            link["url"],
            "texto":          texto[:3000],
            "fecha_descarga": datetime.now().strftime("%Y-%m-%d"),
        })
        esperar()

    print(f"     ✅ {len(articulos)} artículo(s)")
    return articulos


def formato_analista(art: dict, fuente: dict) -> str:
    return (
        f"FUENTE: {art['fuente']}\n"
        f"TIPO_FUENTE: {fuente['tipo']}\n"
        f"NIVEL_NEUTRALIDAD: {art['nivel']}\n"
        f"FECHA_DESCARGA: {art['fecha_descarga']}\n"
        f"URL: {art['url']}\n"
        f"TITULAR: {art['titulo']}\n"
        f"TIPO: analisis_viabilidad\n"
        f"{'━'*60}\n\n"
        f"{art['texto']}\n"
    )


def scrape_analistas():
    print(f"\n{'━'*60}")
    print("  ANÁLISIS DE VIABILIDAD — analistas independientes")
    print(f"{'━'*60}")

    os.makedirs(ANALISTAS_DIR, exist_ok=True)

    total = 0
    for fuente in FUENTES_ANALISTAS:
        print(f"\n  📚 Fuente: {fuente['nombre']}")
        for termino in fuente["terminos"]:
            arts = scrape_articulos(fuente, termino)
            for art in arts:
                nombre_archivo = f"analista_{slugify(fuente['nombre'])}_{slugify(art['titulo'])}.txt"
                ruta = os.path.join(ANALISTAS_DIR, nombre_archivo)
                with open(ruta, "w", encoding="utf-8") as f:
                    f.write(formato_analista(art, fuente))
                print(f"  💾 {nombre_archivo}")
            total += len(arts)
            if arts:
                break  # un término exitoso por fuente es suficiente

    print(f"\n  📊 Total descargado: {total}")


def main():
    print("\n🗳️  scraper_viabilidad.py — análisis de viabilidad (Colombia 2026)")
    print("━" * 60)
    scrape_analistas()
    print("\n✅ Completado.")
    print("📋 Próximos pasos:")
    print("   1. Revisar lo descargado en backend/documents/analisis-independientes/")
    print("      (veracidad + balance entre candidatos + relevancia)")
    print("   2. Eliminar lo irrelevante, duplicado o no verificable")
    print("   3. Correr: python backend/indexer.py")


if __name__ == "__main__":
    main()
