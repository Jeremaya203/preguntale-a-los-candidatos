"""
routers/viabilidad.py

Endpoint POST /api/viabilidad — analiza la viabilidad de una propuesta
presidencial en 4 dimensiones (fiscal, política, administrativa, judicial).

INTEGRACIÓN EN main.py:
  from routers.viabilidad import router as viabilidad_router, get_viabilidad_service
  app.dependency_overrides[get_viabilidad_service] = _provide_viabilidad_service
  app.include_router(viabilidad_router, dependencies=[Depends(guard)])

`get_viabilidad_service` es un *placeholder* que main.py SOBREESCRIBE vía
dependency_overrides para inyectar el servicio cableado con los singletons
existentes (HybridSearch + Groq). Así el router no importa a main.py (evita el
import circular) y no crea clientes propios.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from schemas.viabilidad import AnalisisViabilidad, ViabilidadRequest
from services.viabilidad_service import ViabilidadService

logger = logging.getLogger("uvicorn.error")

router = APIRouter(prefix="/api", tags=["viabilidad"])


# ── Dependencia (la inyecta main.py vía dependency_overrides) ────────────────

def get_viabilidad_service() -> ViabilidadService:
    """
    Placeholder. main.py lo sobreescribe con un provider que reutiliza el
    HybridSearch y el cliente Groq ya inicializados. Si esto se ejecuta tal cual,
    es que la sobreescritura no se registró.
    """
    raise HTTPException(
        status_code=503,
        detail="Servicio de viabilidad no inicializado (falta dependency_overrides en main.py).",
    )


# ── Endpoint ──────────────────────────────────────────────────────────────────

@router.post(
    "/viabilidad",
    response_model=AnalisisViabilidad,
    summary="Analiza la viabilidad de una propuesta presidencial",
    description="""
Evalúa una propuesta en cuatro dimensiones usando fuentes del corpus RAG:

- **Fiscal**: ¿Hay financiamiento? ¿Respeta la regla fiscal? (CARF, MFMP, DANE)
- **Política**: ¿Puede pasar por el Congreso? ¿Hay mayorías? (MOE)
- **Administrativa**: ¿Se puede implementar en 4 años? (estado_colombiano.txt)
- **Judicial**: ¿Es constitucional? ¿Hay jurisprudencia relevante? (CC)

Cada dimensión recibe un veredicto: `viable`, `condicionada`, `inviable`, o `sin_datos`.
El veredicto global se determina automáticamente a partir de las cuatro dimensiones.
    """,
    responses={
        200: {"description": "Análisis de viabilidad completado"},
        422: {"description": "El LLM retornó una respuesta inválida"},
        500: {"description": "Error interno del servidor"},
        503: {"description": "Motor de búsqueda aún no disponible"},
    },
)
async def analizar_viabilidad(
    request: ViabilidadRequest,
    service: ViabilidadService = Depends(get_viabilidad_service),
) -> AnalisisViabilidad:
    try:
        # El servicio es SÍNCRONO y bloqueante (búsqueda CPU-bound + Groq);
        # lo corremos en threadpool para no bloquear el event loop.
        return await run_in_threadpool(service.analizar, request)

    except ValueError as e:
        # Error de parsing/validación del LLM → 422
        logger.warning("Error de validación en viabilidad: %s", e)
        raise HTTPException(status_code=422, detail=str(e))

    except HTTPException:
        raise

    except Exception as e:
        logger.error("Error inesperado en /api/viabilidad: %s", e, exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Error interno al procesar el análisis de viabilidad.",
        )
