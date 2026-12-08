"""Demo local sin contenedores: simulador, conectores y servicios sobre un bus en memoria.

    python ejecutar_local.py --dias 3 --sectores 4 5
    python ejecutar_local.py --dias 3 --cortar-enlace 2025-08-20T06:00 26 --atascar 4 2025-08-21T08:00 5

Muestra las decisiones, los eventos de fallo y un resumen por sector. Es una estimación en simulación,
no una medición sobre un cultivo real.
"""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timedelta
from pathlib import Path
from .sistema import crear_sistema
from datetime import datetime, timedelta

RAIZ = Path(__file__).resolve().parents[2]


def _fecha(texto: str) -> datetime:
    return datetime.fromisoformat(texto)


def ejecutar(sistema, dias: float, eventos: list, salida_csv=None, verbose: bool = True) -> dict:
    sim, bus = sistema.simulador, sistema.bus
    sectores = sim.sectores
    banda = {n: sistema.maqueta.sector(n).banda for n in sectores}
    en_banda = {n: 0 for n in sectores}
    pasos = int(dias * 144)
    filas = []
    eventos = sorted(eventos, key=lambda e: e[0])
    for _ in range(pasos):
        siguiente = sim.k + timedelta(minutes=10)
        while eventos and eventos[0][0] <= siguiente:
            _, accion, texto = eventos.pop(0)
            accion()
            if verbose:
                print(f"{siguiente:%Y-%m-%d %H:%M}  >> {texto}")
        try:
            k = sim.avanzar()
        except StopIteration:
            break
        for n in sectores:
            lo, hi = banda[n]
            en_banda[n] += lo <= sim.th[n] <= hi
            sm, est = bus.ultimo(f"arn/s{n}/sm"), bus.ultimo(f"arn/s{n}/est")
            filas.append([k.isoformat(sep=" "), n, round(sim.th[n], 2), sm["v"] if sm else "", sm["q"] if sm else "",
                          est["v"] if est else "", sim.u[n]])
    if salida_csv:
        with open(salida_csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["k", "sector", "humedad_planta", "lectura", "calidad", "estimada", "valvula"])
            w.writerows(filas)
    resumen = {}
    for n in sectores:
        st, caudal = sim.stats[n], sistema.maqueta.sector(n).caudal_lmin
        pasos = max(1, st["pasos"])
        resumen[n] = dict(en_banda_pct=100 * st["banda_gemelo"] / pasos, en_banda_real_pct=100 * st["banda_real"] / pasos,
                          minutos_gemelo=round(st["min_gemelo"]), minutos_real=round(st["min_real"]),
                          litros_gemelo=round(st["min_gemelo"] * caudal), litros_real=round(st["min_real"] * caudal))
    return resumen

RAIZ = Path(__file__).resolve().parents[2]

def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sectores", type=int, nargs="+", default=[1, 4, 5])
    ap.add_argument("--inicio", type=_fecha, default=_fecha("2025-06-10T00:00"))
    ap.add_argument("--dias", type=float, default=3)
    ap.add_argument("--modo", choices=["lazo_cerrado", "reproduccion"], default="lazo_cerrado")
    ap.add_argument("--cortar-enlace", nargs=2, metavar=("INSTANTE", "HORAS"))
    ap.add_argument("--atascar", nargs=3, metavar=("SECTOR", "INSTANTE", "HORAS"))
    ap.add_argument("--limite-diario", type=int, default=None)
    ap.add_argument("--salida", default=None, help="fichero CSV con la serie completa")
    ap.add_argument("--comparar", action="store_true",
                    help="compara gemelo y riego de siempre en 4 periodos de 7 días")
    a = ap.parse_args(argv)
    if a.comparar:
        ejecutar_comparativa(a.sectores, dias=a.dias, limite_diario=a.limite_diario, salida_csv=a.salida, verbose=True)
        return

    sistema = crear_sistema(RAIZ, a.sectores, a.inicio, a.modo, a.limite_diario)
    sim = sistema.simulador
    eventos = []
    if a.cortar_enlace:
        t0, h = _fecha(a.cortar_enlace[0]), float(a.cortar_enlace[1])
        eventos += [(t0, sim.cortar_enlace, f"se corta el enlace con el activo ({h:g} h)"),
                    (t0 + timedelta(hours=h), sim.restaurar_enlace, "se restablece el enlace")]
    if a.atascar:
        n, t0, h = int(a.atascar[0]), _fecha(a.atascar[1]), float(a.atascar[2])
        eventos += [(t0, lambda n=n: sim.atascar_sonda(n), f"la sonda del sector {n} se atasca ({h:g} h)"),
                    (t0 + timedelta(hours=h), lambda n=n: sim.liberar_sonda(n), f"la sonda del sector {n} se recupera")]

    print(f"Modo {a.modo} · sectores {a.sectores} · inicio {a.inicio:%Y-%m-%d %H:%M} · {a.dias:g} días\n")
    resumen = ejecutar(sistema, a.dias, eventos, a.salida)

    print("\nDecisiones de riego (minutos de válvula)")
    for d in sistema.decision.decisiones:
        print(f"  {d.k:%Y-%m-%d %H:%M}  S{d.sector}  {d.minutos:>3} min  {d.motivo}")
    print("\nAlertas de diagnóstico")
    for topic, msg in sistema.bus.registro:
        if topic.endswith("/dia") and topic.startswith("arn/"):
            estado = {0: "correcta", 1: "SOSPECHOSA", 2: "sin dato"}[msg["v"]]
            print(f"  {msg['k']}  {msg['tag']}  {estado}  {msg.get('motivo', '')}")
    print("\nGemelo frente al riego de siempre (misma planta simulada y mismo clima; estimación, no medición)")
    for n, r in resumen.items():
        if r["litros_real"]:
            d = 100 * (1 - r["litros_gemelo"] / r["litros_real"])
            ahorro = f"{d:.0f} % menos agua" if d >= 0 else f"{-d:.0f} % más agua"
        else:
            ahorro = "sin riego real que comparar"
        print(f"  S{n}: en rango {r['en_banda_pct']:.0f} % (gemelo) frente a {r['en_banda_real_pct']:.0f} % (riego de siempre) · "
              f"válvula {r['minutos_gemelo']} min frente a {r['minutos_real']} min · {ahorro}")
    print(f"\nÓrdenes que no llegaron a la válvula por enlace caído: {len(sim.ordenes_perdidas)}")
    if a.salida:
        print(f"Serie completa guardada en {a.salida}")


PERIODOS_COMPARATIVA = (
    ("10 jun", datetime(2025, 6, 10, 0, 0)),
    ("1 jul", datetime(2025, 7, 1, 0, 0)),
    ("15 jul", datetime(2025, 7, 15, 0, 0)),
    ("20 ago", datetime(2025, 8, 20, 0, 0)),
)


def ejecutar_comparativa(sectores: list[int], dias: float = 7.0, limite_diario: int | None = None,
                         salida_csv=None, verbose: bool = True) -> dict:
    """Ejecuta el gemelo frente al riego de siempre en 4 periodos de 7 días e imprime tabla y medias."""
    filas_tabla = []
    acumulado = {n: {"banda_gem": [], "banda_sim": [], "min_gem": [], "min_sim": []} for n in sectores}

    for etiqueta, inicio in PERIODOS_COMPARATIVA:
        s = crear_sistema(RAIZ, sectores, inicio, "lazo_cerrado", limite_diario, guardar_registro=False)
        res = ejecutar(s, dias, [], verbose=False)
        for n in sectores:
            r = res[n]
            acumulado[n]["banda_gem"].append(r["en_banda_pct"])
            acumulado[n]["banda_sim"].append(r["en_banda_real_pct"])
            acumulado[n]["min_gem"].append(r["minutos_gemelo"])
            acumulado[n]["min_sim"].append(r["minutos_real"])
            filas_tabla.append([etiqueta, n, round(r["en_banda_pct"], 1), round(r["en_banda_real_pct"], 1),
                                r["minutos_gemelo"], r["minutos_real"]])

    medias = {}
    for n in sectores:
        a = acumulado[n]
        medias[n] = {
            "banda_gemelo_pct": round(sum(a["banda_gem"]) / len(a["banda_gem"]), 1),
            "banda_real_pct": round(sum(a["banda_sim"]) / len(a["banda_sim"]), 1),
            "min_gemelo": round(sum(a["min_gem"]) / len(a["min_gem"]), 1),
            "min_real": round(sum(a["min_sim"]) / len(a["min_sim"]), 1),
        }

    if salida_csv:
        with open(salida_csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["periodo", "sector", "en_banda_gemelo_pct", "en_banda_siempre_pct",
                        "min_gemelo", "min_siempre"])
            w.writerows(filas_tabla)

    if verbose:
        print("\nComparativa en 4 periodos de 7 días (gemelo / riego de siempre)")
        print(f"{'Periodo':10s} {'Sector':6s} {'Rango gem/sim':15s} {'Válvula gem/sim (min)':22s}")
        for periodo, n, rg, rs, mg, ms in filas_tabla:
            print(f"{periodo:10s} S{n:<5d} {rg:>5.1f}% / {rs:>5.1f}%   {mg:>5d} / {ms:>5d}")
        print("\nMedia por sector (4 periodos)")
        for n, m in medias.items():
            print(f"  S{n}: rango {m['banda_gemelo_pct']:.1f}% / {m['banda_real_pct']:.1f}% · "
                  f"válvula {m['min_gemelo']:.1f} / {m['min_real']:.1f} min")

    return {"filas": filas_tabla, "medias": medias}

if __name__ == "__main__":
    main()
