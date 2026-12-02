import unittest
from datetime import datetime, timedelta, timezone
from gemelo import calidad as c, mensajes as m


class TestCalidad(unittest.TestCase):
    def test_req03_valores_frontera(self):
        casos = [(-1, (None, c.INVALIDO)), (0, (0.0, c.OK)), (100, (100.0, c.OK)),
                 (100.1, (100.0, c.SATURADO)), (115, (100.0, c.SATURADO)), (115.1, (None, c.INVALIDO)),
                 (None, (None, c.SIN_DATO)), (float("nan"), (None, c.SIN_DATO)), (57.3, (57.3, c.OK))]
        for entrada, esperado in casos:
            with self.subTest(entrada=entrada):
                self.assertEqual(c.clasificar(entrada), esperado)

    def test_req06_obsolescencia(self):
        ahora = datetime(2025, 8, 20, 12, 0, tzinfo=timezone.utc)
        self.assertEqual(c.calidad_por_antiguedad(c.OK, ahora - timedelta(minutes=30), ahora), c.OK)
        self.assertEqual(c.calidad_por_antiguedad(c.OK, ahora - timedelta(minutes=31), ahora), c.SIN_DATO)
        self.assertEqual(c.calidad_por_antiguedad(c.OK, None, ahora), c.SIN_DATO)

    def test_solo_ok_y_saturado_son_utilizables(self):
        self.assertTrue(c.es_utilizable(c.OK) and c.es_utilizable(c.SATURADO))
        for q in (c.INVALIDO, c.SIN_DATO, c.SOSPECHOSO):
            self.assertFalse(c.es_utilizable(q))


class TestMensajes(unittest.TestCase):
    K = datetime(2025, 8, 20, 10, 10, tzinfo=timezone.utc)

    def test_req02_mensaje_vqk(self):
        msg = m.crear("ARN.S4.SM", 78.4, c.OK, self.K)
        self.assertEqual(msg, {"tag": "ARN.S4.SM", "v": 78.4, "q": "ok", "k": "2025-08-20T10:10:00Z"})

    def test_k_se_convierte_a_utc(self):
        local = datetime(2025, 8, 20, 12, 10, tzinfo=timezone(timedelta(hours=2)))
        self.assertEqual(m.formato_k(local), "2025-08-20T10:10:00Z")

    def test_marca_sin_zona_se_rechaza(self):
        with self.assertRaises(ValueError):
            m.formato_k(datetime(2025, 8, 20, 10, 10))

    def test_mensajes_no_validos(self):
        malos = [{"tag": "ARN.S4.SM", "v": 1, "q": "ok"},                                   # falta k
                 {"tag": "s4.sm", "v": 1, "q": "ok", "k": "2025-08-20T10:10:00Z"},          # tag mal formado
                 {"tag": "ARN.S4.SM", "v": 1, "q": "dudoso", "k": "2025-08-20T10:10:00Z"},  # calidad desconocida
                 {"tag": "ARN.S4.SM", "v": "78", "q": "ok", "k": "2025-08-20T10:10:00Z"},   # valor no numérico
                 {"tag": "ARN.S4.SM", "v": 1, "q": "ok", "k": "2025-08-20 10:10"}]          # marca mal formada
        for msg in malos:
            with self.subTest(msg=msg):
                with self.assertRaises(ValueError):
                    m.validar(msg)

    def test_roundtrip_k(self):
        self.assertEqual(m.leer_k(m.formato_k(self.K)), self.K)


if __name__ == "__main__":
    unittest.main()
