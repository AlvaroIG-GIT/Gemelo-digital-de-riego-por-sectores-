"""Genera tests/casos_referencia.json con la función `step` del cuaderno (numpy), para comprobar
que el servicio del modelo reproduce el cuaderno (REQ-10). Se ejecuta una sola vez; necesita numpy.

    python tests/generar_casos_referencia.py
"""
import json
import random
from pathlib import Path
import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
PARAMS = json.loads((RAIZ / "cuaderno" / "salidas" / "parametros_gemelo.json").read_text(encoding="utf-8"))["sectores"]


def step(th, u, rad, rain, p):          # copia literal de la función del cuaderno
    k0, k1, thb, ki, thi, r = p
    th = th - (k0 + k1 * rad / 1000) * (th - thb) / 6 + ki * u * (thi - th) / 6 + r * rain
    return np.clip(th, 0, 100)


random.seed(7)
casos = []
for i in range(10):
    sector = random.choice(["4", "5"])
    p = [PARAMS[sector]["parametros"][k] for k in ("k0", "k1", "thb", "ki", "thi", "r")]
    th0 = round(random.uniform(30, 98), 2)
    n = 18
    u = [random.choice([0, 0, 0, 1, 0.5]) for _ in range(n)]
    rad = [round(random.uniform(0, 900), 1) for _ in range(n)]
    lluvia = [random.choice([0, 0, 0, 0.2, 1.0]) for _ in range(n)]
    th, tray = th0, []
    for j in range(n):
        th = float(step(th, u[j], rad[j], lluvia[j], p)); tray.append(th)
    casos.append(dict(sector=int(sector), th0=th0, u=u, rad=rad, lluvia=lluvia, trayectoria=tray))
(RAIZ / "tests" / "casos_referencia.json").write_text(json.dumps(casos, indent=1), encoding="utf-8")
print("Casos escritos:", len(casos))
