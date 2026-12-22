# Imports: primero la librería estándar y, tras una línea en blanco, las externas
from datetime import date, timedelta

import httpx
from mcp.server.mcpserver import MCPServer

mcp =MCPServer("servidor-hotel")

# ---- Reservas falsas (tarea 1.1) ----
# Lo FIJO de cada reserva. Las fechas NO se guardan: se calculan en cada consulta como hoy + N días,
# porque la previsión del tiempo solo llega a hoy + 15 y el servidor puede llevar semanas arrancado.
# "entrada_en_dias" y "salida_en_dias" son internos: NO salen en la respuesta de consultar_reserva.
# Los nombres de los hoteles tienen que coincidir con hoteles.txt (tarea 6.1).
RESERVAS = {
    # La conversación de Marta: toda la estancia tiene previsión
    "4821": {"titular": "Marta", "estado": "confirmada", "hotel": "Hotel Sevilla Centro", "ciudad": "Sevilla",
             "entrada_en_dias": 5, "salida_en_dias": 8, "precio_total_eur": 285.00},
    # Una estancia inminente
    "1357": {"titular": "Javier", "estado": "confirmada", "hotel": "Hotel Madrid Retiro", "ciudad": "Madrid",
             "entrada_en_dias": 1, "salida_en_dias": 3, "precio_total_eur": 240.00},
    # Previsión parcial: la salida (hoy + 18) pasa del límite de hoy + 15
    "2468": {"titular": "Lucía", "estado": "confirmada", "hotel": "Hotel Barcelona Mar", "ciudad": "Barcelona",
             "entrada_en_dias": 13, "salida_en_dias": 18, "precio_total_eur": 650.00},
    # Fechas fuera de rango del tiempo
    "9001": {"titular": "Andrés", "estado": "confirmada", "hotel": "Hotel Valencia Turia", "ciudad": "Valencia",
             "entrada_en_dias": 30, "salida_en_dias": 33, "precio_total_eur": 270.00},
    # Existe, pero está cancelada
    "3141": {"titular": "Carmen", "estado": "cancelada", "hotel": "Hotel Bilbao Ría", "ciudad": "Bilbao",
             "entrada_en_dias": 4, "salida_en_dias": 6, "precio_total_eur": 190.00},
}

CIELO = {
    0: "despejado", 1: "mayormente despejado", 2: "parcialmente nuboso", 3: "nublado",
    45: "niebla", 48: "niebla",
    51: "llovizna", 53: "llovizna", 55: "llovizna", 56: "llovizna helada", 57: "llovizna helada",
    61: "lluvia débil", 63: "lluvia", 65: "lluvia fuerte", 66: "lluvia helada", 67: "lluvia helada",
    71: "nieve débil", 73: "nieve", 75: "nieve fuerte", 77: "granizo fino",
    80: "chubascos", 81: "chubascos", 82: "chubascos fuertes", 85: "chubascos de nieve", 86: "chubascos de nieve",
    95: "tormenta", 96: "tormenta con granizo", 99: "tormenta con granizo",
}

# ---- Fechas relativas a hoy ----
def poner_fechas(reserva: dict) -> dict:
    dia_actual = date.today()
    fecha_entrada = dia_actual + timedelta(days=reserva["entrada_en_dias"])
    fecha_salida = dia_actual + timedelta(days=reserva["salida_en_dias"])

    return {"titular": reserva["titular"],
            "estado": reserva["estado"],
            "hotel": reserva["hotel"],
            "ciudad": reserva["ciudad"],
            "fecha_entrada": fecha_entrada.isoformat(),
            "fecha_salida": fecha_salida.isoformat(),
            "precio_total_eur": reserva["precio_total_eur"]}

@mcp.tool()
def consultar_reserva(numero: str) -> dict:
    """Devuelve el titular, el estado (confirmada o cancelada), el hotel, la ciudad, las fechas de entrada
    y salida (YYYY-MM-DD) y el precio total en euros de una reserva.

    Args:
        numero: número de reserva de 4 cifras, por ejemplo "4821"
    """
    numero_normalizado = numero.strip().lstrip("#")
    if not (numero_normalizado.isdigit() and len(numero_normalizado) == 4):
        return {"error": "El número de reserva debe tener 4 cifras, por ejemplo 4821"}

    reserva = RESERVAS.get(numero_normalizado)
    if reserva is None:
        return {"error": f"No existe la reserva {numero_normalizado}"}

    return poner_fechas(reserva)

URL_GEOCODING = "https://geocoding-api.open-meteo.com/v1/search"
URL_FORECAST = "https://api.open-meteo.com/v1/forecast"

# Texto exacto del error 1 de DISEÑO.md: lo usan tres comprobaciones distintas
ERROR_ARGUMENTOS = "Indica una ciudad y fechas con el formato AAAA-MM-DD; 'hasta' no puede ser anterior a 'desde'"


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
    # 1. Ciudad vacía (strip() elimina espacios en blanco, así " " pasa a ser "")
    if not ciudad.strip():
        return {"error": ERROR_ARGUMENTOS}

    # 2. Convertir desde y hasta de texto a date
    try:
        fecha_desde = date.fromisoformat(desde)
        fecha_hasta = date.fromisoformat(hasta)
    except ValueError:
        return {"error": ERROR_ARGUMENTOS}

    # 3. hasta anterior a desde
    if fecha_hasta < fecha_desde:
        return {"error": ERROR_ARGUMENTOS}

    # 4. Calcular hoy (una sola vez) y el último día con previsión (15 días desde hoy = 16 días en total)
    hoy = date.today()
    limite = hoy + timedelta(days=15)

    # 5. desde antes de hoy o después del límite
    if fecha_desde < hoy or fecha_desde > limite:
        return {"error": f"Solo hay previsión desde hoy hasta el {limite.isoformat()}"}

    # 6. Caso intermedio: si hasta pasa del límite, recortar y preparar aviso (primer día SIN previsión)
    aviso = None
    if fecha_hasta > limite:
        fecha_hasta = limite
        aviso = f"Sin previsión a partir del {(limite + timedelta(days=1)).isoformat()}"

    # 7. Open-Meteo: geocoding (ciudad -> coordenadas) y forecast (coordenadas y fechas -> previsión)
    ciudad = ciudad.strip()
    try:
        async with httpx.AsyncClient(timeout=10) as cliente:  # un solo cliente para las dos llamadas
            r = await cliente.get(URL_GEOCODING, params={"name": ciudad, "count": 1, "language": "es"})
            r.raise_for_status()
            encontradas = r.json().get("results")

            # 8. Ciudad no encontrada: la API responde 200 sin la clave "results" (no es una excepción)
            if not encontradas:
                return {"error": f"No encuentro la ciudad {ciudad}"}
            lugar = encontradas[0]  # "results" es una lista: nos quedamos con el primero (count=1)

            r = await cliente.get(URL_FORECAST, params={
                "latitude": lugar["latitude"],
                "longitude": lugar["longitude"],
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
                "start_date": fecha_desde.isoformat(),  # las fechas ya validadas y recortadas, siempre YYYY-MM-DD
                "end_date": fecha_hasta.isoformat(),
                "timezone": "auto",
            })
            r.raise_for_status()
            diario = r.json()["daily"]
    except httpx.HTTPError:  # 4xx/5xx, tiempo agotado o sin red
        return {"error": "El servicio del tiempo no responde ahora mismo; inténtalo más tarde"}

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
        dias.append({
            "fecha": fecha,
            "max_c": round(maxima),
            "min_c": round(minima),
            "lluvia_pct": lluvia,
            "cielo": CIELO.get(codigo, "desconocido"),  # un código nuevo no rompe la tool
        })

    # 10. El aviso solo aparece si se recortó el rango
    resultado = {"ciudad": f"{lugar['name']}, {lugar['country']}", "dias": dias}
    if aviso:
        resultado["aviso"] = aviso
    return resultado

if __name__ == "__main__":
    mcp.run()
