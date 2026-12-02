import csv
import json
import unittest
from pathlib import Path
from gemelo import modelo
from tests import RAIZ

PARAMS_JSON = RAIZ / "cuaderno" / "salidas" / "parametros_gemelo.json"


class TestModelo(unittest.TestCase):
    def test_req10_coincide_con_el_cuaderno_en_10_casos(self):
        casos = json.loads((Path(__file__).parent / "casos_referencia.json").read_text(encoding="utf-8"))
        self.assertEqual(len(casos), 10)
        for i, caso in enumerate(casos):
            with self.subTest(caso=i):
                cfg = modelo.cargar_config(PARAMS_JSON, caso["sector"])
                tray = modelo.predecir(caso["th0"], caso["u"], caso["rad"], caso["lluvia"], cfg.parametros)
                for obtenido, esperado in zip(tray, caso["trayectoria"]):
                    self.assertAlmostEqual(obtenido, esperado, places=9)

    def test_req15_parametros_salen_del_json(self):
        cfg = modelo.cargar_config(PARAMS_JSON, 4)
        datos = json.loads(PARAMS_JSON.read_text(encoding="utf-8"))["sectores"]["4"]["parametros"]
        self.assertEqual(cfg.parametros.thb, datos["thb"])
        fuente = (RAIZ / "src" / "gemelo" / "modelo.py").read_text(encoding="utf-8")
        for valor in datos.values():
            if valor:
                self.assertNotIn(str(valor), fuente, "un parámetro está escrito en el código")

    def test_la_humedad_se_mantiene_entre_0_y_100(self):
        p = modelo.cargar_config(PARAMS_JSON, 4).parametros
        tray = modelo.predecir(99.0, [1.0] * 200, [0.0] * 200, [5.0] * 200, p)
        self.assertTrue(all(0 <= x <= 100 for x in tray))

    def test_regar_sube_la_humedad_y_no_regar_la_baja(self):
        p = modelo.cargar_config(PARAMS_JSON, 4).parametros
        con = modelo.predecir(70.0, [1.0] * 6, [500.0] * 6, [0.0] * 6, p)[-1]
        sin = modelo.predecir(70.0, [0.0] * 6, [500.0] * 6, [0.0] * 6, p)[-1]
        self.assertGreater(con, 70.0)
        self.assertLess(sin, 70.0)

    def test_req14_validez(self):
        rango = (68.0, 93.0)
        self.assertEqual(modelo.validez(80, rango, 1), (True, ""))
        self.assertFalse(modelo.validez(60, rango, 1)[0])      # fuera de rango
        self.assertFalse(modelo.validez(95, rango, 1)[0])
        self.assertTrue(modelo.validez(80, rango, 6)[0])       # justo 6 h: aún vale
        self.assertFalse(modelo.validez(80, rango, 7)[0])      # 7 h sin lectura

    def test_entradas_de_distinta_longitud_dan_error(self):
        p = modelo.cargar_config(PARAMS_JSON, 4).parametros
        with self.assertRaises(ValueError):
            modelo.predecir(70, [0, 0], [0], [0, 0], p)

    def test_req12_el_modelo_mejora_a_la_persistencia_con_riego(self):
        ruta = RAIZ / "cuaderno" / "salidas" / "metricas_validacion.csv"
        with ruta.open(encoding="utf-8") as fh:
            todas = list(csv.DictReader(fh))
        filas = [f for f in todas
                 if f["fase"] == "validación" and f["horizonte"] == "3 h" and f["ventanas"] == "con riego"
                 and f["sector"][:2] in ("S4", "S5")]
        self.assertEqual(len(filas), 2)
        for f in filas:
            with self.subTest(sector=f["sector"]):
                self.assertLess(float(f["RMSE"]), float(f["RMSE_persistencia"]))


if __name__ == "__main__":
    unittest.main()
