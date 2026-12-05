import sqlite3
import tempfile
import unittest
from pathlib import Path
from gemelo import mantenimiento as m
from gemelo.bus import BusMemoria
from gemelo.historico import Historico


def historico_con_datos(ruta, valores):
    bus = BusMemoria()
    h = Historico(bus, ruta)
    for i, v in enumerate(valores):
        bus.publicar("arn/s4/sm", {"tag": "ARN.S4.SM", "v": v, "q": "ok", "k": f"2025-08-20T10:{i:02d}:00Z"})
        bus.publicar("arn/s4/est", {"tag": "ARN.S4.EST", "v": v, "q": "ok", "k": f"2025-08-20T10:{i:02d}:00Z"})
    return h


class TestCopiaYRestauracion(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_req35_la_copia_se_hace_con_el_historico_abierto_y_es_valida(self):
        h = historico_con_datos(self.dir / "historico.sqlite", [70.0, 71.0, 72.0])
        h.consultar("ARN.S4.SM")                                   # confirma lo pendiente
        destino = m.copia(self.dir / "historico.sqlite", self.dir / "copias" / "c1.sqlite")
        self.assertEqual(m.verificar(destino), {"datos_brutos": 3, "resultados": 3})
        h.cerrar()

    def test_no_se_sobrescribe_una_copia_existente(self):
        h = historico_con_datos(self.dir / "historico.sqlite", [70.0])
        h.consultar("ARN.S4.SM")
        m.copia(self.dir / "historico.sqlite", self.dir / "c.sqlite")
        with self.assertRaises(ValueError):
            m.copia(self.dir / "historico.sqlite", self.dir / "c.sqlite")
        h.cerrar()

    def test_req35_restaurar_recupera_los_datos_y_guarda_el_estado_anterior(self):
        ruta = self.dir / "historico.sqlite"
        h = historico_con_datos(ruta, [70.0, 71.0, 72.0])
        h.consultar("ARN.S4.SM")
        copia = m.copia(ruta, self.dir / "c.sqlite")
        bus2 = h  # se añaden datos después de la copia
        h.cerrar()
        h2 = historico_con_datos(ruta, [80.0, 81.0])               # nueva sesión con más datos
        h2.cerrar()
        self.assertEqual(m.verificar(ruta)["datos_brutos"], 5)
        resultado = m.restaurar(copia, ruta)
        self.assertEqual(resultado, {"datos_brutos": 3, "resultados": 3})
        previa = ruta.with_name("historico.sqlite.antes_de_restaurar")
        self.assertTrue(previa.exists())
        self.assertEqual(m.verificar(previa)["datos_brutos"], 5)   # lo que había antes de restaurar no se pierde

    def test_una_copia_no_valida_no_toca_el_historico(self):
        ruta = self.dir / "historico.sqlite"
        h = historico_con_datos(ruta, [70.0, 71.0])
        h.cerrar()
        falso = self.dir / "falso.sqlite"
        falso.write_text("esto no es una base de datos", encoding="utf-8")
        with self.assertRaises(ValueError):
            m.restaurar(falso, ruta)
        self.assertEqual(m.verificar(ruta)["datos_brutos"], 2)

    def test_una_base_sin_las_tablas_del_gemelo_se_rechaza(self):
        otra = self.dir / "otra.sqlite"
        con = sqlite3.connect(otra)
        con.execute("CREATE TABLE cosas (x INTEGER)")
        con.commit()
        con.close()
        with self.assertRaises(ValueError) as e:
            m.verificar(otra)
        self.assertIn("faltan las tablas", str(e.exception))

    def test_la_linea_de_ordenes_devuelve_codigos_de_salida(self):
        ruta = self.dir / "historico.sqlite"
        historico_con_datos(ruta, [70.0]).cerrar()
        self.assertEqual(m.main(["verificar", str(ruta)]), 0)
        self.assertEqual(m.main(["verificar", str(self.dir / "no_existe.sqlite")]), 1)
        self.assertEqual(m.main(["copia", "--origen", str(ruta), "--destino", str(self.dir / "x.sqlite")]), 0)
        self.assertEqual(m.main(["restaurar", str(self.dir / "x.sqlite"), "--destino", str(ruta)]), 0)


if __name__ == "__main__":
    unittest.main()
