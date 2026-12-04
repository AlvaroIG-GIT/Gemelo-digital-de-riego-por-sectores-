"""Bus de mensajes. `BusMemoria` entrega los mensajes dentro del mismo programa (pruebas y demo local);
más adelante el mismo contrato (publicar / suscribir) lo cumplirá el broker MQTT del despliegue.

Los patrones siguen la sintaxis MQTT: `+` sustituye un nivel y `#` (al final) todos los siguientes.
"""
from __future__ import annotations


def coincide(patron: str, topic: str) -> bool:
    p, t = patron.split("/"), topic.split("/")
    for i, parte in enumerate(p):
        if parte == "#":
            return True
        if i >= len(t) or (parte != "+" and parte != t[i]):
            return False
    return len(p) == len(t)


class BusMemoria:
    def __init__(self, guardar_registro: bool = True):
        self._subs: list = []
        self._retenidos: dict = {}
        self.guardar_registro = guardar_registro
        self.registro: list = []          # (topic, payload) en orden de publicación

    def publicar(self, topic: str, payload: dict, retener: bool = False) -> None:
        if self.guardar_registro:
            self.registro.append((topic, payload))
        if retener:
            self._retenidos[topic] = payload
        for patron, callback in list(self._subs):
            if coincide(patron, topic):
                callback(topic, payload)

    def suscribir(self, patron: str, callback, recibir_retenidos: bool = True) -> None:
        self._subs.append((patron, callback))
        if recibir_retenidos:
            for topic, payload in list(self._retenidos.items()):
                if coincide(patron, topic):
                    callback(topic, payload)

    def retenidos(self) -> dict:
        """Copia de todos los mensajes retenidos (último valor de cada topic)."""
        return dict(self._retenidos)

    def ultimo(self, topic: str):
        """Último mensaje retenido de un topic (o None)."""
        return self._retenidos.get(topic)
