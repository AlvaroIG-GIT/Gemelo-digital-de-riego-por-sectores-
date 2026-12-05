import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from gemelo.bus import BusMemoria
from gemelo.datos import buscar_dataset
from gemelo.historico import Historico
from gemelo.sistema import crear_sistema
from tests import RAIZ

try:
    buscar_dataset(4, RAIZ)
    HAY_DATOS = True
except FileNotFoundError:
    HAY_DATOS = False

INICIO = datetime(2025, 8, 20, 0, 0)


def correr(s, horas):
    for _ in range(int(horas * 6)):
        s.simulador.avanzar()


class TestHistoricoBasico(unittest.TestCase):
    def test_guarda_el_mensaje_con_su_calidad_y_marca_y_lo_devuelve(self):
        bus = BusMemoria()
        h = Historico(bus, ":memory:")
        bus.publicar("arn/s4/sm", {"tag": "ARN.S4.SM", "v": 78.4, "q": "ok", "k": "2025-08-20T10:10:00Z"})
        bus.publicar("arn/s4/cmd", {"tag": "ARN.S4.CMD", "v": 20, "q": "ok", "k": "2025-08-20T10:10:00Z", "motivo": "x"})
        bus.publicar("arn/sys/reloj", {"k": "2025-08-20T10:10:00Z"})        # no es una señal: no se guarda
        self.assertEqual(h.contar(), {"datos_brutos": 1, "resultados": 1})
        self.assertEqual(h.consultar("ARN.S4.SM"), [{"tag": "ARN.S4.SM", "v": 78.4, "q": "ok", "k": "2025-08-20T10:10:00Z"}])
        self.assertEqual(h.consultar("ARN.S4.CMD")[0]["motivo"], "x")

    def test_consulta_por_rango_y_limite(self):
        bus = BusMemoria()
        h = Historico(bus, ":memory:")
        for i in range(10):
            bus.publicar("arn/s4/sm", {"tag": "ARN.S4.SM", "v": float(i), "q": "ok", "k": f"2025-08-20T10:{i:02d}:00Z"})
        rango = h.consultar("ARN.S4.SM", desde="2025-08-20T10:02:00Z", hasta="2025-08-20T10:04:00Z")
        self.assertEqual([m["v"] for m in rango], [2.0, 3.0, 4.0])
        self.assertEqual([m["v"] for m in h.consultar("ARN.S4.SM", limite=2)], [8.0, 9.0])

    def test_acepta_previsiones_con_lista_de_valores(self):
        bus = BusMemoria()
        h = Historico(bus, ":memory:")
        bus.publicar("arn/wx/rad_fc", {"tag": "ARN.WX.RAD_FC", "v": [1.0, 2.5], "q": "ok", "k": "2025-08-20T10:00:00Z"})
        self.assertEqual(h.consultar("ARN.WX.RAD_FC")[0]["v"], [1.0, 2.5])

    def test_cada_arranque_es_una_sesion_y_los_datos_anteriores_se_conservan(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "historico.sqlite"
            bus1 = BusMemoria()
            h1 = Historico(bus1, ruta)
            bus1.publicar("arn/s4/sm", {"tag": "ARN.S4.SM", "v": 1.0, "q": "ok", "k": "2025-08-20T10:00:00Z"})
            h1.cerrar()
            bus2 = BusMemoria()
            h2 = Historico(bus2, ruta)                              # reinicio: sesión nueva
            bus2.publicar("arn/s4/sm", {"tag": "ARN.S4.SM", "v": 2.0, "q": "ok", "k": "2025-08-20T10:00:00Z"})
            self.assertNotEqual(h1.sesion, h2.sesion)
            self.assertEqual([m["v"] for m in h2.consultar("ARN.S4.SM")], [1.0, 2.0])                # todas
            self.assertEqual([m["v"] for m in h2.consultar("ARN.S4.SM", sesion="actual")], [2.0])
            self.assertEqual([m["v"] for m in h2.consultar("ARN.S4.SM", sesion=h1.sesion)], [1.0])
            self.assertEqual([s["mensajes"] for s in h2.sesiones()], [1, 1])
            h2.cerrar()

    def test_una_base_de_una_version_anterior_sin_sesiones_se_migra(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "antigua.sqlite"
            con = sqlite3.connect(ruta)
            for tabla in ("datos_brutos", "resultados"):
                con.execute(f"CREATE TABLE {tabla} (id INTEGER PRIMARY KEY, topic TEXT, tag TEXT, k TEXT, v TEXT, q TEXT, extra TEXT)")
            con.execute("INSERT INTO datos_brutos (topic, tag, k, v, q, extra) VALUES ('arn/s4/sm','ARN.S4.SM','2025-08-20T10:00:00Z','5.0','ok','{}')")
            con.commit()
            con.close()
            h = Historico(BusMemoria(), ruta)
            self.assertEqual(h.consultar("ARN.S4.SM")[0]["v"], 5.0)
            self.assertEqual(h.sesiones()[0]["sesion"], "anterior")
            h.cerrar()


@unittest.skipUnless(HAY_DATOS, "falta el dataset en datos/")
class TestHistoricoConElSistema(unittest.TestCase):
    def test_dato_en_bruto_y_resultados_van_a_tablas_distintas(self):
        s = crear_sistema(RAIZ, [4], INICIO, ruta_historico=":memory:")
        correr(s, 24)
        con = s.historico.con
        for variable in ("EST", "PRED3H", "DIA", "CMD"):
            n = con.execute("SELECT COUNT(*) FROM datos_brutos WHERE tag LIKE ?", (f"%.{variable}",)).fetchone()[0]
            self.assertEqual(n, 0, variable)
        for variable in ("SM", "VLV"):
            n = con.execute("SELECT COUNT(*) FROM resultados WHERE tag LIKE ?", (f"%.{variable}",)).fetchone()[0]
            self.assertEqual(n, 0, variable)
        self.assertEqual(len(s.historico.consultar("ARN.S4.SM")), 144)

    def test_req07_tras_reiniciar_los_datos_anteriores_siguen_disponibles(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "historico.sqlite"
            s = crear_sistema(RAIZ, [4], INICIO, ruta_historico=ruta)
            correr(s, 12)
            antes, contados = s.historico.consultar("ARN.S4.SM"), s.historico.contar()
            s.historico.cerrar()
            nuevo = Historico(BusMemoria(), ruta)                      # "reinicio": otra instancia sobre el mismo fichero
            self.assertEqual(nuevo.consultar("ARN.S4.SM"), antes)
            self.assertEqual(nuevo.contar(), contados)
            nuevo.cerrar()

    def test_el_historico_guarda_antes_de_que_se_procese(self):
        """Principio de diseño: el dato en bruto se guarda antes de que lo transformen los servicios.
        El histórico se crea antes que el resto de servicios, así que recibe cada mensaje primero."""
        s = crear_sistema(RAIZ, [4], INICIO, ruta_historico=":memory:")
        self.assertEqual(s.bus._subs[0][0], "arn/#")
        correr(s, 1)
        self.assertEqual(len(s.historico.consultar("ARN.S4.SM")), 6)


if __name__ == "__main__":
    unittest.main()
