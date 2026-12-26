# Imports en tres grupos separados por una línea en blanco: librería estándar, externas y propios
import os
import sys
import time
from datetime import date, timedelta

import httpx
from mcp.server.mcpserver import MCPServer
from starlette.requests import Request
from starlette.responses import JSONResponse

import logs

# Antes de MCPServer(): así su basicConfig ve que la raíz ya tiene handler y no añade el de Rich.
# Todos los logs salen en JSON por stderr; en stdio, stdout es solo para JSON-RPC.
# Nombres de evento comunes a las dos tools (tool_ok, argumentos_invalidos, no_encontrada, fuera_de_rango,
# api_error): el campo "tool" dice de cuál viene cada uno.
log = logs.configurar("servidor-hotel")

mcp = MCPServer("servidor-hotel")

# ---- Reservas falsas (tarea 1.1) ----
# Lo FIJO de cada reserva. Las fechas NO se guardan: se calculan en cada consulta como hoy + N días,
# porque la previsión del tiempo solo llega a hoy + 15 y el servidor puede llevar semanas arrancado.
# "entrada_en_dias" y "salida_en_dias" son internos: NO salen en la respuesta de consultar_reserva.
# Los nombres de los hoteles tienen que coincidir con hoteles.txt (tarea 6.1).
RESERVAS = {
    # La conversación de Marta: toda la estancia tiene previsión
    "4821": {
        "titular": "Marta",
        "estado": "confirmada",
        "hotel": "Hotel Sevilla Centro",
        "ciudad": "Sevilla",
        "entrada_en_dias": 5,
        "salida_en_dias": 8,
        "precio_total_eur": 285.00,
    },
    # Una estancia inminente
    "1357": {
        "titular": "Javier",
        "estado": "confirmada",
        "hotel": "Hotel Madrid Retiro",
        "ciudad": "Madrid",
        "entrada_en_dias": 1,
        "salida_en_dias": 3,
        "precio_total_eur": 240.00,
    },
    # Previsión parcial: la salida (hoy + 18) pasa del límite de hoy + 15
    "2468": {
        "titular": "Lucía",
        "estado": "confirmada",
        "hotel": "Hotel Barcelona Mar",
        "ciudad": "Barcelona",
        "entrada_en_dias": 13,
        "salida_en_dias": 18,
        "precio_total_eur": 650.00,
    },
    # Fechas fuera de rango del tiempo
    "9001": {
        "titular": "Andrés",
        "estado": "confirmada",
        "hotel": "Hotel Valencia Turia",
        "ciudad": "Valencia",
        "entrada_en_dias": 30,
        "salida_en_dias": 33,
        "precio_total_eur": 270.00,
    },
    # Existe, pero está cancelada
    "3141": {
        "titular": "Carmen",
        "estado": "cancelada",
        "hotel": "Hotel Bilbao Ría",
        "ciudad": "Bilbao",
        "entrada_en_dias": 4,
        "salida_en_dias": 6,
        "precio_total_eur": 190.00,
    },
}

CIELO = {
    0: "despejado",
    1: "mayormente despejado",
    2: "parcialmente nuboso",
    3: "nublado",
    45: "niebla",
    48: "niebla",
    51: "llovizna",
    53: "llovizna",
    55: "llovizna",
    56: "llovizna helada",
    57: "llovizna helada",
    61: "lluvia débil",
    63: "lluvia",
    65: "lluvia fuerte",
    66: "lluvia helada",
    67: "lluvia helada",
    71: "nieve débil",
    73: "nieve",
    75: "nieve fuerte",
    77: "granizo fino",
    80: "chubascos",
    81: "chubascos",
    82: "chubascos fuertes",
    85: "chubascos de nieve",
    86: "chubascos de nieve",
    95: "tormenta",
    96: "tormenta con granizo",
    99: "tormenta con granizo",
}


# ---- Fechas relativas a hoy ----
def poner_fechas(reserva: dict) -> dict:
    dia_actual = date.today()
    fecha_entrada = dia_actual + timedelta(days=reserva["entrada_en_dias"])
    fecha_salida = dia_actual + timedelta(days=reserva["salida_en_dias"])

    return {
        "titular": reserva["titular"],
        "estado": reserva["estado"],
        "hotel": reserva["hotel"],
        "ciudad": reserva["ciudad"],
        "fecha_entrada": fecha_entrada.isoformat(),
        "fecha_salida": fecha_salida.isoformat(),
        "precio_total_eur": reserva["precio_total_eur"],
    }


@mcp.tool()
def consultar_reserva(numero: str) -> dict:
    """Devuelve el titular, el estado (confirmada o cancelada), el hotel, la ciudad, las fechas de entrada
    y salida (YYYY-MM-DD) y el precio total en euros de una reserva.

    Args:
        numero: número de reserva de 4 cifras, por ejemplo "4821"
    """
    numero_normalizado = numero.strip().lstrip("#")
    if not (numero_normalizado.isdigit() and len(numero_normalizado) == 4):
        # "numero" tal como llegó: así se ve qué mandó el LLM ("#48 21", "cuatro ocho...")
        log.warning(
            "argumentos_invalidos",
            extra={"campos": {"tool": "consultar_reserva", "motivo": "formato_numero", "numero": numero}},
        )
        return {"error": "El número de reserva debe tener 4 cifras, por ejemplo 4821"}

    reserva = RESERVAS.get(numero_normalizado)
    if reserva is None:
        log.warning("no_encontrada", extra={"campos": {"tool": "consultar_reserva", "numero": numero_normalizado}})
        return {"error": f"No existe la reserva {numero_normalizado}"}

    log.info("tool_ok", extra={"campos": {"tool": "consultar_reserva", "numero": numero_normalizado}})
    return poner_fechas(reserva)


URL_GEOCODING = "https://geocoding-api.open-meteo.com/v1/search"
URL_FORECAST = "https://api.open-meteo.com/v1/forecast"

# Texto exacto del error 1 de DISEÑO.md: lo usan tres comprobaciones distintas
ERROR_ARGUMENTOS = "Indica una ciudad y fechas con el formato AAAA-MM-DD; 'hasta' no puede ser anterior a 'desde'"


def milisegundos(t0: float) -> int:
    """Milisegundos desde t0. perf_counter es un reloj que solo avanza: no salta si el sistema cambia la hora."""
    return round((time.perf_counter() - t0) * 1000)


@mcp.tool()
async def tiempo_en_destino(ciudad: str, desde: str, hasta: str) -> dict:
    """Devuelve la previsión del tiempo día a día en una ciudad: temperatura máxima y mínima (°C),
    probabilidad de lluvia (%) y estado del cielo.

    Solo hay previsión desde hoy hasta hoy + 15 días. Si 'hasta' pasa de ese límite, devuelve
    los días que sí tienen previsión y añade un aviso.

    Args:
        ciudad: nombre de la ciudad, por ejemplo "Sevilla"
        desde: primer día, con el formato YYYY-MM-DD, por ejemplo "2027-01-04"
        hasta: último día (incluido), con el formato YYYY-MM-DD; igual o posterior a 'desde'
    """
    # Las tres comprobaciones del error 1 devuelven el mismo texto: "motivo" en el log dice cuál falló
    # 1. Ciudad vacía (strip() elimina espacios en blanco, así " " pasa a ser "")
    if not ciudad.strip():
        log.warning("argumentos_invalidos", extra={"campos": {"tool": "tiempo_en_destino", "motivo": "ciudad_vacia"}})
        return {"error": ERROR_ARGUMENTOS}

    # 2. Convertir desde y hasta de texto a date
    try:
        fecha_desde = date.fromisoformat(desde)
        fecha_hasta = date.fromisoformat(hasta)
    except ValueError:
        log.warning(
            "argumentos_invalidos",
            extra={"campos": {"tool": "tiempo_en_destino", "motivo": "fecha_invalida", "desde": desde, "hasta": hasta}},
        )
        return {"error": ERROR_ARGUMENTOS}

    # 3. hasta anterior a desde
    if fecha_hasta < fecha_desde:
        log.warning(
            "argumentos_invalidos",
            extra={
                "campos": {
                    "tool": "tiempo_en_destino",
                    "motivo": "rango_invertido",
                    "desde": fecha_desde,
                    "hasta": fecha_hasta,
                }
            },
        )
        return {"error": ERROR_ARGUMENTOS}

    # 4. Calcular hoy (una sola vez) y el último día con previsión (15 días desde hoy = 16 días en total)
    hoy = date.today()
    limite = hoy + timedelta(days=15)

    # 5. desde antes de hoy o después del límite
    if fecha_desde < hoy or fecha_desde > limite:
        log.warning(
            "fuera_de_rango",
            extra={
                "campos": {"tool": "tiempo_en_destino", "desde": fecha_desde, "hasta": fecha_hasta, "limite": limite}
            },
        )
        return {"error": f"Solo hay previsión desde hoy hasta el {limite.isoformat()}"}

    # 6. Caso intermedio: si hasta pasa del límite, recortar y preparar aviso (primer día SIN previsión)
    aviso = None
    if fecha_hasta > limite:
        fecha_hasta = limite
        aviso = f"Sin previsión a partir del {(limite + timedelta(days=1)).isoformat()}"

    # 7. Open-Meteo: geocoding (ciudad -> coordenadas) y forecast (coordenadas y fechas -> previsión)
    ciudad = ciudad.strip()
    # El cronómetro empieza aquí y no al principio de la función: mide solo la red (las dos llamadas a Open-Meteo)
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=10) as cliente:  # un solo cliente para las dos llamadas
            r = await cliente.get(URL_GEOCODING, params={"name": ciudad, "count": 1, "language": "es"})
            r.raise_for_status()
            encontradas = r.json().get("results")

            # 8. Ciudad no encontrada: la API responde 200 sin la clave "results" (no es una excepción)
            if not encontradas:
                log.warning(
                    "no_encontrada",
                    extra={"campos": {"tool": "tiempo_en_destino", "ciudad": ciudad, "ms": milisegundos(t0)}},
                )
                return {"error": f"No encuentro la ciudad {ciudad}"}
            lugar = encontradas[0]  # "results" es una lista: nos quedamos con el primero (count=1)

            r = await cliente.get(
                URL_FORECAST,
                params={
                    "latitude": lugar["latitude"],
                    "longitude": lugar["longitude"],
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
                    "start_date": fecha_desde.isoformat(),  # las fechas ya validadas y recortadas, siempre YYYY-MM-DD
                    "end_date": fecha_hasta.isoformat(),
                    "timezone": "auto",
                },
            )
            r.raise_for_status()
            diario = r.json()["daily"]
    except httpx.HTTPError as e:  # 4xx/5xx, tiempo agotado o sin red
        # ERROR y no WARNING: es el único caso que no es culpa de la entrada y en el que alguien tendría que actuar.
        # El nombre de la clase distingue el fallo (str(e) de un ReadTimeout es "").
        campos = {"tool": "tiempo_en_destino", "ciudad": ciudad, "tipo_error": type(e).__name__, "ms": milisegundos(t0)}
        if isinstance(e, httpx.HTTPStatusError):  # solo esta excepción tiene respuesta y, por tanto, código HTTP
            campos["codigo_http"] = e.response.status_code
        log.error("api_error", extra={"campos": campos})
        return {"error": "El servicio del tiempo no responde ahora mismo; inténtalo más tarde"}
    ms = milisegundos(t0)

    # 9. De columnas (una lista por variable) a filas (un dict por día)
    dias = []
    for fecha, maxima, minima, lluvia, codigo in zip(
        diario["time"],
        diario["temperature_2m_max"],
        diario["temperature_2m_min"],
        diario["precipitation_probability_max"],
        diario["weather_code"],
        strict=True,  # si las listas no miden lo mismo, error en vez de cortar en silencio
    ):
        dias.append(
            {
                "fecha": fecha,
                "max_c": round(maxima),
                "min_c": round(minima),
                "lluvia_pct": lluvia,
                "cielo": CIELO.get(codigo, "desconocido"),  # un código nuevo no rompe la tool
            }
        )

    # 10. El aviso solo aparece si se recortó el rango
    resultado = {"ciudad": f"{lugar['name']}, {lugar['country']}", "dias": dias}
    if aviso:
        resultado["aviso"] = aviso
    # La ciudad pedida y la que eligió el geocoding: así se ve si "Santiago" acabó en Chile
    log.info(
        "tool_ok",
        extra={
            "campos": {
                "tool": "tiempo_en_destino",
                "ciudad": ciudad,
                "encontrada": resultado["ciudad"],
                "dias": len(dias),
                "recortado": aviso is not None,
                "ms": ms,
            }
        },
    )
    return resultado


# ---- Health check (tarea 1.5): una ruta HTTP normal, no MCP; solo existe en modo HTTP ----
@mcp.custom_route("/salud", methods=["GET"])
async def salud(request: Request) -> JSONResponse:
    """Health check: lo que consulta la sonda de Azure (o el navegador) para saber si el servidor responde."""
    # Nombre y tools salen del propio servidor: si se añade una tool, /salud no se queda desfasado
    tools = [tool.name for tool in await mcp.list_tools()]
    return JSONResponse({"estado": "ok", "servidor": mcp.name, "tools": tools})


if __name__ == "__main__":
    # El mismo código en los dos sitios; solo cambia la configuración (variable de entorno):
    # en local (Claude Code, tests), stdio; en la nube (Docker), HTTP, porque el cliente está en otra máquina.
    # "or" y no un valor por defecto en get(): así una variable vacía (MCP_TRANSPORT=) también cuenta como stdio.
    # strip() y lower() perdonan las erratas inofensivas: "HTTP" o "http " son http.
    valor = os.environ.get("MCP_TRANSPORT") or "stdio"
    transporte = valor.strip().lower()
    if transporte not in ("stdio", "http"):
        # Fail fast: un error de configuración tiene que romper el arranque. Si cayera en stdio en silencio, en el
        # contenedor leería EOF, saldría con código 0 y la nube lo reiniciaría en bucle sin decir por qué.
        log.error("transporte_invalido", extra={"campos": {"valor": valor, "validos": ["stdio", "http"]}})
        sys.exit(2)  # 2 = error de uso o configuración (la misma convención que argparse); 1 = error en ejecución
    log.info("arranque", extra={"campos": {"transporte": transporte}})
    if transporte == "http":
        # 0.0.0.0 = escuchar en todas las interfaces: obligatorio dentro de un contenedor (con 127.0.0.1 solo se oiría
        # a sí mismo). Quién puede entrar no lo decide el código, sino el cortafuegos de la nube.
        mcp.run("streamable-http", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))  # noqa: S104
    else:
        mcp.run()
