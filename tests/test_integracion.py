"""Pruebas del sistema completo sobre el dataset real (simulador, conectores y servicios en memoria).
Se omiten si el dataset no está en datos/."""
import unittest
from datetime import datetime, timedelta
from gemelo import calidad as c
from gemelo import mensajes
from gemelo.datos import buscar_dataset
from gemelo.sistema import crear_sistema
from tests import RAIZ

try:
    buscar_dataset(4, RAIZ)
    HAY_DATOS = True
except FileNotFoundError:
    HAY_DATOS = False

INICIO = datetime(2025, 8, 20, 0, 0)


def ejecutar_hasta(s, instante, eventos=()):
    """Avanza el simulador hasta justo antes de `instante`, aplicando antes cada evento (instante, función)."""
    eventos = sorted(eventos, key=lambda e: e[0])
    while s.simulador.k + timedelta(minutes=10) < instante:
        siguiente = s.simulador.k + timedelta(minutes=10)
        while eventos and eventos[0][0] <= siguiente:
            eventos.pop(0)[1]()
        s.simulador.avanzar()


def mensajes_de(s, patron_fin, sector=4):
    return [p for t, p in s.bus.registro if t == f"arn/s{sector}/{patron_fin}"]


@unittest.skipUnless(HAY_DATOS, "falta el dataset en datos/")
class TestSistema(unittest.TestCase):

    def test_comparativa_multiperiodo_gemelo_frente_a_riego_de_siempre(self):
        from gemelo.ejecutar_local import ejecutar_comparativa
        resultado = ejecutar_comparativa([4, 5], dias=7.0, verbose=False)
        self.assertEqual(len(resultado["filas"]), 8)
        for n in (4, 5):
            self.assertIn(n, resultado["medias"])
            self.assertGreaterEqual(resultado["medias"][n]["banda_gemelo_pct"], 0.0)
            self.assertLessEqual(resultado["medias"][n]["banda_gemelo_pct"], 100.0)
            
    def test_req01_una_lectura_cada_10_minutos_simulados(self):
        s = crear_sistema(RAIZ, [4], INICIO)
        ejecutar_hasta(s, INICIO + timedelta(days=1))
        marcas = [mensajes.leer_k(p["k"]) for t, p in s.bus.registro if t == "sim/s4/sm"]
        self.assertEqual(len(marcas), 144)
        self.assertTrue(all(b - a == timedelta(minutes=10) for a, b in zip(marcas, marcas[1:])))

    def test_req02_todos_los_mensajes_del_gemelo_son_vqk_validos(self):
        s = crear_sistema(RAIZ, [4, 5], INICIO)
        ejecutar_hasta(s, INICIO + timedelta(days=1))
        revisados = 0
        for topic, payload in s.bus.registro:
            if topic.startswith("arn/") and topic != "arn/sys/reloj":
                mensajes.validar(payload)
                revisados += 1
        self.assertGreater(revisados, 1000)

    def test_req21_la_orden_llega_a_la_valvula(self):
        s = crear_sistema(RAIZ, [4], INICIO)
        ejecutar_hasta(s, INICIO + timedelta(days=1))
        ordenes = [(i, p) for i, (t, p) in enumerate(s.bus.registro) if t == "arn/s4/cmd" and p["v"] > 0]
        self.assertTrue(ordenes)
        i, orden = ordenes[0]
        k_orden = mensajes.leer_k(orden["k"])
        abierto = sum(p["v"] * 10 for t, p in s.bus.registro[i:]
                      if t == "arn/s4/vlv" and k_orden < mensajes.leer_k(p["k"]) <= k_orden + timedelta(hours=1))
        self.assertAlmostEqual(abierto, orden["v"], places=6)

    def test_req19_nunca_hay_ordenes_fuera_de_la_ventana(self):
        s = crear_sistema(RAIZ, [4, 5], INICIO)
        ejecutar_hasta(s, INICIO + timedelta(days=3))
        ordenes = [p for t, p in s.bus.registro if t.endswith("/cmd") and t.startswith("arn/")]
        self.assertGreaterEqual(len(ordenes), 24)
        for p in ordenes:
            if p["v"] > 0:
                self.assertTrue(6 <= mensajes.leer_k(p["k"]).hour < 18)

    def test_req25_sigue_decidiendo_con_el_enlace_caido_mas_de_24_horas(self):
        s = crear_sistema(RAIZ, [4], INICIO)
        corte, vuelta = INICIO + timedelta(hours=6), INICIO + timedelta(hours=32)       # 26 h sin enlace
        ejecutar_hasta(s, INICIO + timedelta(days=3), [(corte, s.simulador.cortar_enlace),
                                                         (vuelta, s.simulador.restaurar_enlace)])
        # los datos del sector se marcan sin_dato nada más cortarse
        sin_dato = [p for p in mensajes_de(s, "sm") if p["q"] == c.SIN_DATO]
        self.assertTrue(sin_dato)
        self.assertLessEqual(mensajes.leer_k(sin_dato[0]["k"]).replace(tzinfo=None), corte)
        # el gemelo sigue decidiendo durante el corte
        durante = [d for d in s.decision.decisiones if corte <= d.k.replace(tzinfo=None) < vuelta]
        self.assertGreaterEqual(len(durante), 4)
        # y estimando cada 10 minutos
        est = [p for p in mensajes_de(s, "est") if corte < mensajes.leer_k(p["k"]).replace(tzinfo=None) <= vuelta]
        self.assertEqual(len(est), 26 * 6)
        self.assertIn(False, [p["valido"] for p in est])        # pasadas 6 h, la estimación se marca como fuera de validez
        self.assertTrue(s.simulador.ordenes_perdidas)            # las órdenes no llegaron a la válvula
        # al volver el enlace, la calidad recupera ok
        despues = [p for p in mensajes_de(s, "sm") if mensajes.leer_k(p["k"]).replace(tzinfo=None) > vuelta]
        self.assertEqual(despues[0]["q"], c.OK)

    def test_req23_y_req24_sonda_atascada(self):
        s = crear_sistema(RAIZ, [4], datetime(2025, 8, 22, 0, 0))
        inicio_fallo = datetime(2025, 8, 22, 7, 0)
        ejecutar_hasta(s, datetime(2025, 8, 22, 14, 0), [(inicio_fallo, lambda: s.simulador.atascar_sonda(4))])
        alertas = [p for p in mensajes_de(s, "dia") if p["v"] == 1]
        self.assertTrue(alertas, "la sonda atascada no se detectó")
        k_alerta = mensajes.leer_k(alertas[0]["k"]).replace(tzinfo=None)
        self.assertTrue(timedelta(minutes=110) <= k_alerta - inicio_fallo <= timedelta(minutes=130), k_alerta)
        # desde la alerta las lecturas se etiquetan sospechosas y el modelo deja de anclarse a ellas
        despues = [p for p in mensajes_de(s, "sm") if mensajes.leer_k(p["k"]).replace(tzinfo=None) > k_alerta]
        self.assertTrue(despues and all(p["q"] == c.SOSPECHOSO for p in despues))
        self.assertLessEqual(s.modelo.ultima_lectura[4].replace(tzinfo=None), k_alerta)

    def test_el_modo_reproduccion_repite_el_riego_real_y_no_hace_caso_al_gemelo(self):
        s = crear_sistema(RAIZ, [4], INICIO, modo="reproduccion")
        ejecutar_hasta(s, INICIO + timedelta(days=2))
        self.assertTrue(s.simulador.ordenes_recibidas)           # el gemelo ordena...
        reales = sum(f.u for f in s.series[4].filas if INICIO <= f.ts < INICIO + timedelta(days=2))
        enviados = sum(p["v"] for t, p in s.bus.registro if t == "sim/s4/vlv")
        self.assertAlmostEqual(enviados, reales, places=6)         # ...pero la válvula repite la real

    def test_req36_el_resultado_es_reproducible(self):
        a = crear_sistema(RAIZ, [4], INICIO, semilla=3)
        b = crear_sistema(RAIZ, [4], INICIO, semilla=3)
        ejecutar_hasta(a, INICIO + timedelta(days=1))
        ejecutar_hasta(b, INICIO + timedelta(days=1))
        self.assertEqual([d.minutos for d in a.decision.decisiones], [d.minutos for d in b.decision.decisiones])

    def test_la_comparativa_usa_el_riego_real_del_dataset_y_las_ordenes_del_gemelo(self):
        inicio = datetime(2025, 6, 10, 0, 0)
        s = crear_sistema(RAIZ, [4], inicio)
        ejecutar_hasta(s, inicio + timedelta(days=2))
        st = s.simulador.stats[4]
        self.assertEqual(st["pasos"], 288)
        reales = sum(f.u for f in s.series[4].filas if inicio <= f.ts < inicio + timedelta(days=2)) * 10
        self.assertAlmostEqual(st["min_real"], reales, places=6)
        abiertos = sum(p["v"] * 10 for t, p in s.bus.registro if t == "sim/s4/vlv")
        self.assertAlmostEqual(st["min_gemelo"], abiertos, places=6)
        self.assertNotEqual(s.simulador.th[4], s.simulador.th_sombra[4])      # dos formas de regar, dos resultados

    def test_la_prevision_a_3_horas_lleva_su_trayectoria(self):
        s = crear_sistema(RAIZ, [4], INICIO)
        ejecutar_hasta(s, INICIO + timedelta(hours=6))
        mensajes_pred = mensajes_de(s, "pred3h")
        self.assertTrue(mensajes_pred)
        for p in mensajes_pred:
            self.assertEqual(len(p["trayectoria"]), 18)
            self.assertAlmostEqual(p["trayectoria"][-1], p["v"], delta=0.01)

    def test_el_resumen_de_la_demo_compara_con_el_riego_real(self):
        from gemelo.ejecutar_local import ejecutar
        s = crear_sistema(RAIZ, [4, 5], datetime(2025, 6, 10), guardar_registro=False)
        resumen = ejecutar(s, 1, [], verbose=False)
        for n in (4, 5):
            for campo in ("en_banda_pct", "en_banda_real_pct", "minutos_gemelo", "minutos_real", "litros_gemelo", "litros_real"):
                self.assertIn(campo, resumen[n])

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



if __name__ == "__main__":
    unittest.main()