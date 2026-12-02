import json
import re
import tempfile
import unittest
from pathlib import Path
from gemelo.maqueta import Maqueta
from tests import RAIZ

RUTA = RAIZ / "maqueta" / "maqueta.json"
RE_TAG = re.compile(r"^ARN\.(S\d+|WX|SYS)\.[A-Z0-9_]+$")


class TestMaqueta(unittest.TestCase):
    def setUp(self):
        self.m = Maqueta.cargar(RUTA)

    def test_sectores_y_datos_de_configuracion(self):
        self.assertEqual(sorted(self.m.sectores), [1, 4, 5])
        s4, s5 = self.m.sector(4), self.m.sector(5)
        self.assertEqual(s4.banda, (80.0, 90.0))
        self.assertEqual(s4.caudal_lmin, 1.1)
        self.assertEqual(s5.caudal_lmin, 0.4)
        self.assertIn("ARN.S4.SM", s4.tags_sonda)
        self.assertIn("ARN.S4.CMD", s4.tags_valvula)

    def test_traduccion_de_nodos_del_dataset(self):
        self.assertEqual(self.m.sector_por_origen("SUT00004").numero, 4)
        self.assertEqual(self.m.sector_por_origen("AIRR00005").numero, 5)
        with self.assertRaises(KeyError):
            self.m.sector_por_origen("SUT00002")      # sector descartado

    def test_tags_unicos_y_bien_formados(self):
        self.assertEqual(len(self.m.tags), len(set(self.m.tags)))
        for t in self.m.tags:
            self.assertRegex(t, RE_TAG)

    def test_req37_anadir_un_sector_no_requiere_codigo(self):
        datos = json.loads(RUTA.read_text(encoding="utf-8"))
        nuevo = json.loads(json.dumps(next(h for h in datos["raiz"]["hijos"] if h["id"] == "ARN-S4")).replace("S4", "S9").replace("0004", "0009"))
        datos["raiz"]["hijos"].append(nuevo)
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "maqueta_prueba.json"
            ruta.write_text(json.dumps(datos), encoding="utf-8")
            m2 = Maqueta.cargar(ruta)
        self.assertEqual(sorted(m2.sectores), [1, 4, 5, 9])
        self.assertEqual(m2.sector(9).banda, (80.0, 90.0))
        self.assertIn("ARN.S9.SM", m2.sector(9).tags_sonda)


if __name__ == "__main__":
    unittest.main()
