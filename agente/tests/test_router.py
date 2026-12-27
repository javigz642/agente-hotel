"""El router es codigo puro: se prueba sin LLM, sin base de datos y sin red (milisegundos).

Las 10 frases son las de la tabla 1 de DISEÑO.md, copiadas tal cual (mayusculas, tildes y signos):
asi el test tambien comprueba que el router normaliza el texto. El id empieza por el numero de la frase
en esa tabla, para ir directo a su motivo cuando un caso falle.

Debajo, la extraccion (2.2): cada funcion devuelve el dato o None ("no aparece": el nodo usara la memoria o
se lo pedira al huesped). Los casos "N-..." vienen de las frases de DISEÑO.md; el resto, de sus trampas.
"""

from datetime import date

import pytest

import router


@pytest.mark.parametrize(
    ("mensaje", "ruta"),
    [
        # reserva: pregunta por SU reserva, con o sin numero
        pytest.param("Hola, soy Marta. ¿Me confirmas mi reserva 4821?", "reserva", id="1-saludo-y-numero"),
        pytest.param("¿A qué hora tengo planeada mi reserva?", "reserva", id="2-reserva-sin-numero"),
        # rag: politica del hotel, aunque el mensaje traiga numero o "reserva"
        pytest.param("¿Puedo cancelar la reserva 4821?", "rag", id="3-cancelar-con-numero"),
        # tiempo: con o sin ciudad y fechas (si faltan, salen de ultima_reserva)
        pytest.param("¿Qué tiempo hará esos días?", "tiempo", id="4-tiempo-sin-datos"),
        pytest.param("¿Qué tiempo hará en Sevilla del 20 al 23 de diciembre?", "tiempo", id="5-tiempo-con-datos"),
        # rag: las palabras del huesped, no las del documento
        pytest.param("¿Puedo llevar a mi perro?", "rag", id="6-perro"),
        pytest.param("¿A qué hora abre la piscina?", "rag", id="7-piscina"),
        pytest.param("¿A qué hora es el check-in?", "rag", id="8-checkin"),
        # charla: ajena al hotel o la responde la memoria
        pytest.param("¿Quién ganó el Mundial de 2010?", "charla", id="9-ajena"),
        pytest.param("¿Cómo me llamo?", "charla", id="10-memoria"),
    ],
)
def test_decidir(mensaje, ruta):
    assert router.decidir(mensaje) == ruta


# ---- 2.2 · numero de reserva: 4 cifras sueltas, como str (no perder el cero de "0042")
@pytest.mark.parametrize(
    ("mensaje", "numero"),
    [
        pytest.param("Hola, soy Marta. ¿Me confirmas mi reserva 4821?", "4821", id="1-con-numero"),
        pytest.param("¿A qué hora tengo planeada mi reserva?", None, id="2-sin-numero"),
        pytest.param("Mi reserva es la #1357", "1357", id="almohadilla"),
        pytest.param("4821", "4821", id="solo-el-numero"),
        pytest.param("La reserva 0042", "0042", id="cero-a-la-izquierda"),
        pytest.param("Mi reserva es la 48211", None, id="cinco-cifras"),
        pytest.param("La reserva 482", None, id="tres-cifras"),
        pytest.param("¿Sigue la reserva 4821 para el 20/12/2026?", "4821", id="gana-el-primero-no-la-fecha"),
    ],
)
def test_numero_reserva(mensaje, numero):
    assert router.numero_reserva(mensaje) == numero


# ---- 2.2 · ciudad: lista cerrada con las 5 ciudades de los hoteles, devuelta bien escrita para el geocoding
@pytest.mark.parametrize(
    ("mensaje", "ciudad"),
    [
        pytest.param("¿Qué tiempo hará en Sevilla del 20 al 23 de diciembre?", "Sevilla", id="5-con-ciudad"),
        pytest.param("¿Qué tiempo hará esos días?", None, id="4-sin-ciudad"),
        pytest.param("¿lloverá en bilbao?", "Bilbao", id="minusculas"),
        pytest.param("¿HACE FRÍO EN MADRID?", "Madrid", id="mayusculas"),
        pytest.param("¿Qué tiempo hace en Málaga?", None, id="ciudad-sin-hotel"),
        pytest.param("¿Lloverá en Navidad?", None, id="mayuscula-que-no-es-ciudad"),
    ],
)
def test_ciudad(mensaje, ciudad):
    assert router.ciudad(mensaje) == ciudad


# ---- 2.2 · fechas: solo explicitas (D8), con el año de la proxima vez que llegue la fecha de FIN.
# hoy va fijo en cada caso: el resultado no puede depender del dia en que se ejecuta el test.
@pytest.mark.parametrize(
    ("mensaje", "hoy", "esperado"),
    [
        pytest.param(
            "¿Qué tiempo hará en Sevilla del 20 al 23 de diciembre?",
            date(2026, 12, 10),
            ("2026-12-20", "2026-12-23"),
            id="5-rango-este-anio",
        ),
        pytest.param(
            "¿Qué tiempo hará en Sevilla del 20 al 23 de diciembre?",
            date(2026, 12, 26),
            ("2027-12-20", "2027-12-23"),
            id="5-fin-ya-pasado-anio-siguiente",
        ),
        pytest.param(
            "¿Y del 2 al 5 de Enero?", date(2026, 12, 26), ("2027-01-02", "2027-01-05"), id="enero-visto-en-diciembre"
        ),
        pytest.param(
            "Del 20 al 23 de diciembre", date(2026, 12, 21), ("2026-12-20", "2026-12-23"), id="hoy-dentro-del-rango"
        ),
        pytest.param(
            "Del 20 al 23 de diciembre", date(2026, 12, 23), ("2026-12-20", "2026-12-23"), id="hoy-es-el-ultimo-dia"
        ),
        pytest.param("¿Y el 24 de diciembre?", date(2026, 12, 10), ("2026-12-24", "2026-12-24"), id="un-solo-dia"),
        pytest.param("¿Qué tiempo hará esos días?", date(2026, 12, 10), None, id="4-sin-fechas"),
        pytest.param("¿Qué tiempo hará mañana en Bilbao?", date(2026, 12, 10), None, id="relativa-no-se-extrae-D8"),
        pytest.param("Del 20 al 23", date(2026, 12, 10), None, id="sin-mes"),
        pytest.param("Del 30 al 31 de febrero", date(2026, 12, 10), None, id="fecha-que-no-existe"),
    ],
)
def test_fechas(mensaje, hoy, esperado):
    assert router.fechas(mensaje, hoy=hoy) == esperado


def test_fechas_sin_hoy_usa_la_fecha_de_hoy():
    """Los nodos la llaman sin hoy: tiene que dar lo mismo que pasandole date.today()."""
    mensaje = "Del 2 al 5 de enero"
    assert router.fechas(mensaje) == router.fechas(mensaje, hoy=date.today())


# ---- 2.2 · nombre (D3): una palabra que empieza por mayuscula, buscada en el texto ORIGINAL
@pytest.mark.parametrize(
    ("mensaje", "nombre"),
    [
        pytest.param("Hola, soy Marta. ¿Me confirmas mi reserva 4821?", "Marta", id="1-soy-marta"),
        pytest.param("¿Cómo me llamo?", None, id="10-pregunta-sin-nombre"),
        pytest.param("Soy Javier", "Javier", id="soy-con-mayuscula"),
        pytest.param("Me llamo Lucía", "Lucía", id="me-llamo-con-tilde"),
        pytest.param("me llamo Álvaro", "Álvaro", id="inicial-con-tilde"),
        pytest.param("Soy de Sevilla", None, id="soy-de-no-es-nombre"),
        pytest.param("soy marta", None, id="nombre-en-minuscula-D3"),
        pytest.param("Hola, ¿qué tal?", None, id="sin-presentacion"),
    ],
)
def test_nombre(mensaje, nombre):
    assert router.nombre(mensaje) == nombre
