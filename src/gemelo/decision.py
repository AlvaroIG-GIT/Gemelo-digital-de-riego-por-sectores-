"""Decisión de riego (REQ-17, 18, 19, 20 y 22)."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from .maqueta import Sector
from .modelo import Parametros, paso

HORAS_DECISION = (6, 9, 12, 15)
VENTANA = (6, 18)
PASOS_HORIZONTE = 18
MAX_PASOS_ORDEN = 6
MARGEN = 2.0


@dataclass(frozen=True)
class Prevision:
    rad: tuple
    lluvia: tuple


@dataclass
class Decision:
    sector: int
    k: datetime
    humedad_estimada: float
    minutos: int
    motivo: str
    anulada: bool = False


def es_hora_de_decision(ahora: datetime) -> bool:
    return ahora.minute == 0 and ahora.hour in HORAS_DECISION


def _humedad_a_3h(th: float, pasos_abiertos: int, prev: Prevision, p: Parametros) -> float:
    for j in range(PASOS_HORIZONTE):
        th = paso(th, 1.0 if j < pasos_abiertos else 0.0, prev.rad[j], prev.lluvia[j], p)
    return th


def decidir(sector: Sector, humedad_estimada: float, prev: Prevision, p: Parametros, ahora: datetime,
            minutos_hoy: int = 0, limite_diario: int | None = None) -> Decision:
    if len(prev.rad) < PASOS_HORIZONTE or len(prev.lluvia) < PASOS_HORIZONTE:
        raise ValueError("La previsión debe cubrir al menos 3 h (18 pasos de 10 min)")
    if not (VENTANA[0] <= ahora.hour < VENTANA[1]):
        return Decision(sector.numero, ahora, humedad_estimada, 0, "fuera de la ventana de riego 06:00-18:00")

    objetivo = sector.banda[0] + MARGEN
    n = 0
    while n < MAX_PASOS_ORDEN and _humedad_a_3h(humedad_estimada, n, prev, p) < objetivo:
        n += 1
    prevista = _humedad_a_3h(humedad_estimada, n, prev, p)
    if n == 0:
        motivo = f"sin riego: la humedad prevista a 3 h ({prevista:.1f}) supera {objetivo:.1f}"
    elif prevista < objetivo:
        motivo = f"máximo por orden: con 60 min la humedad prevista a 3 h es {prevista:.1f} (objetivo {objetivo:.1f})"
    else:
        motivo = f"{n * 10} min para dejar la humedad prevista a 3 h en {prevista:.1f} (objetivo {objetivo:.1f})"
    minutos = n * 10

    if limite_diario is not None:
        restante = max(0, limite_diario - minutos_hoy)
        if minutos > restante:
            minutos = restante
            motivo += f"; recortado a {minutos} min por el máximo diario de {limite_diario} min (acumulado hoy: {minutos_hoy} min)"
    return Decision(sector.numero, ahora, humedad_estimada, minutos, motivo)