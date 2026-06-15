"""
services/viabilidad_service.py

Servicio de análisis de viabilidad de propuestas presidenciales.
Orquesta la recuperación RAG (programa candidato + fuentes referencia)
y la llamada al LLM para producir un análisis estructurado.

INTEGRACIÓN CON EL PIPELINE EXISTENTE:
  Reutiliza el motor `HybridSearch` (BM25 + vectorial + RRF + cross-encoder) y el
  cliente `Groq` SÍNCRONO que ya viven como singletons en main.py. No crea ni un
  segundo cliente de ChromaDB ni un segundo cliente de Groq.

  `analizar()` es SÍNCRONO a propósito: tanto la búsqueda (CPU-bound) como la
  llamada a Groq son bloqueantes. El endpoint lo ejecuta vía run_in_threadpool
  para no bloquear el event loop, igual que /chat y /analyze.
"""

import json
import logging
from datetime import date
from typing import List

from groq import Groq

from search import HybridSearch
from schemas.viabilidad import (
    AnalisisViabilidad,
    DimensionViabilidad,
    ViabilidadRequest,
)
from prompts.viabilidad import VIABILIDAD_SYSTEM_PROMPT

logger = logging.getLogger("uvicorn.error")

# ── Constantes ──────────────────────────────────────────────────────────────

# Nombre completo para el prompt / la respuesta.
CANDIDATO_LABELS: dict[str, str] = {
    "cepeda": "Iván Cepeda Castro",
    "espriella": "Abelardo de la Espriella",
}

# Slug del corpus (campo `candidato` de la metadata). El `tipo` es siempre
# "candidato"; el candidato concreto se filtra con este slug. (El corpus NO usa
# tipos del estilo "candidato_cepeda".)
CANDIDATO_SLUGS: dict[str, str] = {
    "cepeda": "ivan-cepeda",
    "espriella": "abelardo",
}

DIMENSION_SIN_DATOS = DimensionViabilidad(
    veredicto="sin_datos",
    justificacion="No se encontraron fragmentos relevantes en el corpus para esta dimensión.",
    fuentes_citadas=[],
    condiciones=None,
)


# ── Servicio ─────────────────────────────────────────────────────────────────

class ViabilidadService:
    """
    Analiza la viabilidad de una propuesta presidencial en 4 dimensiones.

    Args:
        search_engine: Instancia compartida de HybridSearch (la de main.py).
        groq_client:   Cliente Groq SÍNCRONO compartido (la de main.py).
        model:         Modelo Groq (el GROQ_MODEL centralizado en main.py).
        n_propuesta:   Fragmentos a recuperar del programa del candidato.
        n_referencia:  Fragmentos a recuperar de fuentes institucionales.
    """

    def __init__(
        self,
        search_engine: HybridSearch,
        groq_client: Groq,
        model: str,
        n_propuesta: int = 5,
        n_referencia: int = 8,
    ):
        self.search = search_engine
        self.groq = groq_client
        self.model = model
        self.n_propuesta = n_propuesta
        self.n_referencia = n_referencia

    # ── Punto de entrada público (SÍNCRONO) ───────────────────────────────

    def analizar(self, request: ViabilidadRequest) -> AnalisisViabilidad:
        """
        Pipeline:
          1. Recupera fragmentos del programa oficial del candidato
          2. Recupera fuentes institucionales de referencia
          3. Construye contexto para el LLM
          4. Llama al LLM con JSON mode
          5. Parsea y valida la respuesta
        """
        candidato_key = request.candidato
        candidato_label = CANDIDATO_LABELS[candidato_key]

        logger.info(
            "Viabilidad | candidato=%s | propuesta=%s",
            candidato_key, request.propuesta[:80],
        )

        propuesta_chunks = self._retrieve_propuesta(request.propuesta, candidato_key)
        referencia_chunks = self._retrieve_referencia(request.propuesta)

        # Sin contexto → análisis vacío sin gastar una llamada al LLM.
        if not propuesta_chunks and not referencia_chunks:
            logger.warning("Viabilidad: sin fragmentos para la consulta.")
            return self._analisis_sin_datos(request.propuesta, candidato_label)

        context = self._build_context(propuesta_chunks, referencia_chunks, candidato_label)
        raw_json = self._call_llm(request.propuesta, candidato_label, context)
        return self._parse_response(raw_json)

    # ── Recuperación (vía HybridSearch existente) ─────────────────────────

    def _retrieve_propuesta(self, query: str, candidato_key: str) -> List[str]:
        """Fragmentos del programa oficial del candidato (tipo=candidato + slug)."""
        slug = CANDIDATO_SLUGS[candidato_key]
        try:
            results = self.search.search(
                query, top_k=self.n_propuesta, tipo="candidato", candidato=slug,
            )
            return self._enriquecer(results)
        except Exception as e:
            logger.error("Error recuperando propuesta [%s]: %s", slug, e)
            return []

    def _retrieve_referencia(self, query: str) -> List[str]:
        """
        Fuentes institucionales para contrastar (CARF, MFMP, DANE, OCDE, PND,
        estado_colombiano.txt…). Todas tienen tipo='referencia'.
        """
        try:
            results = self.search.search(
                query, top_k=self.n_referencia, tipo="referencia",
            )
            return self._enriquecer(results)
        except Exception as e:
            logger.error("Error recuperando referencias: %s", e)
            return []

    @staticmethod
    def _enriquecer(results: List[dict]) -> List[str]:
        """
        Antepone el nombre de la fuente a cada fragmento para que el LLM pueda
        citarla. HybridSearch.search() devuelve dicts con `title`/`source`/`text`.
        """
        enriched = []
        for r in results:
            fuente = r.get("title") or r.get("source") or "Fuente no especificada"
            enriched.append(f"[Fuente: {fuente}]\n{r.get('text', '')}")
        return enriched

    # ── Construcción de contexto ──────────────────────────────────────────

    def _build_context(
        self,
        propuesta_chunks: List[str],
        referencia_chunks: List[str],
        candidato_label: str,
    ) -> str:
        partes = []
        if propuesta_chunks:
            partes.append(f"=== PROGRAMA OFICIAL DE {candidato_label.upper()} ===")
            partes.extend(propuesta_chunks)
        if referencia_chunks:
            partes.append("=== FUENTES INSTITUCIONALES DE REFERENCIA ===")
            partes.extend(referencia_chunks)
        return "\n\n---\n\n".join(partes)

    # ── Llamada al LLM (Groq SÍNCRONO) ────────────────────────────────────

    def _call_llm(self, propuesta: str, candidato_label: str, context: str) -> str:
        """Groq con JSON mode y temperatura baja (análisis factual, no creativo)."""
        user_message = (
            f"Analiza la viabilidad de la siguiente propuesta de {candidato_label}:\n\n"
            f"PROPUESTA: {propuesta}\n\n"
            f"CONTEXTO DEL CORPUS:\n{context}\n\n"
            "Responde ÚNICAMENTE con el JSON del análisis de viabilidad. Sin texto adicional."
        )

        response = self.groq.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": VIABILIDAD_SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
            max_tokens=2000,
        )
        return response.choices[0].message.content

    # ── Parseo y validación ───────────────────────────────────────────────

    def _parse_response(self, raw_json: str) -> AnalisisViabilidad:
        """
        Parsea el JSON del LLM y lo valida con Pydantic. El model_validator del
        schema corrige inconsistencias del veredicto global.
        """
        try:
            cleaned = raw_json.strip().removeprefix("```json").removesuffix("```").strip()
            data = json.loads(cleaned)
            data["fecha_analisis"] = str(date.today())
            return AnalisisViabilidad(**data)
        except json.JSONDecodeError as e:
            logger.error("JSON inválido del LLM: %s\nRaw: %s", e, raw_json[:500])
            raise ValueError(f"El modelo retornó un JSON malformado: {e}")
        except Exception as e:
            logger.error("Error validando respuesta: %s\nRaw: %s", e, raw_json[:500])
            raise ValueError(f"Error al validar el análisis de viabilidad: {e}")

    # ── Fallback ──────────────────────────────────────────────────────────

    def _analisis_sin_datos(self, propuesta: str, candidato_label: str) -> AnalisisViabilidad:
        """Análisis vacío cuando no hay fragmentos en el corpus."""
        return AnalisisViabilidad(
            propuesta_analizada=propuesta,
            candidato=candidato_label,
            fiscal=DIMENSION_SIN_DATOS,
            politica=DIMENSION_SIN_DATOS,
            administrativa=DIMENSION_SIN_DATOS,
            judicial=DIMENSION_SIN_DATOS,
            veredicto_global="sin_datos",
            resumen_ejecutivo=(
                "El corpus no contiene información suficiente para analizar esta propuesta. "
                "Considera indexar fuentes adicionales o reformular la consulta."
            ),
            advertencias=[
                "No se encontraron fragmentos relevantes en el corpus para esta consulta.",
                "Verifica que el indexer procesó correctamente los documentos del candidato.",
            ],
            fecha_analisis=str(date.today()),
        )
