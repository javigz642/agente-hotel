"""El ROUTER: decide la ruta de cada mensaje con reglas en Python, sin llamar al LLM (D2 de DECISIONES.md).

Solo ve el mensaje actual: lo que falte (numero, ciudad, fechas) lo resuelve despues el nodo con la memoria.
Las palabras clave se comparan con el mensaje normalizado (minusculas y sin tildes) como trozos de texto:
"cancel" encuentra "cancelar" y "cancelacion". Por eso aqui se escriben ya normalizadas.

Debajo de decidir() estan los extractores (2.2): sacan del mensaje los datos que los nodos pasan a las
herramientas. Cada uno devuelve el dato o None ("no aparece": el nodo usa la memoria o se lo pide al huesped).
"""

import re
from datetime import date
from typing import Literal

Ruta = Literal["reserva", "tiempo", "rag", "charla"]

# ---- RAG: las palabras del huesped de cada documento (tabla 3 de DISEÑO.md). Ninguna ciudad (D7).
MASCOTAS = ("perro", "gato", "mascota", "animal")
CHECKIN = ("check-in", "checkin", "check-out", "checkout", "hora de entrada", "hora de salida", "llegar tarde")
CANCELACIONES = ("cancel", "anular", "modificar", "cambiar las fechas", "reembolso")
SERVICIOS = ("piscina", "desayuno", "wifi", "parking", "aparcar", "gimnasio")
HOTELES = ("direccion", "donde esta", "como llego", "ubicacion")
PALABRAS_RAG = MASCOTAS + CHECKIN + CANCELACIONES + SERVICIOS + HOTELES

# ---- tiempo: raices para cubrir las formas del verbo ("llov" -> llover, llovera; "lluev" -> llueve)
PALABRAS_TIEMPO = ("tiempo", "llov", "lluv", "lluev", "temperatura", "prevision", "calor", "frio")

# ---- reserva: la palabra basta. Un numero de 4 cifras solo no decide: "el Mundial de 2010" (frase 9, D4).
PALABRAS_RESERVA = ("reserva",)

QUITAR_TILDES = str.maketrans("áéíóúü", "aeiouu")


def normalizar(texto: str) -> str:
    """Minusculas y sin tildes: 'Qué' y 'que' tienen que ser la misma palabra para las reglas. La ñ se queda."""
    return texto.lower().translate(QUITAR_TILDES)


def contiene(texto: str, palabras: tuple[str, ...]) -> bool:
    """¿Aparece alguna de las palabras como trozo del texto (ya normalizado)?"""
    return any(p in texto for p in palabras)


def decidir(texto: str) -> Ruta:
    """Orden de las reglas: rag > tiempo > reserva > charla. La primera que encaja gana.

    - rag antes que reserva: "¿Puedo cancelar la reserva 4821?" pide la politica, no la reserva (frase 3, D4).
    - rag antes que tiempo: "¿Cuanto tiempo antes puedo cancelar?" usa "tiempo" como duracion.
    - tiempo antes que reserva: "¿Que tiempo hara durante mi reserva?" pregunta por el tiempo; el nodo
      saca la ciudad y las fechas de ultima_reserva.
    - charla es lo que queda: sin palabras de ningun tema, el LLM no recibe datos y no puede inventarlos.
    """
    t = normalizar(texto)
    if contiene(t, PALABRAS_RAG):
        return "rag"
    if contiene(t, PALABRAS_TIEMPO):
        return "tiempo"
    if contiene(t, PALABRAS_RESERVA):
        return "reserva"
    return "charla"


# ======================================================================================================
# Extraccion (2.2): regex escritas en Python, no el LLM, por lo mismo que el router (D2).
# ======================================================================================================

NUMERO = re.compile(r"\b(\d{4})\b")  # 4 cifras sueltas: "#4821" si, "48211" no

# Lista cerrada: las ciudades de los hoteles (las mismas de las reservas falsas y de hoteles.txt).
# Clave normalizada para buscar; valor bien escrito para el geocoding de Open-Meteo.
CIUDADES = {
    "sevilla": "Sevilla",
    "madrid": "Madrid",
    "barcelona": "Barcelona",
    "valencia": "Valencia",
    "bilbao": "Bilbao",
}

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}  # fmt: skip

# Solo fechas explicitas (D8). Se aplican al texto normalizado: meses en minuscula y sin tildes.
RANGO = re.compile(r"\bdel (\d{1,2}) al (\d{1,2}) de ([a-z]+)")  # "del 20 al 23 de diciembre"
UN_DIA = re.compile(r"\bel (\d{1,2}) de ([a-z]+)")  # "el 24 de diciembre" (\b: no casa dentro de "del")

# D3: una palabra que empieza por mayuscula, sobre el texto ORIGINAL. Sin re.IGNORECASE: haria que
# [A-ZÁÉÍÓÚÑ] aceptara minusculas y "soy de Sevilla" daria "de". La mayuscula opcional va solo en [Ss] y [Mm].
NOMBRE = re.compile(r"\b(?:[Ss]oy|[Mm]e llamo) ([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)")


def numero_reserva(texto: str) -> str | None:
    """El primer numero de 4 cifras, como str para no perder el cero de "0042"."""
    m = NUMERO.search(texto)
    return m.group(1) if m else None


def ciudad(texto: str) -> str | None:
    """La primera ciudad con hotel que aparece en el mensaje, bien escrita. Otra ciudad da None."""
    t = normalizar(texto)
    for clave, bien_escrita in CIUDADES.items():
        if clave in t:
            return bien_escrita
    return None


def fechas(texto: str, hoy: date | None = None) -> tuple[str, str] | None:
    """(desde, hasta) en AAAA-MM-DD, el formato de tiempo_en_destino, o None.

    El huesped no dice el año: se toma el de la proxima vez que llegue la fecha de FIN. Asi "del 2 al 5 de
    enero" dicho el 26 de diciembre es el enero siguiente, y una estancia que ya ha empezado es la de este año.
    hoy es un parametro para que los tests no dependan del dia en que se ejecutan; los nodos no lo pasan.
    """
    if hoy is None:
        hoy = date.today()
    t = normalizar(texto)

    m = RANGO.search(t)
    if m:
        dia_desde, dia_hasta, nombre_mes = m.groups()
    else:
        m = UN_DIA.search(t)
        if not m:
            return None
        dia_desde, nombre_mes = m.groups()
        dia_hasta = dia_desde

    mes = MESES.get(nombre_mes)
    if mes is None:  # "el 3 de los niños": la regex casa, pero "los" no es un mes
        return None

    try:  # date() valida: "30 de febrero" lanza ValueError
        anio = hoy.year
        if date(anio, mes, int(dia_hasta)) < hoy:
            anio += 1
        desde = date(anio, mes, int(dia_desde))
        hasta = date(anio, mes, int(dia_hasta))
    except ValueError:
        return None
    return desde.isoformat(), hasta.isoformat()


def nombre(texto: str) -> str | None:
    """El nombre de "soy Marta" o "me llamo Marta" (D3). En minuscula no se detecta."""
    m = NOMBRE.search(texto)
    return m.group(1) if m else None
