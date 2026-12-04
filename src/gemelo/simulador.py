"""Simulador del activo (REQ-01). Avanza el reloj simulado en pasos de 10 min y publica, por los topics
nativos `sim/...`, lo que haría el campo: humedad de las sondas, estado de las válvulas, clima y estado
del enlace. Permite inyectar fallos: corte de enlace y sonda atascada.

Dos modos:
- `reproduccion`: repite los datos reales del dataset. El riego que ordena el gemelo no cambia nada (lazo abierto).
- `lazo_cerrado`: una planta simulada, alimentada con el clima real del dataset y con parámetros distintos
  de los del modelo del gemelo, responde a las órdenes de riego (lazo cerrado).

La marca temporal es el tiempo simulado: se toma la hora local del dataset y se etiqueta como UTC (simplificación
de la demo, documentada en el documento 03).
"""
from __future__ import annotations
import random
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from .mensajes import formato_k
from .modelo import Parametros, paso

PASO = timedelta(minutes=10)


def iso(k: datetime) -> str:
    return formato_k(k.replace(tzinfo=timezone.utc))


def perturbar(p: Parametros) -> Parametros:
    """Parámetros de la planta simulada: distintos de los del modelo, para que el gemelo no 'acierte' por construcción."""
    return replace(p, k0=p.k0 * 1.15, k1=p.k1 * 1.10, thb=p.thb + 2.0, ki=p.ki * 0.90)


class Simulador:
    def __init__(self, bus, series: dict, parametros: dict, inicio: datetime, modo: str = "lazo_cerrado",
                 ruido: float = 0.6, semilla: int = 1, bandas: dict | None = None):
        if modo not in ("lazo_cerrado", "reproduccion"):
            raise ValueError("modo debe ser 'lazo_cerrado' o 'reproduccion'")
        self.bus, self.series, self.modo, self.ruido = bus, series, modo, ruido
        self.sectores = sorted(series)
        self.rng = random.Random(semilla)
        self.k = inicio - PASO
        self.enlace_caido = False
        self.atascadas: dict = {}                # sector -> valor congelado
        self.planta = {n: perturbar(parametros[n]) for n in self.sectores}
        self.th = {n: (series[n].primera_humedad(inicio) or 60.0) for n in self.sectores}
        self.pendiente_min = {n: 0.0 for n in self.sectores}
        self.u = {n: 0.0 for n in self.sectores}
        self._entradas_prev: dict = {}
        self._ultima_lectura: dict = {}
        # "Planta sombra": la misma planta regada con el riego real del dataset, para comparar con el gemelo.
        self.bandas = bandas or {}
        self.th_sombra = dict(self.th)
        self._prev_sombra: dict = {}
        self.stats = {n: dict(pasos=0, banda_gemelo=0, banda_real=0, min_gemelo=0.0, min_real=0.0) for n in self.sectores}
        self.ordenes_recibidas: list = []
        self.ordenes_perdidas: list = []
        bus.suscribir("sim/+/cmd", self._on_cmd, recibir_retenidos=False)
        bus.suscribir("sim/+/anular", self._on_anular, recibir_retenidos=False)

    # --- órdenes -----------------------------------------------------------------
    def _on_cmd(self, topic: str, payload: dict) -> None:
        n = int(topic.split("/")[1][1:])
        minutos = float(payload["minutos"])
        if self.enlace_caido:
            self.ordenes_perdidas.append((self.k, n, minutos))     # la orden no llega a la válvula
            return
        self.ordenes_recibidas.append((self.k, n, minutos))
        if self.modo == "lazo_cerrado":
            self.pendiente_min[n] += minutos

    def _on_anular(self, topic: str, payload: dict) -> None:
        if not self.enlace_caido:
            self.pendiente_min[int(topic.split("/")[1][1:])] = 0.0

    # --- fallos ------------------------------------------------------------------
    def cortar_enlace(self) -> None:
        self.enlace_caido = True
        self.bus.publicar("sim/sys/link", {"v": 0, "k": iso(self.k)}, retener=True)   # equivale al Last Will

    def restaurar_enlace(self) -> None:
        self.enlace_caido = False

    def atascar_sonda(self, n: int) -> None:
        self.atascadas[n] = self._ultima_lectura.get(n, self.th[n])

    def liberar_sonda(self, n: int) -> None:
        self.atascadas.pop(n, None)

    def _acumular(self, n: int, u_real: float) -> None:
        """Estadísticas de la comparación gemelo frente a riego real (se llama antes de decidir u del gemelo)."""
        st = self.stats[n]
        st["pasos"] += 1
        if n in self.bandas:
            lo, hi = self.bandas[n]
            st["banda_gemelo"] += lo <= self.th[n] <= hi
            st["banda_real"] += lo <= self.th_sombra[n] <= hi
        st["min_real"] += u_real * 10.0

    # --- avance ------------------------------------------------------------------
    @property
    def fin_de_datos(self) -> bool:
        return self.series[self.sectores[0]].fila(self.k + PASO) is None

    def avanzar(self) -> datetime:
        primero = not self._entradas_prev
        self.k += PASO
        k = self.k
        ref = self.series[self.sectores[0]].fila(k)
        if ref is None:
            raise StopIteration("fin de los datos")
        lecturas, vlv = {}, {}
        for n in self.sectores:
            fila = self.series[n].fila(k)
            if self.modo == "lazo_cerrado":
                if not primero:
                    u0, rad0, ll0 = self._entradas_prev[n]
                    self.th[n] = float(paso(self.th[n], u0, rad0, ll0, self.planta[n]))
                    us, rs, ls = self._prev_sombra[n]
                    self.th_sombra[n] = float(paso(self.th_sombra[n], us, rs, ls, self.planta[n]))
                self._prev_sombra[n] = (fila.u if fila else 0.0, ref.rad, ref.lluvia)
                self._acumular(n, fila.u if fila else 0.0)
                m = min(10.0, self.pendiente_min[n])
                self.pendiente_min[n] -= m
                self.u[n] = m / 10.0
                self.stats[n]["min_gemelo"] += m
                lectura = min(100.0, max(0.0, self.th[n] + self.rng.gauss(0, self.ruido)))
                lectura = round(lectura, 1)
            else:
                self.u[n] = fila.u if fila else 0.0
                lectura = fila.sm if (fila and fila.sm is not None) else None
            if n in self.atascadas:
                lectura = self.atascadas[n]
            elif lectura is not None:
                self._ultima_lectura[n] = lectura
            lecturas[n], vlv[n] = lectura, self.u[n]
            self._entradas_prev[n] = (self.u[n], ref.rad, ref.lluvia)

        if not self.enlace_caido:
            t = iso(k)
            self.bus.publicar("sim/sys/link", {"v": 1, "k": t}, retener=True)
            for nombre, valor in (("rad", ref.rad), ("t", ref.temp), ("rain", ref.lluvia)):
                self.bus.publicar(f"sim/wx/{nombre}", {"v": valor, "k": t}, retener=True)
            for n in self.sectores:
                if lecturas[n] is not None:
                    self.bus.publicar(f"sim/s{n}/sm", {"v": lecturas[n], "k": t}, retener=True)
                self.bus.publicar(f"sim/s{n}/vlv", {"v": vlv[n], "k": t}, retener=True)
        self.bus.publicar("sim/reloj", {"k": iso(k)}, retener=True)      # el reloj sigue aunque caiga el enlace
        return k
