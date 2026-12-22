import asyncio
from datetime import date, timedelta

import httpx
import pytest

import server

CLIENTE_ORIGINAL = httpx.AsyncClient


def usar_api_falsa(monkeypatch, responder):
    """Hace que server.py use una API falsa."""
    transporte = httpx.MockTransport(responder)
    monkeypatch.setattr(
        server.httpx,
        "AsyncClient",
        lambda **kw: CLIENTE_ORIGINAL(transport=transporte, **kw)
    )


def test_ciudad_no_encontrada(monkeypatch):
    peticiones = []

    def responder(peticion: httpx.Request) -> httpx.Response:
        peticiones.append(peticion)
        return httpx.Response(200, json={"generationtime_ms": 0.1})

    usar_api_falsa(monkeypatch, responder)

    resultado = asyncio.run(
        server.tiempo_en_destino(
            ciudad="Xyzzyville",
            desde=date.today().isoformat(),
            hasta=date.today().isoformat()
        )
    )

    assert resultado == {"error": "No encuentro la ciudad Xyzzyville"}
    assert len(peticiones) == 1  # solo el geocoding: sin ciudad no se llega al forecast


def test_fuera_de_rango_no_llama_a_la_api(monkeypatch):
    peticiones = []

    def responder(peticion: httpx.Request) -> httpx.Response:
        peticiones.append(peticion)
        return httpx.Response(200, json={})

    usar_api_falsa(monkeypatch, responder)

    hoy = date.today()
    desde = hoy + timedelta(days=20)
    hasta = desde
    limite = hoy + timedelta(days=15)

    resultado = asyncio.run(
        server.tiempo_en_destino(
            ciudad="Sevilla",
            desde=desde.isoformat(),
            hasta=hasta.isoformat()
        )
    )

    assert len(peticiones) == 0  # primero lo que promete el nombre del test
    assert resultado == {
        "error": f"Solo hay previsión desde hoy hasta el {limite.isoformat()}"
    }


@pytest.mark.parametrize(
    "ciudad, desde, hasta",
    [
        (" ", "2027-01-04", "2027-01-09"),  # Ciudad vacía
        ("Sevilla", "04/01/2027", "2027-01-09"),  # Fecha inválida
        ("Sevilla", "2027-01-09", "2027-01-04"),  # Hasta anterior a desde
    ],
)
def test_argumentos_invalidos(ciudad, desde, hasta):
    resultado = asyncio.run(
        server.tiempo_en_destino(
            ciudad=ciudad,
            desde=desde,
            hasta=hasta
        )
    )

    # Texto literal de DISEÑO.md (no server.ERROR_ARGUMENTOS: el test compararía la tool consigo misma)
    assert resultado == {
        "error": "Indica una ciudad y fechas con el formato AAAA-MM-DD; 'hasta' no puede ser anterior a 'desde'"
    }


# 2. API caída: un error HTTP (la API responde 500) o la red falla (la petición lanza una excepción)
def responde_500(peticion: httpx.Request) -> httpx.Response:
    return httpx.Response(500)


def lanza_timeout(peticion: httpx.Request) -> httpx.Response:
    raise httpx.ConnectTimeout("sin red", request=peticion)


@pytest.mark.parametrize("responder", [responde_500, lanza_timeout])
def test_api_caida(monkeypatch, responder):
    usar_api_falsa(monkeypatch, responder)
    manana = (date.today() + timedelta(days=1)).isoformat()

    resultado = asyncio.run(server.tiempo_en_destino("Sevilla", manana, manana))

    assert resultado == {"error": "El servicio del tiempo no responde ahora mismo; inténtalo más tarde"}


# ---- Tests con las dos llamadas (geocoding + forecast) ----
# Respuesta del geocoding con la forma de la real de Sevilla, solo con los campos que usa la tool
GEOCODING_SEVILLA = {"results": [{"name": "Sevilla", "latitude": 37.38, "longitude": -5.97, "country": "España"}]}


def api_open_meteo_falsa(peticiones):
    """Devuelve un `responder` que contesta a las dos URL de Open-Meteo y anota cada petición en `peticiones`.

    El forecast falso devuelve un día por cada fecha entre start_date y end_date (las que pidió la tool),
    con decimales para comprobar el redondeo y el código 42, que no existe en CIELO, en el primer día.
    """

    def responder(peticion: httpx.Request) -> httpx.Response:
        peticiones.append(peticion)
        if str(peticion.url).startswith(server.URL_GEOCODING):
            return httpx.Response(200, json=GEOCODING_SEVILLA)

        inicio = date.fromisoformat(peticion.url.params["start_date"])
        fin = date.fromisoformat(peticion.url.params["end_date"])
        n = (fin - inicio).days + 1  # las dos fechas incluidas
        return httpx.Response(200, json={"daily": {  # columnas, como la API real
            "time": [(inicio + timedelta(days=i)).isoformat() for i in range(n)],
            "temperature_2m_max": [17.4] * n,
            "temperature_2m_min": [7.6] * n,
            "precipitation_probability_max": [10] * n,
            "weather_code": [42] + [2] * (n - 1),
        }})

    return responder


def test_ciudad_encontrada(monkeypatch):
    peticiones = []
    usar_api_falsa(monkeypatch, api_open_meteo_falsa(peticiones))
    manana = date.today() + timedelta(days=1)
    pasado = date.today() + timedelta(days=2)

    resultado = asyncio.run(server.tiempo_en_destino("Sevilla", manana.isoformat(), pasado.isoformat()))

    # El dict entero: forma del contrato, round, CIELO.get con código desconocido y SIN la clave "aviso"
    assert resultado == {
        "ciudad": "Sevilla, España",
        "dias": [
            {"fecha": manana.isoformat(), "max_c": 17, "min_c": 8, "lluvia_pct": 10, "cielo": "desconocido"},
            {"fecha": pasado.isoformat(), "max_c": 17, "min_c": 8, "lluvia_pct": 10, "cielo": "parcialmente nuboso"},
        ],
    }
    # Las dos llamadas, en orden, y el forecast con las coordenadas que devolvió el geocoding
    assert len(peticiones) == 2
    assert peticiones[0].url.params["name"] == "Sevilla"
    assert peticiones[1].url.params["latitude"] == "37.38"
    assert peticiones[1].url.params["longitude"] == "-5.97"


def test_caso_intermedio_recorta_y_avisa(monkeypatch):
    peticiones = []
    usar_api_falsa(monkeypatch, api_open_meteo_falsa(peticiones))
    hoy = date.today()
    limite = hoy + timedelta(days=15)

    resultado = asyncio.run(server.tiempo_en_destino(
        "Sevilla", (hoy + timedelta(days=13)).isoformat(), (hoy + timedelta(days=20)).isoformat()
    ))

    # Al forecast le llega el rango ya recortado: si le llegara hoy + 20, la API real daría un 400
    assert peticiones[1].url.params["end_date"] == limite.isoformat()
    # Días 13, 14 y 15; el último es el límite
    assert [dia["fecha"] for dia in resultado["dias"]] == [
        (hoy + timedelta(days=13)).isoformat(),
        (hoy + timedelta(days=14)).isoformat(),
        limite.isoformat(),
    ]
    assert resultado["aviso"] == f"Sin previsión a partir del {(limite + timedelta(days=1)).isoformat()}"
