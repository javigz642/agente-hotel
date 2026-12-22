#Imports
from datetime import date, timedelta

from mcp.server.mcpserver import MCPServer

mcp = MCPServer("servidor-hotel")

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

if __name__ == "__main__":
    mcp.run()
