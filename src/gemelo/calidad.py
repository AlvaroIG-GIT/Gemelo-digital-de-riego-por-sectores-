"""Calidad del dato (REQ-03 y REQ-06). Reglas del documento 03 (interfaces y catálogo de tags)."""
from __future__ import annotations
import math
from datetime import datetime, timedelta

OK, SATURADO, INVALIDO, SIN_DATO, SOSPECHOSO = "ok", "saturado", "invalido", "sin_dato", "sospechoso"
CALIDADES = (OK, SATURADO, INVALIDO, SIN_DATO, SOSPECHOSO)
UMBRAL_OBSOLETO = timedelta(minutes=30)   # REQ-06


def clasificar(valor_bruto):
    """Devuelve (valor_para_el_modelo, calidad) para una lectura de humedad.

    ok: entre 0 y 100. saturado: entre 100 y 115 (se recorta a 100).
    invalido: fuera de 0-115 (no se usa en el modelo). sin_dato: no hay lectura.
    """
    if valor_bruto is None or (isinstance(valor_bruto, float) and math.isnan(valor_bruto)):
        return None, SIN_DATO
    if valor_bruto < 0 or valor_bruto > 115:
        return None, INVALIDO
    if valor_bruto > 100:
        return 100.0, SATURADO
    return float(valor_bruto), OK


def calidad_por_antiguedad(calidad: str, ultima_lectura: datetime | None, ahora: datetime) -> str:
    """REQ-06: si pasan más de 30 min sin lectura, el tag pasa a sin_dato."""
    if ultima_lectura is None or ahora - ultima_lectura > UMBRAL_OBSOLETO:
        return SIN_DATO
    return calidad


def es_utilizable(calidad: str) -> bool:
    """Solo las lecturas ok y saturado se usan para estimar y decidir (REQ-24)."""
    return calidad in (OK, SATURADO)
