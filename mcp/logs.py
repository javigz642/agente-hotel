"""Configura el logging en formato JSON hacia stderr para no interferir con la salida estándar"""

import json
import logging
import sys
from datetime import datetime, timezone


class FormatoJSON(logging.Formatter):
    def format(self, registro: logging.LogRecord) -> str:
        evento = {
            "ts": datetime.fromtimestamp(registro.created, tz=timezone.utc).isoformat(timespec="milliseconds"),
            "nivel": registro.levelname,
            "servicio": registro.name,
            "evento": registro.getMessage(),
        }
        evento.update(getattr(registro, "campos", {}))  # campos extra
        return json.dumps(evento, ensure_ascii=False, default=str)


def configurar(nombre: str, nivel: int = logging.INFO) -> logging.Logger:
    manejador = logging.StreamHandler(sys.stderr)
    manejador.setFormatter(FormatoJSON())
    raiz = logging.getLogger()
    raiz.handlers[:] = [manejador]
    raiz.setLevel(nivel)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    return logging.getLogger(nombre)
