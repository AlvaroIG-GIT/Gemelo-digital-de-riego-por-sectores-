import unittest
from datetime import datetime, timedelta, timezone
from gemelo import calidad as c
from gemelo.bus import BusMemoria, coincide
from gemelo.conectores import ConectorSim
from gemelo.maqueta import Maqueta
from gemelo.mensajes import formato_k
from tests import RAIZ

M = Maqueta.cargar(RAIZ / "maqueta" / "maqueta.json")
T0 = datetime(2025, 8, 20, 10, 0, tzinfo=timezone.utc)


def iso(minutos=0):
    return formato_k(T0 + timedelta(minutes=minutos))


class TestBus(unittest.TestCase):
    def test_patrones_mqtt(self):
        self.assertTrue(coincide("sim/#", "sim/s4/sm"))
        self.assertTrue(coincide("arn/+/dia", "arn/s4/dia"))
        self.assertFalse(coincide("arn/+/dia", "arn/s4/sm"))
        self.assertFalse(coincide("arn/+", "arn/s4/sm"))
        self.assertTrue(coincide("arn/sys/reloj", "arn/sys/reloj"))

    def test_los_mensajes_retenidos_llegan_al_suscribirse(self):
        bus, recibidos = BusMemoria(), []
        bus.publicar("arn/s4/est", {"v": 1}, retener=True)
        bus.suscribir("arn/+/est", lambda t, p: recibidos.append(p))
        self.assertEqual(recibidos, [{"v": 1}])


class TestConectorSim(unittest.TestCase):
    def setUp(self):
        self.bus = BusMemoria()
        self.con = ConectorSim(self.bus, M)

    def sm(self, valor, minutos=0):
        self.bus.publicar("sim/s4/sm", {"v": valor, "k": iso(minutos)})
        return self.bus.ultimo("arn/s4/sm")

    def test_req03_asigna_la_calidad(self):
        casos = [(78.4, 78.4, c.OK), (100.5, 100.0, c.SATURADO), (115.1, 115.1, c.INVALIDO), (-3, -3, c.INVALIDO)]
        for bruto, v, q in casos:
            with self.subTest(bruto=bruto):
                msg = self.sm(bruto)
                self.assertEqual((msg["v"], msg["q"], msg["tag"]), (v, q, "ARN.S4.SM"))

    def test_req06_sin_dato_a_los_30_minutos(self):
        self.sm(78.0, 0)
        self.bus.publicar("sim/reloj", {"k": iso(30)})
        self.assertEqual(self.bus.ultimo("arn/s4/sm")["q"], c.OK)
        self.bus.publicar("sim/reloj", {"k": iso(31)})
        ultimo = self.bus.ultimo("arn/s4/sm")
        self.assertEqual((ultimo["q"], ultimo["v"]), (c.SIN_DATO, None))

    def test_la_lectura_vuelve_a_ok_cuando_regresa(self):
        self.sm(78.0, 0)
        self.bus.publicar("sim/reloj", {"k": iso(40)})
        self.assertEqual(self.sm(79.0, 50)["q"], c.OK)

    def test_el_corte_de_enlace_marca_sin_dato_a_todos_los_sectores(self):
        self.bus.publicar("sim/sys/link", {"v": 0, "k": iso(0)})
        for n in (1, 4, 5):
            self.assertEqual(self.bus.ultimo(f"arn/s{n}/sm")["q"], c.SIN_DATO)
        self.assertEqual(self.bus.ultimo("arn/sys/link")["v"], 0)

    def test_una_sonda_marcada_como_sospechosa_se_etiqueta(self):
        self.bus.publicar("arn/s4/dia", {"tag": "ARN.S4.DIA", "v": 1, "q": "ok", "k": iso(0)})
        self.assertEqual(self.sm(78.0, 10)["q"], c.SOSPECHOSO)
        self.bus.publicar("arn/s4/dia", {"tag": "ARN.S4.DIA", "v": 0, "q": "ok", "k": iso(20)})
        self.assertEqual(self.sm(78.0, 30)["q"], c.OK)

    def test_la_orden_se_traduce_al_topic_nativo(self):
        recibidas = []
        self.bus.suscribir("sim/s4/cmd", lambda t, p: recibidas.append(p))
        self.bus.publicar("arn/s4/cmd", {"tag": "ARN.S4.CMD", "v": 20, "q": "ok", "k": iso(0)})
        self.assertEqual(recibidas[0]["minutos"], 20)

    def test_req04_solo_el_conector_toca_los_topics_nativos(self):
        fuentes = [f for f in (RAIZ / "src" / "gemelo").glob("*.py")
                   if f.name not in ("conectores.py", "simulador.py", "ejecutar_local.py")]
        for f in fuentes:
            with self.subTest(modulo=f.name):
                self.assertNotIn('"sim/', f.read_text(encoding="utf-8"))
                self.assertNotIn("'sim/", f.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
