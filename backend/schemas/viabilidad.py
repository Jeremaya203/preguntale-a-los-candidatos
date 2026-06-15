"""
schemas/viabilidad.py
Modelos de datos para el análisis de viabilidad de propuestas presidenciales.
Cuatro dimensiones: fiscal, política, administrativa, judicial.
"""

from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Literal, List, Optional


VeredictoType = Literal["viable", "condicionada", "inviable", "sin_datos"]


class DimensionViabilidad(BaseModel):
    """
    Evaluación de una sola dimensión (fiscal, política, administrativa, judicial).
    """
    veredicto: VeredictoType = Field(
        description=(
            "viable: evidencia clara de factibilidad | "
            "condicionada: viable solo si se cumplen condiciones específicas | "
            "inviable: obstáculos estructurales en el corpus | "
            "sin_datos: corpus insuficiente para evaluar"
        )
    )
    justificacion: str = Field(
        description="Análisis fundamentado exclusivamente en fuentes del corpus"
    )
    fuentes_citadas: List[str] = Field(
        description="Nombres exactos de los documentos o fuentes usados"
    )
    condiciones: Optional[List[str]] = Field(
        default=None,
        description="Condiciones necesarias. Solo cuando veredicto='condicionada', null en caso contrario."
    )

    @field_validator("condiciones", mode="before")
    @classmethod
    def limpiar_condiciones(cls, v, info):
        """Normaliza condiciones: null si veredicto no es 'condicionada'."""
        veredicto = info.data.get("veredicto")
        if veredicto != "condicionada":
            return None
        if v == [] or v is None:
            return None
        return v


class AnalisisViabilidad(BaseModel):
    """
    Análisis completo de viabilidad de una propuesta presidencial.
    Generado por el LLM a partir del corpus RAG.
    """
    # Discriminador para el frontend: permite renderizar este payload como
    # ViabilidadCard en vez de un bubble de texto normal (tanto en la respuesta
    # de /api/viabilidad como en el redirect de /chat).
    tipo: Literal["viabilidad"] = Field(
        default="viabilidad",
        description="Marca la respuesta como análisis de viabilidad (para el frontend)."
    )
    propuesta_analizada: str = Field(
        description="Descripción breve de la propuesta evaluada"
    )
    candidato: str = Field(
        description="Nombre completo del candidato"
    )

    # — Cuatro dimensiones —
    fiscal: DimensionViabilidad = Field(
        description="¿Hay financiamiento? ¿Respeta la regla fiscal? (CARF, MFMP, DANE)"
    )
    politica: DimensionViabilidad = Field(
        description="¿Puede pasar por el Congreso? ¿Hay mayorías? (MOE, composición Congreso)"
    )
    administrativa: DimensionViabilidad = Field(
        description="¿Se puede implementar en 4 años? ¿Hay institucionalidad? (estado_colombiano.txt)"
    )
    judicial: DimensionViabilidad = Field(
        description="¿Es constitucional? ¿Hay jurisprudencia relevante? (CC, CE)"
    )

    # — Juicio global —
    veredicto_global: VeredictoType = Field(
        description=(
            "viable: 4 dimensiones viables | "
            "condicionada: ninguna inviable pero al menos una condicionada | "
            "inviable: al menos una dimensión es inviable | "
            "sin_datos: más de 2 dimensiones sin datos"
        )
    )
    resumen_ejecutivo: str = Field(
        description="2-3 oraciones en lenguaje ciudadano sobre la viabilidad general"
    )
    advertencias: List[str] = Field(
        description="Limitaciones del análisis: fecha de corte, supuestos, incertidumbres"
    )
    fecha_analisis: str = Field(
        description="Fecha ISO del análisis (YYYY-MM-DD)"
    )

    @model_validator(mode="after")
    def validar_veredicto_global(self):
        """
        Verifica consistencia entre dimensiones y veredicto global.
        Si hay inconsistencia, corrige el global basado en las dimensiones.
        """
        dimensiones = [self.fiscal, self.politica, self.administrativa, self.judicial]
        veredictos = [d.veredicto for d in dimensiones]

        sin_datos_count = veredictos.count("sin_datos")
        tiene_inviable = "inviable" in veredictos
        tiene_condicionada = "condicionada" in veredictos

        # Corrección automática si el LLM fue inconsistente
        if sin_datos_count > 2:
            self.veredicto_global = "sin_datos"
        elif tiene_inviable:
            self.veredicto_global = "inviable"
        elif tiene_condicionada:
            self.veredicto_global = "condicionada"
        elif all(v == "viable" for v in veredictos if v != "sin_datos"):
            self.veredicto_global = "viable"

        return self


class ViabilidadRequest(BaseModel):
    """Solicitud de análisis de viabilidad."""
    propuesta: str = Field(
        ...,
        min_length=10,
        max_length=500,
        description="La propuesta o pregunta de viabilidad a analizar",
        examples=[
            "¿Es viable la propuesta de renta básica universal de $500.000 mensuales?",
            "¿Puede Espriella reducir el impuesto de renta en su primer año?",
            "¿Qué tan viable es la reforma pensional de Cepeda?"
        ]
    )
    candidato: Literal["cepeda", "espriella"] = Field(
        ...,
        description="Candidato cuya propuesta se analiza"
    )
