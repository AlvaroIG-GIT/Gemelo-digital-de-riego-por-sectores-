"""Carga de la maqueta digital (maqueta.json). Los servicios obtienen de aquí sectores, tags,
bandas óptimas y caudales (REQ-37): añadir un sector no requiere cambiar código."""
from __future__ import annotations
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Sector:
    id: str
    numero: int
    nombre: str
    rol: str
    banda: tuple
    caudal_lmin: float
    tags_sonda: tuple
    tags_valvula: tuple
    origen_sonda: str
    origen_valvula: str


class Maqueta:
    def __init__(self, datos: dict):
        self.datos = datos
        self.sectores: dict[int, Sector] = {}
        self.tags: list[str] = []
        for elemento in datos["raiz"]["hijos"]:
            self.tags += elemento.get("tags", [])
            for hijo in elemento.get("hijos", []):
                self.tags += hijo.get("tags", [])
            if elemento.get("tipo") == "sector":
                s = self._leer_sector(elemento)
                self.sectores[s.numero] = s

    @staticmethod
    def _leer_sector(el: dict) -> Sector:
        prb = next(h for h in el["hijos"] if h["tipo"] == "sonda_humedad")
        vlv = next(h for h in el["hijos"] if h["tipo"] == "electrovalvula")
        banda = el["atributos"]["banda_optima"]
        return Sector(id=el["id"], numero=int(el["id"].split("-S")[1]), nombre=el["nombre"],
                      rol=el["atributos"]["rol_en_el_proyecto"], banda=(float(banda[0]), float(banda[1])),
                      caudal_lmin=float(vlv["as_built"]["caudal_nominal_lmin"]),
                      tags_sonda=tuple(prb["tags"]), tags_valvula=tuple(vlv["tags"]),
                      origen_sonda=prb["as_built"]["id_origen"], origen_valvula=vlv["as_built"]["id_origen"])

    @classmethod
    def cargar(cls, ruta) -> "Maqueta":
        return cls(json.loads(Path(ruta).read_text(encoding="utf-8")))

    def sector(self, numero: int) -> Sector:
        return self.sectores[numero]

    def sector_por_origen(self, id_origen: str) -> Sector:
        """Traduce un nodo del dataset (SUT00004, AIRR00004) al sector del gemelo."""
        for s in self.sectores.values():
            if id_origen in (s.origen_sonda, s.origen_valvula):
                return s
        raise KeyError(id_origen)

    @staticmethod
    def tag(numero: int, variable: str) -> str:
        return f"ARN.S{numero}.{variable}"
