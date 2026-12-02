import unittest
from datetime import datetime
from gemelo import decision as d
from gemelo.maqueta import Maqueta
from gemelo.modelo import cargar_config, predecir
from tests import RAIZ

M = Maqueta.cargar(RAIZ / "maqueta" / "maqueta.json")
S4 = M.sector(4)
P4 = cargar_config(RAIZ / "cuaderno" / "salidas" / "parametros_gemelo.json", 4).parametros
PREV = d.Prevision(rad=(600.0,) * 18, lluvia=(0.0,) * 18)


def hora(h, m=0):
    return datetime(2025, 8, 20, h, m)


class TestDecision(unittest.TestCase):
    def test_req17_horas_de_decision(self):
        horas = [h for h in range(24) if d.es_hora_de_decision(hora(h))]
        self.assertEqual(horas, [6, 9, 12, 15])
        self.assertFalse(d.es_hora_de_decision(hora(9, 10)))

    def test_req18_minimo_de_minutos_con_5_situaciones(self):
        previos = []
        for th0 in (95.0, 88.0, 82.0, 76.0, 68.0):
            dec = d.decidir(S4, th0, PREV, P4, hora(9))
            with self.subTest(humedad=th0):
                self.assertTrue(0 <= dec.minutos <= 60 and dec.minutos % 10 == 0)
                if 0 < dec.minutos < 60 or (dec.minutos == 60 and "máximo" not in dec.motivo):
                    self.assertGreaterEqual(d._humedad_a_3h(th0, dec.minutos // 10, PREV, P4), S4.banda[0] + d.MARGEN)
                if dec.minutos > 0:   # el mínimo: con 10 min menos no se alcanza el objetivo
                    self.assertLess(d._humedad_a_3h(th0, dec.minutos // 10 - 1, PREV, P4), S4.banda[0] + d.MARGEN)
            previos.append(dec.minutos)
        self.assertEqual(previos, sorted(previos), "con menos humedad no puede regarse menos")
        self.assertEqual(previos[0], 0)

    def test_req19_nunca_riega_fuera_de_la_ventana(self):
        for h in list(range(0, 6)) + list(range(18, 24)):
            with self.subTest(hora=h):
                self.assertEqual(d.decidir(S4, 50.0, PREV, P4, hora(h)).minutos, 0)

    def test_req20_limite_diario(self):
        sin_limite = d.decidir(S4, 70.0, PREV, P4, hora(9)).minutos
        self.assertEqual(sin_limite, 20)
        self.assertEqual(d.decidir(S4, 70.0, PREV, P4, hora(9), minutos_hoy=0, limite_diario=10).minutos, 10)
        self.assertEqual(d.decidir(S4, 70.0, PREV, P4, hora(9), minutos_hoy=10, limite_diario=20).minutos, 10)
        self.assertEqual(d.decidir(S4, 70.0, PREV, P4, hora(9), minutos_hoy=20, limite_diario=20).minutos, 0)

    def test_req22_la_decision_se_registra_completa(self):
        dec = d.decidir(S4, 70.0, PREV, P4, hora(12))
        self.assertEqual((dec.sector, dec.k, dec.humedad_estimada), (4, hora(12), 70.0))
        self.assertTrue(dec.motivo)

    def test_prevision_corta_da_error(self):
        with self.assertRaises(ValueError):
            d.decidir(S4, 70.0, d.Prevision(rad=(0.0,) * 5, lluvia=(0.0,) * 5), P4, hora(9))

    def test_simulacion_de_7_dias_sin_ordenes_fuera_de_ventana(self):
        th, fuera = 85.0, 0
        for paso_ in range(7 * 144):
            ahora = datetime(2025, 8, 20 + paso_ // 144, (paso_ % 144) // 6, (paso_ % 6) * 10)
            u = 0.0
            if d.es_hora_de_decision(ahora):
                dec = d.decidir(S4, th, PREV, P4, ahora)
                if dec.minutos and not (6 <= ahora.hour < 18):
                    fuera += 1
            th = predecir(th, [u], [PREV.rad[0]], [0.0], P4)[0]
        self.assertEqual(fuera, 0)


if __name__ == "__main__":
    unittest.main()
