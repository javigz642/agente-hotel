"""Cliente MCP por HTTP para probar el servidor del hotel (tarea 1.5).

Uso, desde mcp/ y con el servidor arrancado en otra terminal (MCP_TRANSPORT=http .venv/bin/python server.py):
    .venv/bin/python cliente_http.py [URL_BASE] [NUMERO_RESERVA]
    .venv/bin/python cliente_http.py http://localhost:8000 4821

Hace lo mismo que hará el agente en la fase 3: initialize -> tools/list -> tools/call, y encadena las dos tools:
la ciudad y las fechas de la reserva son los argumentos de tiempo_en_destino.
"""

import asyncio
import json
import sys
import time

import httpx
from mcp.client import Client
from mcp.types import CallToolResult


def ms_desde(t0: float) -> int:
    return round((time.perf_counter() - t0) * 1000)


def leer(resultado: CallToolResult) -> dict:
    """Devuelve el dict de la tool, que el servidor manda como texto JSON en el primer bloque de content."""
    texto = resultado.content[0].text
    if resultado.is_error:  # error del protocolo: tool desconocida o argumentos que no cumplen el inputSchema
        return {"error": f"Error MCP: {texto}"}
    return json.loads(texto)


async def llamar(mcp: Client, nombre: str, argumentos: dict) -> dict:
    t0 = time.perf_counter()
    datos = leer(await mcp.call_tool(nombre, argumentos))
    print(f"tools/call -> {nombre}({argumentos})  [{ms_desde(t0)} ms]")
    print(json.dumps(datos, ensure_ascii=False, indent=2))
    return datos


async def main(base: str, numero: str) -> int:
    base = base.rstrip("/")

    # 1. /salud: una petición HTTP normal, no MCP. Si falla, el servidor no está arrancado o la URL está mal.
    #    Sin esta comprobación, Client fallaría con un ExceptionGroup que envuelve el ConnectError: poco legible.
    try:
        async with httpx.AsyncClient(timeout=5) as http:
            r = await http.get(f"{base}/salud")
            r.raise_for_status()
    except httpx.HTTPError as e:
        print(f"El servidor no responde en {base}/salud ({type(e).__name__}). ¿Está arrancado con MCP_TRANSPORT=http?")
        return 1
    print(f"GET /salud -> {r.json()}")

    # 2. MCP por Streamable HTTP: una URL en lugar de un comando. Al entrar, Client hace initialize y guarda
    #    el mcp-session-id; lo manda solo en cada petición siguiente, junto con las cabeceras Accept.
    t0 = time.perf_counter()
    async with Client(f"{base}/mcp") as mcp:
        print(f"initialize -> conectado a {base}/mcp  [{ms_desde(t0)} ms]")
        tools = [tool.name for tool in (await mcp.list_tools()).tools]
        print(f"tools/list -> {tools}")

        # 3. Encadenar: la respuesta de consultar_reserva da los argumentos de tiempo_en_destino
        reserva = await llamar(mcp, "consultar_reserva", {"numero": numero})
        if "error" in reserva:  # sin reserva no hay ciudad ni fechas que pasar a la segunda tool
            return 1
        tiempo = await llamar(
            mcp,
            "tiempo_en_destino",
            {"ciudad": reserva["ciudad"], "desde": reserva["fecha_entrada"], "hasta": reserva["fecha_salida"]},
        )
    return 1 if "error" in tiempo else 0


if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
    numero = sys.argv[2] if len(sys.argv) > 2 else "4821"
    sys.exit(asyncio.run(main(url, numero)))  # código de salida 0 si todo fue bien, 1 si hubo un error
