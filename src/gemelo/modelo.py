"""Modelo de humedad del sustrato (REQ-10, REQ-14, REQ-15). Misma ecuación que la ficha del cuaderno:

    th(t+1) = th - (k0 + k1*R/1000)*(th - thb)*dt + ki*u*(thi - th)*dt + r*P,   dt = 1/6 h

Los parámetros se leen de parametros_gemelo.json, nunca se escriben en el código (REQ-15).
"""
from __future__ import annotations
import json
from dataclasses import dataclass
from pathlib import Path

HORAS_MAX_SIN_LECTURA = 6.0   # REQ-14


@dataclass(frozen=True)
class Parametros:
    k0: float
    k1: float
    thb: float
    ki: float
    thi: float
    r: float


@dataclass(frozen=True)
class ConfigModelo:
    parametros: Parametros
    rango_validado: tuple


def cargar_config(ruta_json, sector: int) -> ConfigModelo:
    datos = json.loads(Path(ruta_json).read_text(encoding="utf-8"))
    s = datos["sectores"][str(sector)]
    p = s["parametros"]
    return ConfigModelo(Parametros(p["k0"], p["k1"], p["thb"], p["ki"], p["thi"], p["r"]),
                        (float(s["rango_validado"][0]), float(s["rango_validado"][1])))


def paso(th: float, u: float, rad: float, lluvia: float, p: Parametros) -> float:
    """Un paso de 10 min. u = fracción del intervalo con la válvula abierta (0-1)."""
    nuevo = (th - (p.k0 + p.k1 * rad / 1000.0) * (th - p.thb) / 6.0
             + p.ki * u * (p.thi - th) / 6.0 + p.r * lluvia)
    return min(100.0, max(0.0, nuevo))


def predecir(th0: float, u: list, rad: list, lluvia: list, p: Parametros) -> list:
    """Trayectoria de humedad tras cada paso de 10 min (misma longitud que las entradas)."""
    if not (len(u) == len(rad) == len(lluvia)):
        raise ValueError("u, rad y lluvia deben tener la misma longitud")
    th, salida = th0, []
    for ui, ri, pi in zip(u, rad, lluvia):
        th = paso(th, ui, ri, pi, p)
        salida.append(th)
    return salida


def validez(th: float, rango: tuple, horas_sin_lectura: float):
    """REQ-14: devuelve (True, '') o (False, motivo) si la estimación sale del rango validado
    o han pasado más de 6 h desde la última lectura de la sonda."""
    if horas_sin_lectura > HORAS_MAX_SIN_LECTURA:
        return False, f"más de {HORAS_MAX_SIN_LECTURA:g} h sin lectura de la sonda"
    if th < rango[0] or th > rango[1]:
        return False, f"humedad {th:.1f} fuera del rango validado {rango[0]:g}-{rango[1]:g}"
    return True, ""
