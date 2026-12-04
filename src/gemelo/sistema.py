"""Ensamblado del sistema completo sobre un bus (en memoria para pruebas y demo local)."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from .bus import BusMemoria
from .conectores import ConectorMet, ConectorSim
from .datos import Serie, buscar_dataset
from .historico import Historico
from .maqueta import Maqueta
from .modelo import cargar_config
from .servicios import ServicioDecision, ServicioDiagnostico, ServicioModelo
from .simulador import Simulador


@dataclass
class Sistema:
    bus: BusMemoria
    maqueta: Maqueta
    simulador: Simulador
    conector: ConectorSim
    meteo: ConectorMet
    modelo: ServicioModelo
    diagnostico: ServicioDiagnostico
    decision: ServicioDecision
    series: dict
    historico: Historico | None = None

    def avanzar(self, pasos: int = 1) -> None:
        for _ in range(pasos):
            self.simulador.avanzar()


def crear_sistema(raiz, sectores, inicio: datetime, modo: str = "lazo_cerrado", limite_diario=None,
                  semilla: int = 1, guardar_registro: bool = True, ruta_historico=None) -> Sistema:
    raiz = Path(raiz)
    maqueta = Maqueta.cargar(raiz / "maqueta" / "maqueta.json")
    configs = {n: cargar_config(raiz / "cuaderno" / "salidas" / "parametros_gemelo.json", n) for n in sectores}
    series = {n: Serie.cargar(buscar_dataset(n, raiz)) for n in sectores}
    bus = BusMemoria(guardar_registro=guardar_registro)
    historico = Historico(bus, ruta_historico) if ruta_historico else None      # guarda en bruto antes de procesar
    # El orden de suscripción fija el orden de proceso dentro de un mismo instante simulado.
    conector = ConectorSim(bus, maqueta)
    meteo = ConectorMet(bus, series[sectores[0]])
    modelo = ServicioModelo(bus, maqueta, configs)
    diagnostico = ServicioDiagnostico(bus, maqueta, sectores)
    decision = ServicioDecision(bus, maqueta, configs, limite_diario)
    simulador = Simulador(bus, series, {n: c.parametros for n, c in configs.items()}, inicio, modo, semilla=semilla,
                          bandas={n: maqueta.sector(n).banda for n in sectores})
    return Sistema(bus, maqueta, simulador, conector, meteo, modelo, diagnostico, decision, series, historico)
