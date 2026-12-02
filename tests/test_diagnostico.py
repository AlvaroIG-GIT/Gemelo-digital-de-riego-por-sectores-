import unittest
from datetime import datetime, timedelta
from gemelo import calidad as c
from gemelo import diagnostico as dg

T0 = datetime(2025, 8, 20, 6, 0)


def serie(diag, lecturas, estimaciones, calidad=c.OK, paso_min=10):
    estados = []
    for i, (l, e) in enumerate(zip(lecturas, estimaciones)):
        estados.append(diag.actualizar(T0 + timedelta(minutes=paso_min * i), l, e, calidad))
    return estados


class TestDiagnostico(unittest.TestCase):
    def test_sonda_normal_no_da_alarma(self):
        lect = [80 + (i % 3) * 0.5 for i in range(30)]
        est = [80.5] * 30
        self.assertTrue(all(s.codigo == dg.CORRECTA for s in serie(dg.DiagnosticoSonda(), lect, est)))

    def test_req23_sonda_congelada_se_detecta_antes_de_2h_o_en_2h(self):
        lect = [78.0] * 20                      # 190 min con el mismo valor
        est = [78.0 - i * 0.05 for i in range(20)]
        estados = serie(dg.DiagnosticoSonda(), lect, est)
        primero = next(i for i, s in enumerate(estados) if s.codigo == dg.SOSPECHOSA)
        self.assertEqual(primero * 10, 120)     # a las 2 h exactas
        self.assertTrue(all(s.codigo == dg.CORRECTA for s in estados[:primero]))

    def test_req23_desviacion_sostenida_30_minutos(self):
        lect, est = [70.0] * 8, [78.0] * 8        # 8 puntos de diferencia
        estados = serie(dg.DiagnosticoSonda(), [70.0 + i * 0.1 for i in range(8)], est)
        primero = next(i for i, s in enumerate(estados) if s.codigo == dg.SOSPECHOSA)
        self.assertEqual(primero * 10, 30)

    def test_una_desviacion_corta_no_alarma(self):
        lect = [70.0, 70.5, 80.0, 80.2, 80.4]
        est = [78.0] * 5
        self.assertTrue(all(s.codigo == dg.CORRECTA for s in serie(dg.DiagnosticoSonda(), lect, est)))

    def test_sin_dato_da_codigo_2(self):
        s = dg.DiagnosticoSonda().actualizar(T0, None, 78.0, c.SIN_DATO)
        self.assertEqual(s.codigo, dg.SIN_DATO)

    def test_lectura_saturada_constante_no_es_sospechosa(self):
        estados = serie(dg.DiagnosticoSonda(), [100.0] * 30, [97.0] * 30, calidad=c.SATURADO)
        self.assertTrue(all(s.codigo == dg.CORRECTA for s in estados))

    def test_la_sonda_se_recupera_al_normalizarse(self):
        diag = dg.DiagnosticoSonda()
        serie(diag, [70.0 + i * 0.1 for i in range(8)], [78.0] * 8)
        ultimo = diag.actualizar(T0 + timedelta(minutes=100), 77.5, 78.0, c.OK)
        self.assertEqual(ultimo.codigo, dg.CORRECTA)


if __name__ == "__main__":
    unittest.main()
