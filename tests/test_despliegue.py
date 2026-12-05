"""Comprobaciones de los ficheros de despliegue (REQ-34 y REQ-35). La prueba real, con Docker, es:
    docker compose up -d --build   y   docker compose run --rm gemelo python -m unittest discover -s tests -t ."""
import unittest
from gemelo.panel import crear_parser
from tests import RAIZ


def texto(nombre):
    return (RAIZ / nombre).read_text(encoding="utf-8")


@unittest.skipUnless((RAIZ / "Dockerfile").exists(), "no hay ficheros de despliegue en esta copia")
class TestFicherosDeDespliegue(unittest.TestCase):
    def test_dockerfile_usa_python_y_arranca_el_panel_en_el_contenedor(self):
        d = texto("Dockerfile")
        self.assertIn("FROM python:3.12", d)
        self.assertIn("--host", d)
        self.assertIn("0.0.0.0", d)
        self.assertNotIn("pip install", d)          # sin dependencias externas
        self.assertIn("PYTHONPATH=/app/src", d)      # para `python -m gemelo.mantenimiento` dentro del contenedor

    def test_compose_publica_el_puerto_solo_en_local_y_persiste_el_historico(self):
        c = texto("docker-compose.yml")
        self.assertIn("127.0.0.1:", c)
        self.assertNotIn('"8765:8765"', c)           # nunca expuesto a toda la red
        for pieza in ("historico:/app/salidas_ejecucion", "./copias:/app/copias", "./datos:/app/datos:ro",
                      "healthcheck", "restart: unless-stopped", "--conservar-historico"):
            self.assertIn(pieza, c)

    def test_el_entorno_de_desarrollo_usa_el_codigo_del_repositorio(self):
        d = texto("docker-compose.dev.yml")
        self.assertIn("./src:/app/src", d)
        self.assertNotIn("--conservar-historico", d)  # en desarrollo, histórico nuevo en cada arranque

    def test_dockerignore_deja_fuera_el_dataset_y_las_copias(self):
        ignorados = texto(".dockerignore").split()
        for x in ("datos", "copias", ".git", "salidas_ejecucion"):
            self.assertIn(x, ignorados)

    def test_hay_scripts_de_copia_y_restauracion_para_windows_y_linux(self):
        for nombre in ("copia_seguridad.ps1", "restaurar.ps1", "copia_seguridad.sh", "restaurar.sh"):
            self.assertTrue((RAIZ / "scripts" / nombre).exists(), nombre)

    def test_los_procedimientos_cubren_arranque_parada_copia_y_restauracion(self):
        p = (RAIZ / "docs" / "procedimientos.md").read_text(encoding="utf-8")
        for titulo in ("## Arranque", "## Parada", "## Copia de seguridad", "## Restauración"):
            self.assertIn(titulo, p)

    def test_el_panel_acepta_los_parametros_del_contenedor(self):
        a = crear_parser().parse_args(["--host", "0.0.0.0", "--puerto", "8765", "--sin-navegador", "--conservar-historico"])
        self.assertEqual((a.host, a.puerto, a.sin_navegador, a.conservar_historico), ("0.0.0.0", 8765, True, True))
        por_defecto = crear_parser().parse_args([])
        self.assertEqual(por_defecto.host, "127.0.0.1")
        self.assertFalse(por_defecto.conservar_historico)


if __name__ == "__main__":
    unittest.main()
