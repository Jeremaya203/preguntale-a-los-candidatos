"""
tests/test_viabilidad_schema.py

Valida que el schema Pydantic parsea correctamente respuestas del LLM.
Corre con: python -m pytest backend/tests/test_viabilidad_schema.py -v
O directamente: python backend/tests/test_viabilidad_schema.py
"""

import json
import sys
import os
# El backend corre con `backend/` en el sys.path (uvicorn main:app desde backend/),
# así que importamos en estilo plano. Añadimos backend/ (el padre de tests/).
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from schemas.viabilidad import AnalisisViabilidad, DimensionViabilidad

# ── Muestra realista de respuesta del LLM ───────────────────────────────────

SAMPLE_LLM_RESPONSE = {
    "propuesta_analizada": "Renta básica universal de $500.000 mensuales para hogares pobres",
    "candidato": "Iván Cepeda Castro",
    "fiscal": {
        "veredicto": "condicionada",
        "justificacion": (
            "El MFMP 2026 proyecta un espacio fiscal de $1,8 billones para nuevas "
            "iniciativas, insuficiente para el costo estimado de $12 billones anuales "
            "de una renta universal para 4 millones de hogares. El CARF advierte que "
            "superar el déficit estructural del 2,5% del PIB comprometería la calificación "
            "crediticia del país."
        ),
        "fuentes_citadas": ["MFMP 2026", "CARF Informe Q1 2026"],
        "condiciones": [
            "Reforma tributaria que genere al menos $10 billones adicionales",
            "Redireccionamiento de subsidios existentes (DAPRE, Min. Trabajo)",
        ]
    },
    "politica": {
        "veredicto": "inviable",
        "justificacion": (
            "Una renta universal requiere ley ordinaria y reforma tributaria, "
            "que necesita mayoría en Cámara y Senado. Según el análisis MOE de "
            "composición del Congreso 2026-2030, ningún candidato tiene garantizada "
            "dicha mayoría sin coaliciones amplias. Los bloques de centro-derecha "
            "han manifestado oposición a nuevas cargas tributarias."
        ),
        "fuentes_citadas": ["MOE Análisis Composición Congreso 2026"],
        "condiciones": None
    },
    "administrativa": {
        "veredicto": "condicionada",
        "justificacion": (
            "El ejecutivo puede diseñar el programa por decreto (como ocurrió con "
            "Ingreso Solidario en 2020), pero para hacerlo permanente requiere ley. "
            "El SISBEN IV tiene capacidad de focalización, pero la infraestructura "
            "de pagos masivos del Banco Agrario cubre solo ~2,1 millones de hogares "
            "actualmente (estado_colombiano.txt, Sección 6)."
        ),
        "fuentes_citadas": ["estado_colombiano.txt"],
        "condiciones": [
            "Expansión de capacidad del Banco Agrario o alianza con plataformas privadas",
            "Articulación con DNP para focalización SISBEN IV",
        ]
    },
    "judicial": {
        "veredicto": "viable",
        "justificacion": (
            "La Corte Constitucional ha avalado transferencias monetarias "
            "condicionadas en múltiples sentencias (T-298/2020, C-156/2021). "
            "El artículo 13 de la Constitución ampara medidas de discriminación "
            "positiva para grupos vulnerables. No se identifica jurisprudencia "
            "que bloquee este tipo de programa."
        ),
        "fuentes_citadas": ["Marco Constitucional Art. 1, 13, 48", "T-298/2020"],
        "condiciones": None
    },
    "veredicto_global": "inviable",
    "resumen_ejecutivo": (
        "La propuesta de renta básica enfrenta un bloqueo político estructural: "
        "requiere reforma tributaria de $10+ billones que no tiene mayorías en el "
        "Congreso actual. El costo supera el espacio fiscal disponible en el MFMP 2026 "
        "y la implementación en 4 años dependería de una infraestructura de pagos "
        "que hoy solo cubre un tercio de los beneficiarios potenciales."
    ),
    "advertencias": [
        "El análisis fiscal asume el precio del petróleo proyectado en el MFMP 2026 ($75/barril)",
        "La viabilidad política puede cambiar con negociaciones de coalición post-elección",
        "Fecha de corte del corpus: junio 2026",
    ],
    "fecha_analisis": "2026-06-15"
}


# ── Tests ─────────────────────────────────────────────────────────────────────

def test_schema_parsea_respuesta_completa():
    analisis = AnalisisViabilidad(**SAMPLE_LLM_RESPONSE)
    assert analisis.veredicto_global == "inviable"
    assert analisis.fiscal.veredicto == "condicionada"
    assert analisis.politica.veredicto == "inviable"
    assert analisis.administrativa.veredicto == "condicionada"
    assert analisis.judicial.veredicto == "viable"
    print("✅ Schema parsea respuesta completa correctamente")


def test_model_validator_corrige_veredicto_global():
    """El model_validator debe corregir el veredicto global si el LLM fue inconsistente."""
    data = dict(SAMPLE_LLM_RESPONSE)
    data["veredicto_global"] = "viable"  # Deliberadamente incorrecto
    analisis = AnalisisViabilidad(**data)
    # Debe corregir a "inviable" porque politica.veredicto = "inviable"
    assert analisis.veredicto_global == "inviable"
    print("✅ model_validator corrige veredicto global inconsistente")


def test_condiciones_se_nullifican_cuando_no_es_condicionada():
    """condiciones debe ser null cuando veredicto != 'condicionada'."""
    dim = DimensionViabilidad(
        veredicto="viable",
        justificacion="Test",
        fuentes_citadas=["Fuente A"],
        condiciones=["condición que no debería estar"]  # el validator debe nullificar
    )
    assert dim.condiciones is None
    print("✅ condiciones se nullifica correctamente para veredicto != 'condicionada'")


def test_condiciones_se_preservan_cuando_condicionada():
    """condiciones debe preservarse cuando veredicto == 'condicionada'."""
    dim = DimensionViabilidad(
        veredicto="condicionada",
        justificacion="Test condicionado",
        fuentes_citadas=["MFMP 2026"],
        condiciones=["Reforma tributaria aprobada"]
    )
    assert dim.condiciones == ["Reforma tributaria aprobada"]
    print("✅ condiciones se preservan cuando veredicto='condicionada'")


def test_analisis_sin_datos_es_valido():
    """Un análisis con todos sin_datos debe parsear correctamente."""
    data = {
        "propuesta_analizada": "Propuesta sin datos en corpus",
        "candidato": "Abelardo de la Espriella Osorio",
        "fiscal": {"veredicto": "sin_datos", "justificacion": "Sin datos", "fuentes_citadas": [], "condiciones": None},
        "politica": {"veredicto": "sin_datos", "justificacion": "Sin datos", "fuentes_citadas": [], "condiciones": None},
        "administrativa": {"veredicto": "sin_datos", "justificacion": "Sin datos", "fuentes_citadas": [], "condiciones": None},
        "judicial": {"veredicto": "sin_datos", "justificacion": "Sin datos", "fuentes_citadas": [], "condiciones": None},
        "veredicto_global": "sin_datos",
        "resumen_ejecutivo": "Sin información disponible.",
        "advertencias": ["Corpus insuficiente."],
        "fecha_analisis": "2026-06-15"
    }
    analisis = AnalisisViabilidad(**data)
    assert analisis.veredicto_global == "sin_datos"
    print("✅ Análisis 'sin_datos' es válido")


def test_json_roundtrip():
    """El schema debe sobrevivir un ciclo JSON completo (simula respuesta del LLM)."""
    original = AnalisisViabilidad(**SAMPLE_LLM_RESPONSE)
    json_str = original.model_dump_json()
    recovered = AnalisisViabilidad(**json.loads(json_str))
    assert recovered.veredicto_global == original.veredicto_global
    assert recovered.resumen_ejecutivo == original.resumen_ejecutivo
    print("✅ JSON roundtrip exitoso")


# ── Runner ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    tests = [
        test_schema_parsea_respuesta_completa,
        test_model_validator_corrige_veredicto_global,
        test_condiciones_se_nullifican_cuando_no_es_condicionada,
        test_condiciones_se_preservan_cuando_condicionada,
        test_analisis_sin_datos_es_valido,
        test_json_roundtrip,
    ]

    print("\n─── Tests de viabilidad_schema ───\n")
    passed = 0
    for test in tests:
        try:
            test()
            passed += 1
        except AssertionError as e:
            print(f"❌ {test.__name__}: {e}")
        except Exception as e:
            print(f"💥 {test.__name__}: {type(e).__name__}: {e}")

    print(f"\n{'─' * 34}")
    print(f"Resultado: {passed}/{len(tests)} tests pasaron\n")
