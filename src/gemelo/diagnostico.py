"""Diagnóstico de la sonda (REQ-23). Códigos del tag ARN.Sx.DIA: 0 correcta, 1 sospechosa, 2 sin dato.

Una sonda es sospechosa si su lectura difiere de la estimación del modelo más de 6 puntos durante
30 min, o permanece constante 2 h o más. Una lectura saturada (100) puede ser constante de forma
legítima, así que no cuenta para la regla de lectura constante.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timedelta
from .calidad import SATURADO, es_utilizable

CORRECTA, SOSPECHOSA, SIN_DATO = 0, 1, 2


@dataclass
class EstadoSonda:
    codigo: int
    motivo: str = ""


class DiagnosticoSonda:
    def __init__(self, desviacion: float = 6.0, tiempo_desviacion=timedelta(minutes=30),
                 tiempo_constante=timedelta(hours=2)):
        self.desviacion, self.tiempo_desviacion, self.tiempo_constante = desviacion, tiempo_desviacion, tiempo_constante
        self._desv_desde: datetime | None = None
        self._const_desde: datetime | None = None
        self._ultimo: float | None = None
        self._ultima_k: datetime | None = None

    def actualizar(self, k: datetime, lectura, estimacion: float, calidad: str) -> EstadoSonda:
        if lectura is None or not es_utilizable(calidad):
            return EstadoSonda(SIN_DATO, "sin lectura utilizable")

        # Desviación respecto al modelo
        if abs(lectura - estimacion) > self.desviacion:
            self._desv_desde = self._desv_desde or k
        else:
            self._desv_desde = None

        # Lectura constante
        if self._ultimo is not None and abs(lectura - self._ultimo) < 1e-9 and calidad != SATURADO:
            self._const_desde = self._const_desde or self._ultima_k
        else:
            self._const_desde = None
        self._ultimo, self._ultima_k = lectura, k

        if self._desv_desde and k - self._desv_desde >= self.tiempo_desviacion:
            return EstadoSonda(SOSPECHOSA, f"difiere del modelo más de {self.desviacion:g} puntos desde hace "
                                           f"{int((k - self._desv_desde).total_seconds() // 60)} min")
        if self._const_desde and k - self._const_desde >= self.tiempo_constante:
            return EstadoSonda(SOSPECHOSA, f"lectura constante desde hace "
                                           f"{int((k - self._const_desde).total_seconds() // 60)} min")
        return EstadoSonda(CORRECTA)
