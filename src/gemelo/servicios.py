"""Servicios del gemelo: modelo (REQ-10, 14), diagnóstico (REQ-23) y decisión (REQ-17 a 22, 24, 25).

Cada servicio solo habla por el bus. El reloj simulado llega por `arn/sys/reloj`, que sigue funcionando
aunque se corte el enlace con el activo.
"""
from __future__ import annotations
from datetime import timedelta
from . import calidad as cal
from . import decision as dec
from .diagnostico import CORRECTA, DiagnosticoSonda
from .maqueta import Maqueta
from .mensajes import crear, leer_k
from .modelo import paso, predecir, validez

PASO = timedelta(minutes=10)


def _n(parte: str) -> int:
    return int(parte[1:])


def _lista_prevision(prev: dict, nombre: str, k, cantidad: int):
    """Trozo de la previsión que empieza en k, o None si no cubre `cantidad` pasos."""
    if nombre not in prev:
        return None
    k0, valores = prev[nombre]
    i = round((k - k0).total_seconds() / 600)
    trozo = valores[i:i + cantidad] if i >= 0 else []
    return trozo if len(trozo) == cantidad else None


class ServicioModelo:
    def __init__(self, bus, maqueta: Maqueta, configs: dict):
        self.bus, self.maqueta, self.configs = bus, maqueta, configs
        self.sectores = sorted(configs)
        self.est = {n: None for n in self.sectores}
        self.ultima_lectura = {n: None for n in self.sectores}
        self.lectura = {n: None for n in self.sectores}
        self.vlv = {n: None for n in self.sectores}
        self.entradas_prev: dict = {}
        self.cmd_pendiente = {n: 0.0 for n in self.sectores}
        self.obs: dict = {}
        self.prev: dict = {}
        bus.suscribir("arn/+/sm", self._sm)
        bus.suscribir("arn/+/vlv", self._vlv)
        bus.suscribir("arn/+/cmd", self._cmd)
        bus.suscribir("arn/+/anular", self._anular)
        bus.suscribir("arn/wx/+", self._wx)
        bus.suscribir("arn/sys/reloj", self._reloj)

    def _anular(self, topic, p):
        n = _n(topic.split("/")[1])
        if n in self.cmd_pendiente:
            self.cmd_pendiente[n] = 0.0

    def _sm(self, topic, p):
        n = _n(topic.split("/")[1])
        if n in self.lectura:
            self.lectura[n] = (p["v"], p["q"], leer_k(p["k"]))

    def _vlv(self, topic, p):
        n = _n(topic.split("/")[1])
        if n in self.vlv:
            self.vlv[n] = (p["v"], leer_k(p["k"]))

    def _cmd(self, topic, p):
        n = _n(topic.split("/")[1])
        if n in self.cmd_pendiente:
            self.cmd_pendiente[n] += float(p["v"])

    def _wx(self, topic, p):
        nombre = topic.split("/")[2]
        if nombre.endswith("_fc"):
            self.prev[nombre[:-3]] = (leer_k(p["k"]), p["v"])
        else:
            self.obs[nombre] = (p["v"], leer_k(p["k"]))

    def _reloj(self, topic, p):
        k = leer_k(p["k"])
        for n in self.sectores:
            self._tick(n, k)

    def _meteo(self, nombre: str, k):
        if nombre in self.obs and self.obs[nombre][1] == k:
            return self.obs[nombre][0]
        lista = _lista_prevision(self.prev, nombre, k, 1)
        return lista[0] if lista else (self.obs[nombre][0] if nombre in self.obs else 0.0)

    def _u(self, n: int, k) -> float:
        m = min(10.0, self.cmd_pendiente[n])
        self.cmd_pendiente[n] -= m
        esperado = m / 10.0
        if self.vlv[n] and self.vlv[n][1] == k:
            return float(self.vlv[n][0])          # estado medido de la válvula
        return esperado                            # sin enlace: se asume que la orden se ejecuta

    def _tick(self, n: int, k) -> None:
        cfg = self.configs[n]
        p = cfg.parametros
        if self.est[n] is not None and n in self.entradas_prev:
            u, rad, ll = self.entradas_prev[n]
            self.est[n] = paso(self.est[n], u, rad, ll, p)
        lec = self.lectura[n]
        if lec and lec[2] == k and lec[0] is not None and cal.es_utilizable(lec[1]):
            self.est[n] = float(lec[0])
            self.ultima_lectura[n] = k
        rad, ll = self._meteo("rad", k), self._meteo("rain", k)
        self.entradas_prev[n] = (self._u(n, k), rad, ll)
        if self.est[n] is None:
            return
        ult = self.ultima_lectura[n]
        horas = (k - ult).total_seconds() / 3600 if ult else 99.0
        valido, motivo = validez(self.est[n], cfg.rango_validado, horas)
        self.bus.publicar(f"arn/s{n}/est", crear(self.maqueta.tag(n, "EST"), round(self.est[n], 3), cal.OK, k,
                                                  valido=valido, motivo=motivo), retener=True)
        pasos = 2 * dec.PASOS_HORIZONTE                                                   # 6 h
        rads = _lista_prevision(self.prev, "rad", k, pasos) or [rad] * pasos
        lls = _lista_prevision(self.prev, "rain", k, pasos) or [ll] * pasos
        tray = predecir(self.est[n], [0.0] * pasos, rads, lls, p)                         # sin riego
        previsiones = {"1h": round(tray[5], 2), "3h": round(tray[17], 2), "6h": round(tray[35], 2)}
        self.bus.publicar(f"arn/s{n}/pred3h", crear(self.maqueta.tag(n, "PRED3H"), round(tray[17], 3), cal.OK, k,
                                                     valido=valido, trayectoria=[round(x, 2) for x in tray[:18]],
                                                     previsiones=previsiones), retener=True)


class ServicioDiagnostico:
    def __init__(self, bus, maqueta: Maqueta, sectores):
        self.bus, self.maqueta = bus, maqueta
        self.diag = {n: DiagnosticoSonda() for n in sectores}
        self.est = {}
        self.codigo = {}
        bus.suscribir("arn/+/est", self._est)
        bus.suscribir("arn/+/sm", self._sm)

    def _est(self, topic, p):
        self.est[_n(topic.split("/")[1])] = p["v"]

    def _sm(self, topic, p):
        n = _n(topic.split("/")[1])
        if n not in self.diag:
            return
        k = leer_k(p["k"])
        q = cal.OK if p["q"] == cal.SOSPECHOSO else p["q"]       # se sigue evaluando la sonda ya marcada
        if p["v"] is None or not cal.es_utilizable(q):
            estado = self.diag[n].actualizar(k, None, 0.0, q)
        elif n in self.est:
            estado = self.diag[n].actualizar(k, p["v"], self.est[n], q)
        else:
            return
        if self.codigo.get(n) != estado.codigo:
            self.codigo[n] = estado.codigo
            self.bus.publicar(f"arn/s{n}/dia", crear(self.maqueta.tag(n, "DIA"), estado.codigo, cal.OK, k,
                                                      motivo=estado.motivo), retener=True)


class ServicioDecision:
    def __init__(self, bus, maqueta: Maqueta, configs: dict, limite_diario: int | None = None):
        self.bus, self.maqueta, self.configs, self.limite_diario = bus, maqueta, configs, limite_diario
        self.est: dict = {}
        self.prev: dict = {}
        self.minutos_hoy = {n: 0 for n in configs}
        self.decisiones: list = []
        bus.suscribir("arn/+/est", self._est)
        bus.suscribir("arn/+/anular", self._anular)
        bus.suscribir("arn/wx/+", self._wx)
        bus.suscribir("arn/sys/reloj", self._reloj)

    def _anular(self, topic, p):
        """REQ-20: el agricultor anula la última orden del sector."""
        n = _n(topic.split("/")[1])
        ultimas = [d for d in self.decisiones if d.sector == n and d.minutos > 0 and not d.anulada]
        if ultimas:
            ultimas[-1].anulada = True
            self.minutos_hoy[n] = max(0, self.minutos_hoy.get(n, 0) - ultimas[-1].minutos)

    def _est(self, topic, p):
        self.est[_n(topic.split("/")[1])] = (p["v"], leer_k(p["k"]), p.get("valido", True), p.get("motivo", ""))

    def _wx(self, topic, p):
        nombre = topic.split("/")[2]
        if nombre.endswith("_fc"):
            self.prev[nombre[:-3]] = (leer_k(p["k"]), p["v"])

    def _reloj(self, topic, p):
        k = leer_k(p["k"])
        if k.hour == 0 and k.minute == 0:
            self.minutos_hoy = {n: 0 for n in self.configs}
        if dec.es_hora_de_decision(k):
            for n in sorted(self.configs):
                self._decidir(n, k)

    def _decidir(self, n: int, k) -> None:
        est = self.est.get(n)
        if est is None or k - est[1] > timedelta(minutes=20):
            return
        rad = _lista_prevision(self.prev, "rad", k, dec.PASOS_HORIZONTE)
        lluvia = _lista_prevision(self.prev, "rain", k, dec.PASOS_HORIZONTE)
        if rad is None or lluvia is None:
            return
        d = dec.decidir(self.maqueta.sector(n), est[0], dec.Prevision(tuple(rad), tuple(lluvia)),
                        self.configs[n].parametros, k, self.minutos_hoy[n], self.limite_diario)
        if not est[2]:
            d.motivo += f" [estimación fuera de validez: {est[3]}]"
        self.minutos_hoy[n] += d.minutos
        self.decisiones.append(d)
        self.bus.publicar(f"arn/s{n}/cmd", crear(self.maqueta.tag(n, "CMD"), d.minutos, cal.OK, k, motivo=d.motivo,
                                                  humedad_estimada=round(est[0], 2)), retener=False)
