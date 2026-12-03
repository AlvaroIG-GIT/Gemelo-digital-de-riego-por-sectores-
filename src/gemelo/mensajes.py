"""Mensajes V/Q/K (REQ-02): valor, calidad y marca temporal ISO 8601 en UTC."""
from __future__ import annotations
import json
import re
from datetime import datetime, timezone
from .calidad import CALIDADES

_RE_K = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_RE_TAG = re.compile(r"^ARN\.(S\d+|WX|SYS)\.[A-Z0-9_]+$")


def formato_k(momento: datetime) -> str:
    """Convierte un instante con zona horaria a texto ISO 8601 en UTC."""
    if momento.tzinfo is None:
        raise ValueError("La marca temporal debe llevar zona horaria (se espera UTC).")
    return momento.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def leer_k(texto: str) -> datetime:
    if not _RE_K.match(texto):
        raise ValueError(f"Marca temporal no válida: {texto!r}")
    return datetime.strptime(texto, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def crear(tag: str, v, q: str, k: datetime, **extra) -> dict:
    msg = {"tag": tag, "v": v, "q": q, "k": formato_k(k), **extra}
    validar(msg)
    return msg


def validar(msg: dict) -> None:
    """Lanza ValueError si el mensaje no cumple la estructura del documento 03."""
    for campo in ("tag", "v", "q", "k"):
        if campo not in msg:
            raise ValueError(f"Falta el campo {campo!r}")
    if not _RE_TAG.match(str(msg["tag"])):
        raise ValueError(f"Tag con formato no válido: {msg['tag']!r}")
    if msg["q"] not in CALIDADES:
        raise ValueError(f"Calidad no válida: {msg['q']!r}")
    v = msg["v"]
    if isinstance(v, list):                       # previsiones: lista de valores numéricos
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
            raise ValueError("Una previsión debe ser una lista de números")
    elif v is not None and (isinstance(v, bool) or not isinstance(v, (int, float))):
        raise ValueError("El valor debe ser numérico o nulo")
    if not _RE_K.match(str(msg["k"])):
        raise ValueError(f"Marca temporal no válida: {msg['k']!r}")


def a_json(msg: dict) -> str:
    validar(msg)
    return json.dumps(msg, ensure_ascii=False)
