"""Lectura de las series del dataset de Arnesano (capa `merged`, rejilla de 10 min)."""
from __future__ import annotations
import csv
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

FORMATO_TS = "%Y-%m-%d %H:%M:%S"
PASO = timedelta(minutes=10)


@dataclass(frozen=True)
class Fila:
    ts: datetime
    sm: float | None      # humedad del suelo (escala relativa 0-100); None si no hay lectura
    u: float              # fracción del intervalo con la válvula abierta (0-1), del riego real
    rad: float            # radiación directa, W/m2
    temp: float           # temperatura del aire, °C
    lluvia: float         # mm por intervalo de 10 min (el valor horario del dataset dividido entre 6)


def _num(texto: str, defecto=None):
    return float(texto) if texto not in ("", None) else defecto


class Serie:
    def __init__(self, filas: list):
        self.filas = filas
        self._indice = {f.ts: i for i, f in enumerate(filas)}

    @classmethod
    def cargar(cls, ruta) -> "Serie":
        filas = []
        with Path(ruta).open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                filas.append(Fila(
                    ts=datetime.strptime(r["ts"], FORMATO_TS), sm=_num(r["soil_moisture"]),
                    u=min(1.0, _num(r["irrigation_duration_minutes"], 0.0) / 10.0),
                    rad=_num(r["weather_radiation"], 0.0), temp=_num(r["weather_temp"], 0.0),
                    lluvia=_num(r["weather_rain"], 0.0) / 6.0))
        return cls(filas)

    def fila(self, ts: datetime):
        i = self._indice.get(ts)
        return None if i is None else self.filas[i]

    def primera_humedad(self, desde: datetime, horas: int = 48):
        """Primera lectura de humedad a partir de `desde` (para arrancar la planta simulada)."""
        i = self._indice.get(desde)
        if i is None:
            return None
        for f in self.filas[i:i + horas * 6]:
            if f.sm is not None:
                return min(100.0, f.sm)
        return None

    def meteo_desde(self, ts: datetime, n: int):
        """Listas (rad, temp, lluvia) de hasta n pasos a partir de ts."""
        i = self._indice.get(ts)
        if i is None:
            return [], [], []
        trozo = self.filas[i:i + n]
        return [f.rad for f in trozo], [f.temp for f in trozo], [f.lluvia for f in trozo]


def buscar_dataset(sector: int, raiz=None) -> Path:
    """Localiza dataset_zone_<sector>.csv en GEMELO_DATA, en <repo>/datos o en ./datos."""
    nombre = f"dataset_zone_{sector}.csv"
    bases = [os.environ.get("GEMELO_DATA"), Path(raiz) / "datos" if raiz else None, Path("datos"), Path(".")]
    for base in bases:
        if base and Path(base).exists():
            hit = sorted(Path(base).rglob(nombre))
            if hit:
                return hit[0]
    raise FileNotFoundError(f"No encuentro {nombre}. Colócalo en datos/ o define GEMELO_DATA.")
