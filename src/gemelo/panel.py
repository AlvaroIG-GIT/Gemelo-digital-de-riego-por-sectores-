"""Panel web del gemelo (REQ-20, 27, 28, 29, 31, 32). Servidor HTTP sin dependencias externas.

    python iniciar_panel.py                 # abre http://127.0.0.1:8080

Rutas:  GET /  ·  /api/estado  ·  /api/estimacion  ·  /api/eventos (SSE)  ·  /api/maqueta  ·  /api/serie  ·  /api/historico
        POST /api/control  ·  /api/escenario
El panel solo escucha en 127.0.0.1: no hay autenticación (los roles del REQ-33 quedan pendientes).
"""
from __future__ import annotations
import argparse
import collections
import json
import signal
import threading
import time
import webbrowser
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from . import decision as dec
from .mensajes import leer_k
from .modelo import predecir
from .servicios import _lista_prevision
from .simulador import iso

WEB = Path(__file__).resolve().parent / "panel_web"
RAIZ = Path(__file__).resolve().parents[2]


class Panel:
    def __init__(self, sistema, velocidad: float = 600.0, pausado: bool = False):
        self.s = sistema
        self.lock = threading.RLock()
        self.cond = threading.Condition()
        self.version = 0
        self.velocidad = velocidad
        self.pausado = pausado
        self.alertas = collections.deque(maxlen=60)
        self._alerta_seq = 0
        self._parar = threading.Event()
        self._real = {n: collections.deque(maxlen=600) for n in sistema.simulador.sectores}
        self._dia_previo: dict = {}
        sistema.bus.suscribir("arn/+/dia", self._alerta_dia, recibir_retenidos=False)
        sistema.bus.suscribir("arn/sys/link", self._alerta_enlace, recibir_retenidos=False)
        self._enlace_previo = 1

    def _alerta(self, k: str, nivel: str, texto: str) -> None:
        self._alerta_seq += 1
        self.alertas.appendleft({"id": self._alerta_seq, "k": k, "nivel": nivel, "texto": texto})

    def _alerta_dia(self, topic, p):
        n = p["tag"].split(".")[1][1:]
        previo, self._dia_previo[n] = self._dia_previo.get(n, 0), p["v"]
        if p["v"] == 0 and previo == 0:
            return
        etiqueta = {0: ("info", "sonda correcta de nuevo"), 1: ("alta", "sonda SOSPECHOSA"), 2: ("media", "sin dato de la sonda")}
        nivel, texto = etiqueta[p["v"]]
        motivo = f": {p['motivo']}" if p.get("motivo") else ""
        self._alerta(p["k"], nivel, f"Sector {p['tag'].split('.')[1][1:]}: {texto}{motivo}")

    def _alerta_enlace(self, topic, p):
        if p["v"] != self._enlace_previo:
            self._enlace_previo = p["v"]
            self._alerta(p["k"], "alta" if p["v"] == 0 else "info",
                         "Enlace con el activo caído: el gemelo sigue decidiendo con el modelo" if p["v"] == 0
                         else "Enlace con el activo restablecido")

    def _avanzar(self) -> None:
        sim = self.s.simulador
        sim.avanzar()
        if sim.modo == "lazo_cerrado":
            for n in sim.sectores:
                self._real[n].append((iso(sim.k), round(sim.th[n], 2)))

    def precalentar(self, horas: float) -> None:
        with self.lock:
            for _ in range(int(horas * 6)):
                if self.s.simulador.fin_de_datos:
                    break
                self._avanzar()
        self._notificar()

    def _notificar(self) -> None:
        with self.cond:
            self.version += 1
            self.cond.notify_all()

    def iniciar(self) -> None:
        threading.Thread(target=self._bucle, daemon=True).start()

    def detener(self) -> None:
        self._parar.set()
        self._notificar()

    def _bucle(self) -> None:
        while not self._parar.is_set():
            if self.pausado or self.s.simulador.fin_de_datos:
                time.sleep(0.05)
                continue
            inicio = time.time()
            with self.lock:
                self._avanzar()
            self._notificar()
            time.sleep(max(0.0, 600.0 / self.velocidad - (time.time() - inicio)))

    def estado(self) -> dict:
        with self.lock:
            sim, bus, maq = self.s.simulador, self.s.bus, self.s.maqueta
            ret = bus.retenidos()
            sectores = []
            for n in sorted(self.s.modelo.sectores):
                sec = maq.sector(n)
                sectores.append({
                    "numero": n, "id": sec.id, "nombre": sec.nombre, "rol": sec.rol, "banda": list(sec.banda),
                    "rango_validado": list(self.s.modelo.configs[n].rango_validado),
                    "sm": ret.get(f"arn/s{n}/sm"), "est": ret.get(f"arn/s{n}/est"), "pred3h": self._pred3h_con_horizontes(n, ret),
                    "valvula": (ret.get(f"arn/s{n}/vlv") or {}).get("v"), "dia": ret.get(f"arn/s{n}/dia"),
                    "trayectoria": (ret.get(f"arn/s{n}/pred3h") or {}).get("trayectoria"),
                    "real": round(sim.th[n], 2) if sim.modo == "lazo_cerrado" else None,
                    "sombra": round(sim.th_sombra[n], 2) if sim.modo == "lazo_cerrado" else None,
                    "comparativa": self._comparativa(n),
                    "atascada": n in sim.atascadas, "minutos_hoy": self.s.decision.minutos_hoy.get(n, 0)})
            tags = {p["tag"]: {"v": p["v"], "q": p["q"], "k": p["k"]} for p in ret.values()
                    if isinstance(p, dict) and "tag" in p and not isinstance(p["v"], list)}
            return {
                "k": iso(sim.k), "modo": sim.modo, "pausado": self.pausado, "velocidad": self.velocidad,
                "enlace": (ret.get("arn/sys/link") or {}).get("v", 1), "sectores": sectores, "tags": tags,
                "decisiones": [
                    {"k": iso(d.k), "sector": d.sector, "minutos": d.minutos, "motivo": d.motivo,
                     "anulada": d.anulada}
                    for d in reversed(self.s.decision.decisiones)
                    if d.minutos > 0 or d.anulada
                ][:30],
                "alertas": list(self.alertas)[:25],
                "ordenes_perdidas": len(sim.ordenes_perdidas)}

    def _pred3h_con_horizontes(self, n: int, ret: dict):
        msg = ret.get(f"arn/s{n}/pred3h")
        if not isinstance(msg, dict):
            return msg
        out = dict(msg)
        prev = dict(out.get("previsiones") or {})
        tray = out.get("trayectoria") or []
        if tray:
            if "1h" not in prev:
                prev["1h"] = tray[min(5, len(tray) - 1)]
            if "3h" not in prev and out.get("v") is not None:
                prev["3h"] = out["v"]
            if "6h" not in prev:
                # Extrapolación lineal suave a partir de la trayectoria de 3h si el modelo solo emite hasta 3h
                base = tray[0] if len(tray) > 0 else out.get("v", 0)
                fin = tray[-1] if len(tray) > 0 else out.get("v", 0)
                prev["6h"] = round(max(0.0, min(100.0, fin + (fin - base))), 1)
        out["previsiones"] = prev
        return out

    def _comparativa(self, n: int):
        sim = self.s.simulador
        st = sim.stats[n]
        if sim.modo != "lazo_cerrado" or st["pasos"] == 0:
            return None
        caudal = self.s.maqueta.sector(n).caudal_lmin
        pasos = st["pasos"]
        litros_gemelo, litros_real = st["min_gemelo"] * caudal, st["min_real"] * caudal
        return {"horas": round(pasos / 6, 1),
                "banda_gemelo": round(100 * st["banda_gemelo"] / pasos, 1),
                "banda_real": round(100 * st["banda_real"] / pasos, 1),
                "min_gemelo": round(st["min_gemelo"]), "min_real": round(st["min_real"]),
                "litros_gemelo": round(litros_gemelo), "litros_real": round(litros_real),
                "ahorro_pct": round(100 * (1 - litros_gemelo / litros_real), 1) if litros_real > 0 else None}

    def control(self, accion: str, datos: dict) -> dict:
        with self.lock:
            sim = self.s.simulador
            if accion == "pausar":
                self.pausado = True
            elif accion == "reanudar":
                self.pausado = False
            elif accion == "velocidad":
                self.velocidad = min(14400.0, max(1.0, float(datos["valor"])))
            elif accion == "cortar_enlace":
                sim.cortar_enlace()
            elif accion == "restaurar_enlace":
                sim.restaurar_enlace()
            elif accion == "atascar":
                n = int(datos["sector"])
                sim.atascar_sonda(n)
                self._alerta(iso(sim.k), "media",
                             f"Sector {n}: sonda congelada manualmente (se marcará sospechosa tras 2 h simuladas)")
            elif accion == "liberar":
                n = int(datos["sector"])
                sim.liberar_sonda(n)
                self._alerta(iso(sim.k), "info", f"Sector {n}: sonda liberada manualmente")
            elif accion == "anular":
                n = int(datos["sector"])
                self.s.bus.publicar(f"arn/s{n}/anular", {"k": iso(sim.k)})
            elif accion == "limpiar_alertas":
                self.alertas.clear()
            else:
                raise ValueError(f"Acción desconocida: {accion}")
        self._notificar()
        return {"ok": True}

    def escenario(self, sector: int, factor_rad: float, factor_lluvia: float) -> dict:
        with self.lock:
            d = self.s.decision
            est, sec = d.est.get(sector), self.s.maqueta.sector(sector)
            k = leer_k(iso(self.s.simulador.k))
            rad = _lista_prevision(d.prev, "rad", k, dec.PASOS_HORIZONTE)
            lluvia = _lista_prevision(d.prev, "rain", k, dec.PASOS_HORIZONTE)
            if est is None or rad is None or lluvia is None:
                raise ValueError("Todavía no hay estimación o previsión: deja avanzar la simulación")
            p = d.configs[sector].parametros
            rad = tuple(r * factor_rad for r in rad)
            lluvia = tuple(x * factor_lluvia for x in lluvia)
            ventana = k.replace(hour=9, minute=0)
            decision = dec.decidir(sec, est[0], dec.Prevision(rad, lluvia), p, ventana)
            n = [0.0] * dec.PASOS_HORIZONTE
            con = [min(1.0, max(0.0, (decision.minutos - j * 10) / 10.0)) for j in range(dec.PASOS_HORIZONTE)]
            return {"sector": sector, "humedad_actual": round(est[0], 1), "banda": list(sec.banda),
                    "sin_riego_3h": round(predecir(est[0], n, list(rad), list(lluvia), p)[-1], 1),
                    "minutos": decision.minutos, "motivo": decision.motivo,
                    "con_decision_3h": round(predecir(est[0], con, list(rad), list(lluvia), p)[-1], 1),
                    "aviso": "Escenario sobre el modelo: no se ejecuta ninguna orden. La radiación sustituye a la temperatura."}

    def estimacion(self, sector: int, horas: int) -> dict:
        with self.lock:
            msg = self.s.bus.ultimo(f"arn/s{sector}/pred3h")
            est = self.s.bus.ultimo(f"arn/s{sector}/est")
            if msg is None or est is None:
                raise ValueError("Todavía no hay estimación para ese sector")
            previsiones = msg.get("previsiones", {})
            if f"{horas}h" not in previsiones:
                raise ValueError("horas debe ser 1, 3 o 6")
            return {"sector": sector, "horas": horas, "humedad_prevista": previsiones[f"{horas}h"],
                    "humedad_actual": est["v"], "valida": est.get("valido", True), "motivo": est.get("motivo", ""),
                    "k": msg["k"], "tag": msg["tag"], "supuesto": "sin riego adicional"}

    def serie(self, sector: int, horas: float) -> dict:
        hist = self.s.historico
        if hist is None:
            return {"sm": [], "est": [], "vlv": [], "real": [], "pred": []}
        hasta = leer_k(iso(self.s.simulador.k))
        desde = (hasta - timedelta(hours=horas)).strftime("%Y-%m-%dT%H:%M:%SZ")
        tag = self.s.maqueta.tag
        return {"sm": [[m["k"], m["v"], m["q"]] for m in hist.consultar(tag(sector, "SM"), desde)],
                "est": [[m["k"], m["v"]] for m in hist.consultar(tag(sector, "EST"), desde)],
                "vlv": [[m["k"], m["v"]] for m in hist.consultar(tag(sector, "VLV"), desde)],
                "pred": [[m["k"], m["v"]] for m in hist.consultar(tag(sector, "PRED3H"), desde)],
                "real": [[k, v] for k, v in self._real.get(sector, []) if k >= desde]}


def crear_servidor(panel: Panel, host: str = "127.0.0.1", puerto: int = 8080) -> ThreadingHTTPServer:
    class Manejador(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _json(self, datos, codigo=200):
            cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def do_GET(self):
            url = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                if url.path in ("/", "/index.html"):
                    cuerpo = (WEB / "index.html").read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(cuerpo)))
                    self.end_headers()
                    self.wfile.write(cuerpo)
                elif url.path == "/api/estado":
                    self._json(panel.estado())
                elif url.path == "/api/estimacion":
                    self._json(panel.estimacion(int(q.get("sector", 4)), int(q.get("horas", 3))))
                elif url.path == "/api/maqueta":
                    self._json(panel.s.maqueta.datos)
                elif url.path == "/api/serie":
                    self._json(panel.serie(int(q.get("sector", 4)), float(q.get("horas", 24))))
                elif url.path == "/api/historico":
                    if panel.s.historico is None:
                        raise ValueError("El histórico no está activado")
                    self._json(panel.s.historico.consultar(q["tag"], q.get("desde"), q.get("hasta"),
                                                           int(q["limite"]) if "limite" in q else None,
                                                           q.get("sesion", "actual")))
                elif url.path == "/api/sesiones":
                    if panel.s.historico is None:
                        raise ValueError("El histórico no está activado")
                    self._json(panel.s.historico.sesiones())
                elif url.path == "/api/eventos":
                    self._eventos()
                else:
                    self._json({"error": "no existe"}, 404)
            except (ValueError, KeyError) as e:
                self._json({"error": str(e)}, 400)

        def do_POST(self):
            largo = int(self.headers.get("Content-Length", 0))
            try:
                datos = json.loads(self.rfile.read(largo) or b"{}")
                if self.path == "/api/control":
                    self._json(panel.control(datos["accion"], datos))
                elif self.path == "/api/escenario":
                    self._json(panel.escenario(int(datos["sector"]), float(datos.get("factor_rad", 1.0)),
                                               float(datos.get("factor_lluvia", 1.0))))
                else:
                    self._json({"error": "no existe"}, 404)
            except (ValueError, KeyError, json.JSONDecodeError) as e:
                self._json({"error": str(e)}, 400)

        def _eventos(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            visto = -1
            try:
                while not panel._parar.is_set():
                    with panel.cond:
                        panel.cond.wait_for(lambda: panel.version != visto or panel._parar.is_set(), timeout=2.0)
                        visto = panel.version
                    self.wfile.write(b"data: " + json.dumps(panel.estado(), ensure_ascii=False).encode("utf-8") + b"\n\n")
                    self.wfile.flush()
                    time.sleep(0.12)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    servidor = ThreadingHTTPServer((host, puerto), Manejador)
    servidor.daemon_threads = True
    return servidor


def crear_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Panel web del gemelo digital de riego")
    ap.add_argument("--sectores", type=int, nargs="+", default=[1, 4, 5])
    ap.add_argument("--inicio", default="2025-06-10T00:00", help="instante de arranque (por defecto, un periodo con riego real denso)")
    ap.add_argument("--modo", choices=["lazo_cerrado", "reproduccion"], default="lazo_cerrado")
    ap.add_argument("--velocidad", type=float, default=600.0, help="factor frente al tiempo real (x600 = 1 paso/s)")
    ap.add_argument("--precalentar", type=float, default=12.0, help="horas simuladas antes de abrir el panel")
    ap.add_argument("--host", default="127.0.0.1", help="en un contenedor se usa 0.0.0.0 (el puerto se publica solo en local)")
    ap.add_argument("--puerto", type=int, default=8080)
    ap.add_argument("--historico", default=str(RAIZ / "salidas_ejecucion" / "historico.sqlite"))
    ap.add_argument("--conservar-historico", action="store_true",
                    help="no borra el histórico al arrancar: cada arranque añade una sesión nueva")
    ap.add_argument("--sin-navegador", action="store_true")
    return ap


def main(argv=None) -> None:
    from .sistema import crear_sistema
    a = crear_parser().parse_args(argv)

    ruta = Path(a.historico)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if ruta.exists() and not a.conservar_historico:
        ruta.unlink()
        for sufijo in ("-wal", "-shm"):
            Path(str(ruta) + sufijo).unlink(missing_ok=True)
    sistema = crear_sistema(RAIZ, a.sectores, datetime.fromisoformat(a.inicio), a.modo, ruta_historico=ruta)
    panel = Panel(sistema, a.velocidad)
    panel.precalentar(a.precalentar)
    panel.iniciar()
    servidor = crear_servidor(panel, host=a.host, puerto=a.puerto)
    url = f"http://127.0.0.1:{a.puerto}"
    print(f"Panel del gemelo en {url}   (Ctrl+C para parar)", flush=True)
    if not a.sin_navegador:
        webbrowser.open(url)

    def parar(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, parar)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        panel.detener()
        servidor.server_close()
        if sistema.historico:
            sistema.historico.cerrar()
        print("Panel detenido; histórico guardado.", flush=True)


if __name__ == "__main__":
    main()