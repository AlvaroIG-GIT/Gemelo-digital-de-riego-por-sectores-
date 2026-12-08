"""Aplica REQ-10, REQ-22 y REQ-16 sobre src/gemelo/servicios.py, src/gemelo/panel.py y las pruebas.
Se puede ejecutar mas de una vez: lo que ya esta aplicado se omite. Si un fichero no tiene el texto esperado,
se detiene sin tocar nada de ese fichero."""
import sys
from pathlib import Path
from typing import IO


def leer(ruta):
    return Path(ruta).read_text(encoding="utf-8")


def escribir(ruta, texto):
    Path(ruta).write_text(texto, encoding="utf-8")


def parche(ruta, marca, funcion):
    texto = leer(ruta)
    if marca in texto:
        print(f"  ya aplicado   {ruta}  ({marca[:40]}...)")
        return True
    try:
        nuevo = funcion(texto)
    except ValueError as e:
        print(f"  ERROR         {ruta}: {e}")
        return False
    escribir(ruta, nuevo)
    print(f"  aplicado      {ruta}  ({marca[:40]}...)")
    return True


def servicios_req10(t):
    ini = t.find('        rads = _lista_prevision(self.prev, "rad", k, dec.PASOS_HORIZONTE)')
    fin = t.find("class ServicioDiagnostico")
    if ini < 0 or fin < 0 or fin < ini:
        raise ValueError("no encuentro el bloque de la prevision a 3 h en ServicioModelo")
    nuevo = '''        pasos = 2 * dec.PASOS_HORIZONTE                                                   # 6 h
        rads = _lista_prevision(self.prev, "rad", k, pasos) or [rad] * pasos
        lls = _lista_prevision(self.prev, "rain", k, pasos) or [ll] * pasos
        tray = predecir(self.est[n], [0.0] * pasos, rads, lls, p)                         # sin riego
        previsiones = {"1h": round(tray[5], 2), "3h": round(tray[17], 2), "6h": round(tray[35], 2)}
        self.bus.publicar(f"arn/s{n}/pred3h", crear(self.maqueta.tag(n, "PRED3H"), round(tray[17], 3), cal.OK, k,
                                                     valido=valido, trayectoria=[round(x, 2) for x in tray[:18]],
                                                     previsiones=previsiones), retener=True)


'''
    return t[:ini] + nuevo + t[fin:]


def servicios_req22(t):
    viejo = '''        self.bus.publicar(f"arn/s{n}/cmd", crear(self.maqueta.tag(n, "CMD"), d.minutos, cal.OK, k, motivo=d.motivo),
                          retener=False)'''
    nuevo = '''        self.bus.publicar(f"arn/s{n}/cmd", crear(self.maqueta.tag(n, "CMD"), d.minutos, cal.OK, k, motivo=d.motivo,
                                                  humedad_estimada=round(est[0], 2)), retener=False)'''
    if viejo not in t:
        raise ValueError("no encuentro la publicacion de la orden en ServicioDecision")
    return t.replace(viejo, nuevo, 1)


def panel_metodo(t):
    ancla = "    def serie(self, sector: int, horas: float) -> dict:"
    if ancla not in t:
        raise ValueError("no encuentro el metodo serie en Panel")
    nuevo = '''    def estimacion(self, sector: int, horas: int) -> dict:
        """REQ-16: estimacion del modelo a +1, +3 o +6 h, sin riego adicional."""
        with self.lock:
            msg = self.s.bus.ultimo(f"arn/s{sector}/pred3h")
            est = self.s.bus.ultimo(f"arn/s{sector}/est")
            if msg is None or est is None:
                raise ValueError("Todavia no hay estimacion para ese sector")
            previsiones = msg.get("previsiones", {})
            if f"{horas}h" not in previsiones:
                raise ValueError("horas debe ser 1, 3 o 6")
            return {"sector": sector, "horas": horas, "humedad_prevista": previsiones[f"{horas}h"],
                    "humedad_actual": est["v"], "valida": est.get("valido", True), "motivo": est.get("motivo", ""),
                    "k": msg["k"], "tag": msg["tag"], "supuesto": "sin riego adicional"}

'''
    return t.replace(ancla, nuevo + ancla, 1)


def panel_ruta(t):
    ancla = '                elif url.path == "/api/maqueta":'
    if ancla not in t:
        raise ValueError("no encuentro la ruta /api/maqueta")
    nuevo = '''                elif url.path == "/api/estimacion":
                    self._json(panel.estimacion(int(q.get("sector", 4)), int(q.get("horas", 3))))
'''
    return t.replace(ancla, nuevo + ancla, 1)


PRUEBAS_INTEGRACION = '''
    def test_req10_el_servicio_publica_la_prevision_a_1_3_y_6_horas(self):
        s = crear_sistema(RAIZ, [4, 5], INICIO)
        ejecutar_hasta(s, INICIO + timedelta(hours=8))
        for sector in (4, 5):
            mensajes_pred = mensajes_de(s, "pred3h", sector)
            self.assertTrue(mensajes_pred)
            for p in mensajes_pred:
                prev = p["previsiones"]
                self.assertEqual(set(prev), {"1h", "3h", "6h"})
                self.assertAlmostEqual(prev["3h"], p["v"], delta=0.01)
                self.assertEqual(prev["1h"], p["trayectoria"][5])
                self.assertTrue(all(0 <= x <= 100 for x in prev.values()))

    def test_req22_la_orden_guardada_en_el_historico_lleva_la_humedad_estimada(self):
        s = crear_sistema(RAIZ, [4], INICIO, ruta_historico=":memory:")
        ejecutar_hasta(s, INICIO + timedelta(hours=16))
        ordenes = s.historico.consultar("ARN.S4.CMD")
        self.assertGreaterEqual(len(ordenes), 4)
        estimaciones = {p["k"]: p["v"] for p in mensajes_de(s, "est")}
        for o in ordenes:
            self.assertIn("motivo", o)
            self.assertAlmostEqual(o["humedad_estimada"], estimaciones[o["k"]], delta=0.01)
'''


def pruebas_integracion(t):
    marca = '\n\nif __name__ == "__main__":'
    if marca not in t:
        raise ValueError("no encuentro el final del fichero de pruebas")
    return t.replace(marca, PRUEBAS_INTEGRACION + marca, 1)


PRUEBAS_PANEL = '''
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
'''


def pruebas_panel(t):
    ancla = "    def test_la_maqueta_se_sirve_al_panel(self):"
    if ancla not in t:
        raise ValueError("no encuentro test_la_maqueta_se_sirve_al_panel")
    if "import time" not in t:
        t = t.replace("import threading\nimport unittest", "import threading\nimport time\nimport unittest", 1)
    return t.replace(ancla, PRUEBAS_PANEL.lstrip("\n") + "\n" + ancla, 1)


if __name__ == "__main__":
    print("Aplicando cambios de REQ-10, REQ-22 y REQ-16:")
    ok = True
    ok &= parche("src/gemelo/servicios.py", 'previsiones = {"1h"', servicios_req10)
    ok &= parche("src/gemelo/servicios.py", "humedad_estimada=round(est[0], 2)", servicios_req22)
    ok &= parche("src/gemelo/panel.py", "def estimacion(self", panel_metodo)
    ok &= parche("src/gemelo/panel.py", '"/api/estimacion"', panel_ruta)
    ok &= parche("tests/test_integracion.py", "test_req10_el_servicio_publica", pruebas_integracion)
    ok &= parche("tests/test_panel.py", "test_req16_la_estimacion_se_sirve", pruebas_panel)
    print("Listo." if ok else "Hubo errores: no sigas y pega este mensaje.")
    sys.exit(0 if ok else 1)