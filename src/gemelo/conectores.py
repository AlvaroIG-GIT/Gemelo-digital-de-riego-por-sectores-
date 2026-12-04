"""Conectores (REQ-02, 03, 04, 06, 08): un único conector por sistema externo. Traducen los topics nativos
del simulador (`sim/...`) a los del gemelo (`arn/...`), asignan la calidad y vigilan la obsolescencia."""
from __future__ import annotations
from datetime import timedelta
from . import calidad as cal
from .maqueta import Maqueta
from .mensajes import crear, leer_k

TAGS_WX = {"rad": "ARN.WX.RAD", "t": "ARN.WX.T", "rain": "ARN.WX.RAIN"}


def _sector(parte: str) -> int | None:
    return int(parte[1:]) if parte.startswith("s") and parte[1:].isdigit() else None


class ConectorSim:
    def __init__(self, bus, maqueta: Maqueta):
        self.bus, self.maqueta = bus, maqueta
        self.sectores = sorted(maqueta.sectores)
        self.ultima: dict = {}            # sector -> instante de la última lectura
        self.obsoleto: set = set()
        self.sospechosos: set = set()
        bus.suscribir("sim/#", self._sim)
        bus.suscribir("arn/+/dia", self._dia)
        bus.suscribir("arn/+/cmd", self._cmd)
        bus.suscribir("arn/+/anular", self._anular)

    def _publicar(self, topic, tag, v, q, k, **extra):
        self.bus.publicar(topic, crear(tag, v, q, k, **extra), retener=True)

    def _sim(self, topic: str, p: dict) -> None:
        partes = topic.split("/")
        if partes[1] == "reloj":
            k = leer_k(p["k"])
            self.bus.publicar("arn/sys/reloj", {"k": p["k"]}, retener=True)
            self._vigilar(k)
        elif partes[1] == "sys" and partes[2] == "link":
            k = leer_k(p["k"])
            self._publicar("arn/sys/link", "ARN.SYS.LINK", p["v"], cal.OK, k)
            if p["v"] == 0:
                for n in self.sectores:
                    self._marcar_sin_dato(n, k)
        elif partes[1] == "wx":
            self._publicar(f"arn/wx/{partes[2]}", TAGS_WX[partes[2]], p["v"], cal.OK, leer_k(p["k"]))
        elif _sector(partes[1]) is not None and partes[2] == "sm":
            self._lectura(_sector(partes[1]), p)
        elif _sector(partes[1]) is not None and partes[2] == "vlv":
            n = _sector(partes[1])
            self._publicar(f"arn/s{n}/vlv", self.maqueta.tag(n, "VLV"), p["v"], cal.OK, leer_k(p["k"]))

    def _lectura(self, n: int, p: dict) -> None:
        k = leer_k(p["k"])
        valor, q = cal.clasificar(p["v"])
        if q in (cal.OK, cal.SATURADO) and n in self.sospechosos:
            q = cal.SOSPECHOSO
        self.ultima[n] = k
        self.obsoleto.discard(n)
        self._publicar(f"arn/s{n}/sm", self.maqueta.tag(n, "SM"), valor if valor is not None else p["v"], q, k)

    def _marcar_sin_dato(self, n: int, k) -> None:
        if n not in self.obsoleto:
            self.obsoleto.add(n)
            self._publicar(f"arn/s{n}/sm", self.maqueta.tag(n, "SM"), None, cal.SIN_DATO, k)

    def _vigilar(self, k) -> None:
        for n, ultima in list(self.ultima.items()):
            if k - ultima > cal.UMBRAL_OBSOLETO:
                self._marcar_sin_dato(n, k)

    def _dia(self, topic: str, p: dict) -> None:
        n = _sector(topic.split("/")[1])
        (self.sospechosos.add if p["v"] == 1 else self.sospechosos.discard)(n)

    def _anular(self, topic: str, p: dict) -> None:
        self.bus.publicar(f"sim/s{_sector(topic.split('/')[1])}/anular", {"k": p["k"]})

    def _cmd(self, topic: str, p: dict) -> None:
        n = _sector(topic.split("/")[1])
        self.bus.publicar(f"sim/s{n}/cmd", {"minutos": p["v"], "k": p["k"]})


class ConectorMet:
    """Previsión meteorológica a 12 h (72 pasos de 10 min) cada 3 h. En la demo se lee del ERA5 del dataset
    (previsión perfecta); en modo real usaría Open-Meteo."""

    HORIZONTE = 72

    def __init__(self, bus, serie):
        self.bus, self.serie, self._ultima = bus, serie, None
        bus.suscribir("arn/sys/reloj", self._reloj)

    def _reloj(self, topic: str, p: dict) -> None:
        k = leer_k(p["k"])
        if self._ultima is not None and k - self._ultima < timedelta(hours=3):
            return
        self._ultima = k
        rad, temp, lluvia = self.serie.meteo_desde(k.replace(tzinfo=None), self.HORIZONTE)
        for nombre, tag, valores in (("rad_fc", "ARN.WX.RAD_FC", rad), ("t_fc", "ARN.WX.T_FC", temp),
                                     ("rain_fc", "ARN.WX.RAIN_FC", lluvia)):
            self.bus.publicar(f"arn/wx/{nombre}", crear(tag, valores, cal.OK, k, paso_min=10), retener=True)
