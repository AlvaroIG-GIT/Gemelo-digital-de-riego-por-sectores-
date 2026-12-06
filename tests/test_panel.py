import http.client
import json
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime
from gemelo.datos import buscar_dataset
from gemelo.panel import Panel, crear_servidor
from gemelo.sistema import crear_sistema
from tests import RAIZ

try:
    buscar_dataset(4, RAIZ)
    HAY_DATOS = True
except FileNotFoundError:
    HAY_DATOS = False

INICIO = datetime(2025, 8, 20, 0, 0)


@unittest.skipUnless(HAY_DATOS, "falta el dataset en datos/")
class TestPanel(unittest.TestCase):
    def setUp(self):
        self.s = crear_sistema(RAIZ, [4, 5], INICIO, ruta_historico=":memory:")
        self.panel = Panel(self.s, velocidad=14400.0, pausado=True)
        self.panel.precalentar(12)
        self.servidor = crear_servidor(self.panel, puerto=0)
        self.puerto = self.servidor.server_address[1]
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def tearDown(self):
        self.panel.detener()
        self.servidor.shutdown()
        self.servidor.server_close()

    def get(self, ruta):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.puerto}{ruta}", timeout=5) as r:
            return r.status, r.read()

    def post(self, ruta, datos):
        peticion = urllib.request.Request(f"http://127.0.0.1:{self.puerto}{ruta}", json.dumps(datos).encode(),
                                          {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(peticion, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def avanzar(self, pasos):
        with self.panel.lock:
            self.s.avanzar(pasos)

    def estado(self):
        return json.loads(self.get("/api/estado")[1])

    def test_req31_la_pagina_y_el_estado_traen_lo_que_pide_el_panel(self):
        codigo, cuerpo = self.get("/")
        self.assertEqual(codigo, 200)
        self.assertIn("Gemelo digital de riego", cuerpo.decode("utf-8"))
        estado = self.estado()
        self.assertEqual([x["numero"] for x in estado["sectores"]], [4, 5])
        s4 = estado["sectores"][0]
        for campo in ("sm", "est", "pred3h", "valvula", "dia", "banda"):
            self.assertIn(campo, s4)
        self.assertIsNotNone(s4["sm"])
        self.assertIsNotNone(s4["est"])
        self.assertIn("ARN.S4.SM", estado["tags"])
        self.assertIn("alertas", estado)
        self.assertIn("decisiones", estado)

    def test_el_estado_incluye_la_comparativa_y_la_trayectoria_prevista(self):
        s4 = self.estado()["sectores"][0]
        self.assertEqual(len(s4["trayectoria"]), 18)
        self.assertIsNotNone(s4["sombra"])
        c = s4["comparativa"]
        for campo in ("horas", "banda_gemelo", "banda_real", "min_gemelo", "min_real", "litros_gemelo", "litros_real", "ahorro_pct"):
            self.assertIn(campo, c)
        self.assertEqual(c["horas"], 12.0)
        self.assertTrue(0 <= c["banda_gemelo"] <= 100 and 0 <= c["banda_real"] <= 100)

    def test_req16_la_estimacion_se_sirve_por_api_en_menos_de_2_segundos(self):
        for horas in (1, 3, 6):
            inicio = time.perf_counter()
            codigo, cuerpo = self.get(f"/api/estimacion?sector=4&horas={horas}")
            self.assertLess(time.perf_counter() - inicio, 2.0)
            datos = json.loads(cuerpo)
            self.assertEqual(codigo, 200)
            for campo in ("sector", "horas", "humedad_prevista", "humedad_actual", "valida", "k", "tag", "supuesto"):
                self.assertIn(campo, datos)
            self.assertEqual(datos["horas"], horas)
        s4 = self.estado()["sectores"][0]
        self.assertAlmostEqual(json.loads(self.get("/api/estimacion?sector=4&horas=3")[1])["humedad_prevista"],
                               s4["pred3h"]["v"], delta=0.01)

    def test_req16_la_api_rechaza_horizontes_y_sectores_que_no_existen(self):
        for ruta in ("/api/estimacion?sector=4&horas=2", "/api/estimacion?sector=99&horas=3"):
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.get(ruta)
            self.assertEqual(e.exception.code, 400)

    def test_la_maqueta_se_sirve_al_panel(self):
        self.assertEqual(json.loads(self.get("/api/maqueta")[1])["raiz"]["id"], "ARN")

    def test_req32_alerta_al_tecnico_al_caer_el_enlace(self):
        self.assertEqual(self.post("/api/control", {"accion": "cortar_enlace"})[0], 200)
        self.avanzar(2)
        self.assertTrue(any("caído" in a["texto"] and a["nivel"] == "alta" for a in self.estado()["alertas"]))
        self.post("/api/control", {"accion": "restaurar_enlace"})
        self.avanzar(2)
        self.assertTrue(any("restablecido" in a["texto"] for a in self.estado()["alertas"]))

    def test_req32_alerta_al_tecnico_con_sonda_sospechosa(self):
        self.post("/api/control", {"accion": "atascar", "sector": 4})
        self.avanzar(14)                                      # más de 2 horas
        estado = self.estado()
        self.assertTrue(any("SOSPECHOSA" in a["texto"] and a["nivel"] == "alta" for a in estado["alertas"]))
        self.assertTrue(estado["sectores"][0]["atascada"])

    def test_req27_el_escenario_no_ejecuta_ninguna_orden(self):
        antes = sum(1 for t, _ in self.s.bus.registro if t.endswith("/cmd"))
        base = self.post("/api/escenario", {"sector": 4, "factor_rad": 1.0, "factor_lluvia": 1.0})[1]
        calor = self.post("/api/escenario", {"sector": 4, "factor_rad": 2.0, "factor_lluvia": 0.0})[1]
        self.assertEqual(antes, sum(1 for t, _ in self.s.bus.registro if t.endswith("/cmd")))
        for r in (base, calor):
            for campo in ("humedad_actual", "sin_riego_3h", "minutos", "motivo", "con_decision_3h", "aviso"):
                self.assertIn(campo, r)
        self.assertLessEqual(calor["sin_riego_3h"], base["sin_riego_3h"])
        self.assertGreaterEqual(calor["minutos"], base["minutos"])

    def test_req20_el_limite_diario_se_aplica_desde_el_panel(self):
        self.assertEqual(self.post("/api/control", {"accion": "limite", "minutos": 0})[0], 200)
        self.assertEqual(self.s.decision.limite_diario, 0)
        marca = len(self.s.bus.registro)                      # solo cuentan las órdenes posteriores al límite
        self.avanzar(144)
        ordenes = [p["v"] for t, p in self.s.bus.registro[marca:] if t == "arn/s4/cmd"]
        self.assertTrue(ordenes)
        self.assertTrue(all(v == 0 for v in ordenes))
        self.post("/api/control", {"accion": "limite", "minutos": ""})
        self.assertIsNone(self.s.decision.limite_diario)

    def test_req20_anular_una_orden_desde_el_panel(self):
        inicio = len(self.s.bus.registro)                     # se espera una orden nueva con riego, posterior a este punto
        while not any(p["v"] > 0 for t, p in self.s.bus.registro[inicio:] if t == "arn/s4/cmd"):
            self.avanzar(1)
        self.assertEqual(self.post("/api/control", {"accion": "anular", "sector": 4})[0], 200)
        marca = len(self.s.bus.registro)
        self.avanzar(3)
        abierto = [p["v"] for t, p in self.s.bus.registro[marca:] if t == "arn/s4/vlv"]
        self.assertTrue(abierto and all(v == 0 for v in abierto))
        self.assertTrue(any(d.anulada for d in self.s.decision.decisiones if d.sector == 4))

    def test_req01_la_velocidad_es_configurable(self):
        for factor in (1, 600, 1440):
            self.post("/api/control", {"accion": "velocidad", "valor": factor})
            self.assertEqual(self.panel.velocidad, factor)
        self.post("/api/control", {"accion": "velocidad", "valor": 10 ** 9})
        self.assertEqual(self.panel.velocidad, 14400.0)       # tope

    def test_el_historico_se_consulta_por_api(self):
        codigo, cuerpo = self.get("/api/historico?tag=ARN.S4.SM&limite=5")
        datos = json.loads(cuerpo)
        self.assertEqual((codigo, len(datos)), (200, 5))
        self.assertTrue(set(datos[0]) >= {"tag", "v", "q", "k"})
        self.assertGreater(len(json.loads(self.get("/api/serie?sector=4&horas=6")[1])["sm"]), 30)

    def test_errores_devuelven_400_con_mensaje(self):
        codigo, cuerpo = self.post("/api/control", {"accion": "inventada"})
        self.assertEqual(codigo, 400)
        self.assertIn("desconocida", cuerpo["error"])
        self.assertEqual(self.post("/api/escenario", {"sector": 99})[0], 400)

    def test_eventos_en_directo_por_sse(self):
        self.panel.pausado = False
        self.panel.iniciar()
        con = http.client.HTTPConnection("127.0.0.1", self.puerto, timeout=5)
        con.request("GET", "/api/eventos")
        resp = con.getresponse()
        self.assertEqual(resp.getheader("Content-Type"), "text/event-stream")
        marcas = []
        while len(marcas) < 2:
            linea = resp.readline().decode("utf-8")
            if linea.startswith("data: "):
                marcas.append(json.loads(linea[6:])["k"])
        self.assertGreater(marcas[1], marcas[0])              # el reloj avanza entre eventos
        con.close()


if __name__ == "__main__":
    unittest.main()
