"""Histórico en SQLite (REQ-07). Guarda cada mensaje del gemelo con su calidad y marca temporal.

El dato en bruto (medidas, estado de válvulas, clima, previsiones y enlace) y los resultados de los modelos
y servicios (estimación, predicción, diagnóstico y órdenes) van a tablas distintas, como pide el documento de diseño.
Solo este servicio escribe; el resto consulta. Al reabrir el fichero, los datos anteriores siguen disponibles.
"""
from __future__ import annotations
import json
import sqlite3
import threading

VARIABLES_RESULTADO = {"est", "pred3h", "dia", "cmd"}
TABLAS = ("datos_brutos", "resultados")


class Historico:
    def __init__(self, bus, ruta=":memory:", lote: int = 200):
        self.con = sqlite3.connect(str(ruta), check_same_thread=False)
        self.con.execute("PRAGMA journal_mode=WAL")
        for tabla in TABLAS:
            self.con.execute(f"CREATE TABLE IF NOT EXISTS {tabla} (id INTEGER PRIMARY KEY, topic TEXT, tag TEXT, "
                             f"k TEXT, v TEXT, q TEXT, extra TEXT)")
            self.con.execute(f"CREATE INDEX IF NOT EXISTS ix_{tabla} ON {tabla}(tag, k)")
        self.con.commit()
        self._lock, self._pendientes, self._lote = threading.Lock(), 0, lote
        bus.suscribir("arn/#", self._guardar, recibir_retenidos=False)

    def _guardar(self, topic: str, p: dict) -> None:
        if "tag" not in p:                                  # p. ej. el reloj, que no es una señal
            return
        tabla = "resultados" if topic.split("/")[-1] in VARIABLES_RESULTADO else "datos_brutos"
        extra = {k: v for k, v in p.items() if k not in ("tag", "v", "q", "k")}
        with self._lock:
            self.con.execute(f"INSERT INTO {tabla} (topic, tag, k, v, q, extra) VALUES (?,?,?,?,?,?)",
                             (topic, p["tag"], p["k"], json.dumps(p["v"]), p["q"], json.dumps(extra, ensure_ascii=False)))
            self._pendientes += 1
            if self._pendientes >= self._lote:
                self._confirmar()

    def _confirmar(self) -> None:
        self.con.commit()
        self._pendientes = 0

    def consultar(self, tag: str, desde: str | None = None, hasta: str | None = None, limite: int | None = None) -> list:
        """Mensajes V/Q/K de un tag ordenados por k. `desde` y `hasta` son marcas ISO 8601 (ambas incluidas)."""
        with self._lock:
            self._confirmar()
            filas = []
            for tabla in TABLAS:
                sql, args = f"SELECT tag, v, q, k, extra FROM {tabla} WHERE tag = ?", [tag]
                if desde:
                    sql, args = sql + " AND k >= ?", args + [desde]
                if hasta:
                    sql, args = sql + " AND k <= ?", args + [hasta]
                filas += self.con.execute(sql, args).fetchall()
        filas.sort(key=lambda f: f[3])
        if limite:
            filas = filas[-limite:]
        return [{"tag": t, "v": json.loads(v), "q": q, "k": k, **json.loads(e)} for t, v, q, k, e in filas]

    def contar(self) -> dict:
        with self._lock:
            return {t: self.con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLAS}

    def cerrar(self) -> None:
        with self._lock:
            self._confirmar()
            self.con.close()
