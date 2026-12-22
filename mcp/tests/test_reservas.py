"""Tests de consultar_reserva: logica pura, sin red. Son los mas rapidos y los que mas protegen."""

from datetime import date, timedelta

import pytest

from server import RESERVAS, consultar_reserva

# Los 7 campos que promete el contrato de DISEÑO.md, ni uno mas
CAMPOS_DEL_CONTRATO = {"titular", "estado", "hotel", "ciudad", "fecha_entrada", "fecha_salida", "precio_total_eur"}


def test_reserva_existente_devuelve_sus_datos():
    # El caso feliz: la reserva de Marta, la de la conversacion meta
    reserva = consultar_reserva("4821")
    assert reserva["titular"] == "Marta"
    assert reserva["estado"] == "confirmada"
    assert reserva["hotel"] == "Hotel Sevilla Centro"
    assert reserva["ciudad"] == "Sevilla"
    assert reserva["precio_total_eur"] == 285.00


def test_las_fechas_son_relativas_a_hoy():
    # Nunca una fecha escrita a mano: se calcula con la misma regla (hoy + 5 y hoy + 8)
    hoy = date.today()
    reserva = consultar_reserva("4821")
    assert reserva["fecha_entrada"] == (hoy + timedelta(days=5)).isoformat()
    assert reserva["fecha_salida"] == (hoy + timedelta(days=8)).isoformat()


def test_en_todas_las_reservas_la_entrada_es_antes_que_la_salida():
    # Relacion en vez de valor: vale para cualquier dia y para cualquier reserva que se anada
    for numero in RESERVAS:
        reserva = consultar_reserva(numero)
        entrada = date.fromisoformat(reserva["fecha_entrada"])
        salida = date.fromisoformat(reserva["fecha_salida"])
        assert entrada < salida, f"la reserva {numero} sale antes de entrar"


def test_la_respuesta_tiene_solo_los_campos_del_contrato():
    # entrada_en_dias y salida_en_dias son internos: si se cuelan, el LLM los veria
    assert set(consultar_reserva("4821")) == CAMPOS_DEL_CONTRATO


def test_limpia_la_almohadilla_y_los_espacios():
    # Los huespedes (y los modelos) escriben "#4821": la tool debe entenderlo igual
    assert consultar_reserva("  #4821 ") == consultar_reserva("4821")


@pytest.mark.parametrize("numero", ["12a", "abcd", "123", "12345", "", "12#34"])
def test_formato_invalido_devuelve_error_util(numero):
    # Un mensaje que explique COMO arreglarlo, no una excepcion
    assert consultar_reserva(numero) == {"error": "El número de reserva debe tener 4 cifras, por ejemplo 4821"}


def test_reserva_inexistente():
    # El numero del mensaje es el ya limpio: "#9999" -> "9999"
    assert consultar_reserva("#9999") == {"error": "No existe la reserva 9999"}


def test_reserva_cancelada_no_es_un_error():
    # 3141 existe pero esta cancelada: devuelve sus datos con el estado, para que el LLM lo diga
    reserva = consultar_reserva("3141")
    assert "error" not in reserva
    assert reserva["estado"] == "cancelada"
    assert reserva["titular"] == "Carmen"
