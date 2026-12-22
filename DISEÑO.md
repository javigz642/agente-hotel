# Diseño - Agente de cadena de hoteles

## 1. Frases de huéspedes y su ruta
El router solo ve el mensaje actual. Lo que falte (número, ciudad, fechas) lo resuelve después el nodo, con la memoria.

| # | Frase | Ruta | Motivo |
|---|---|---|---|
| 1 | Hola, soy Marta. ¿Me confirmas mi reserva 4821? | `reserva` | Saludo y número a la vez: tiene que ganar `reserva` sobre `charla`. Primera frase de la conversación de Marta. |
| 2 | ¿A qué hora tengo planeada mi reserva? | `reserva` | Pregunta por *su* reserva, pero sin número: el nodo usa `ultima_reserva` o pide el número. Compite con la 8 por "a qué hora". |
| 3 | ¿Puedo cancelar la reserva 4821? | `rag` | Tiene número y "reserva", pero pregunta por la política (`cancelaciones.txt`). "cancelar" tiene que decidir antes que el número. |
| 4 | ¿Qué tiempo hará esos días? | `tiempo` | Sin ciudad ni fechas: salen de `ultima_reserva`. Segunda frase de Marta. |
| 5 | ¿Qué tiempo hará en Sevilla del 20 al 23 de diciembre? | `tiempo` | Ciudad y fechas explícitas: prueba la extracción con regex (2.2). |
| 6 | ¿Puedo llevar a mi perro? | `rag` | `mascotas.txt`. Dice "perro", no "mascota": las reglas tienen que cubrir las palabras del huésped. Tercera frase de Marta. |
| 7 | ¿A qué hora abre la piscina? | `rag` | `servicios.txt`. |
| 8 | ¿A qué hora es el check-in? | `rag` | `checkin_checkout.txt`. Mismo "a qué hora" que la 2, pero sin "reserva". |
| 9 | ¿Quién ganó el Mundial de 2010? | `charla` | Ajena al hotel y sin palabras de ningún tema: el LLM, sin datos, dice que solo atiende dudas del hotel. |
| 10 | ¿Cómo me llamo? | `charla` | La responde la memoria, no una herramienta. Cuarta frase de Marta. |


## 2. Herramientas MCP
Las dos herramientas comparten el formato de fecha, `YYYY-MM-DD`: es lo que pide Open-Meteo, así que la salida de `consultar_reserva` puede ir directa a `tiempo_en_destino`.

### consultar_reserva
- **Argumentos:** `numero: str`, 4 cifras. Acepta "#1234" y espacios (los limpia). Es `str` y no `int` para no perder ceros a la izquierda ("0042").
- **Devuelve:** `{"titular", "estado", "hotel", "ciudad", "fecha_entrada", "fecha_salida", "precio_total_eur"}`
    - `ciudad`: un nombre que el geocoding de Open-Meteo encuentra ("Sevilla"), no una dirección.
    - `fecha_entrada` y `fecha_salida`: `YYYY-MM-DD`, calculadas en cada llamada como hoy + N días.
    - `estado`: `confirmada` o `cancelada`.
    - Nunca devuelve DNI, teléfono, email ni tarjeta.
- **Errores** (siempre `{"error": "mensaje útil"}`, nunca una excepción):
    - formato inválido → "El número de reserva debe tener 4 cifras, por ejemplo 4821"
    - no existe → "No existe la reserva 1234"

**Reservas falsas (tarea 1.1).** Cada una existe para probar un caso:

| Número | Titular | Ciudad | Entrada | Salida | Estado | Para probar |
|---|---|---|---|---|---|---|
| 4821 | Marta | Sevilla | hoy + 5 | hoy + 8 | confirmada | la conversación de Marta: toda la estancia con previsión |
| 1357 | — | Madrid | hoy + 1 | hoy + 3 | confirmada | una estancia inminente |
| 2468 | — | Barcelona | hoy + 13 | hoy + 18 | confirmada | previsión parcial: solo hasta hoy + 15 |
| 9001 | — | Valencia | hoy + 30 | hoy + 33 | confirmada | fechas fuera de rango del tiempo |
| 3141 | — | Bilbao | hoy + 4 | hoy + 6 | cancelada | una reserva que existe pero no está activa |

Las ciudades tienen que coincidir con las de `hoteles.txt` (sección 3).

### tiempo_en_destino
- **Argumentos:** `ciudad: str`, `desde: str`, `hasta: str` (fechas `YYYY-MM-DD`, ambas incluidas).
- **Cómo funciona:** geocoding (ciudad → latitud y longitud) y después forecast (coordenadas y fechas → previsión diaria).
- **Devuelve:**
    ```
    {"ciudad": "Sevilla, España",
     "dias": [{"fecha": "2026-12-20", "max_c": 17, "min_c": 8, "lluvia_pct": 10, "cielo": "despejado"}, ...],
     "aviso": "Sin previsión a partir del 2026-12-31"}      ← solo si se recortó el rango
    ```
    `cielo` sale de traducir el `weather_code` de Open-Meteo a texto.
- **Rango válido:** de hoy a hoy + 15 (la previsión de Open-Meteo llega a 16 días). Se valida **en el servidor, antes de llamar a la API**.
- **Errores** (siempre `{"error": "mensaje útil"}`, nunca una excepción):
    1. **Argumentos inválidos:** ciudad vacía, fecha que no es `YYYY-MM-DD` o `hasta` anterior a `desde` → "Indica una ciudad y fechas con el formato AAAA-MM-DD; 'hasta' no puede ser anterior a 'desde'"
    2. **Ciudad no encontrada:** el geocoding no devuelve `results` → "No encuentro la ciudad X"
    3. **Fuera de rango:** `desde` en el pasado o más allá de hoy + 15 → "Solo hay previsión desde hoy hasta el AAAA-MM-DD"
    4. **API caída:** tiempo de espera agotado o error HTTP → "El servicio del tiempo no responde ahora mismo; inténtalo más tarde"
- **Caso intermedio:** si `desde` está en rango pero `hasta` no, devuelve los días que sí tienen previsión y añade `aviso`. Así una estancia larga recibe respuesta en vez de un error.

## 3. Documentos del hotel (RAG)
Formato de cada `.txt`: una línea de título y después una regla por línea, empezando por `- `. Cada regla es un fragmento del RAG y llega sola al LLM, así que tiene que entenderse sin las demás. Las reglas valen para toda la cadena, sin excepciones por hotel.

Las palabras del huésped son las palabras clave del router (2.1). Se comparan con el mensaje en minúsculas y sin tildes, y como trozos de texto: `cancel` encuentra "cancelar" y "cancelación".

| Documento | Reglas de ejemplo | Palabras del huésped |
|---|---|---|
| mascotas.txt | - Se admiten perros y gatos de hasta 10 kg, con un suplemento de 15 EUR por noche. <br> - Los perros deben ir con correa y bozal en las zonas comunes del hotel. <br> - Los hoteles tienen una tienda con comida para mascotas para los huéspedes. | perro, gato, mascota, animal |
| checkin_checkout.txt | - El check-in es a partir de las 14:00, cuando la habitación está limpia y revisada. <br> - El check-out es hasta las 11:00: la habitación debe quedar libre antes de esa hora. <br> - Si vas a llegar después de las 23:00, avisa al hotel y mantendrá tu reserva toda la noche. | check-in, checkin, check-out, checkout, hora de entrada, hora de salida, llegar tarde |
| cancelaciones.txt | - Puedes cancelar la reserva gratis hasta 48 horas antes de la fecha de entrada. <br> - Si cancelas con menos de 48 horas de antelación, se cobran 15 EUR de gastos de gestión. <br> - Puedes cambiar las fechas de la reserva gratis hasta 48 horas antes de la fecha de entrada. | cancel, anular, modificar, cambiar las fechas, reembolso |
| servicios.txt | - La piscina abre de 10:00 a 20:00 de junio a septiembre y es gratuita para los huéspedes. <br> - El desayuno buffet se sirve de 7:30 a 10:30 y cuesta 12 EUR por persona. <br> - El wifi es gratuito en todo el hotel y el parking cuesta 18 EUR por día. | piscina, desayuno, wifi, parking, aparcar, gimnasio |
| hoteles.txt | - Hotel Sevilla Centro: en el casco antiguo de Sevilla, a 5 minutos a pie de la Catedral. <br> - Hotel Madrid Retiro: junto al parque del Retiro, a 10 minutos de la estación de Atocha. <br> - (una regla más por cada hotel: Barcelona, Valencia y Bilbao) | dirección, dónde está, cómo llego, ubicación |

## 4. Estado del agente
El checkpointer guarda todos los campos en Postgres tras cada nodo. Los campos "del turno" los reinicia el router en cada mensaje; los "de la conversación" son la memoria.

| Campo | Tipo | Lo escribe | Lo lee | ¿Dura más de un turno? | Por qué existe |
|---|---|---|---|---|---|
| `messages` | `list` con reducer `add_messages` (añade, no sobrescribe) | `turno()` (mensaje del huésped) y `responder` (respuesta) | router (último mensaje) y `responder` (últimos 8) | sí | el historial de la conversación |
| `ruta` | `str`: `reserva`, `tiempo`, `rag` o `charla` | router | la arista condicional | no: se sobrescribe en cada turno | decide a qué nodo va el mensaje |
| `datos` | `str` | router (lo vacía), `reserva`, `tiempo` y `rag` | `responder` | no: el router lo vacía al empezar cada turno | lo único que el LLM puede usar como hechos; si no se vaciara, el turno 4 vería los datos del 3 |
| `ultima_reserva` | `dict` (la respuesta completa de `consultar_reserva`) o vacío | nodo `reserva`, solo si la consulta salió bien | nodo `tiempo` (ciudad y fechas) y nodo `reserva` (frase 2, sin número) | sí | "¿Qué tiempo hará esos días?" no repite ni la ciudad ni las fechas |
| `nombre` | `str` o vacío | router, con una regex sobre "soy X" y "me llamo X" | `responder`, que lo pone en el prompt de sistema | sí | "¿Cómo me llamo?" funciona aunque la presentación ya haya salido de la ventana de 8 mensajes |

**`ultima_reserva`:**
- Se guarda el dict completo: es pequeño y la frase 2 necesita más que la ciudad y las fechas.
- Una consulta nueva que sale bien la sobrescribe.
- Un error (formato inválido o reserva inexistente) **no** se guarda: borraría una reserva válida anterior y "esos días" ya no tendría fechas.
- Una reserva cancelada sí se guarda, con su `estado`: el LLM ve que está cancelada y lo dice. El tiempo de esas fechas se puede consultar igual.
- Si llega la frase 2 sin número y sin `ultima_reserva`, el nodo `reserva` escribe en `datos` que falta el número, y el LLM se lo pide al huésped.

**`nombre`:**
- La regex solo acepta una palabra que empieza por mayúscula, y se aplica al texto original, no al normalizado. Así "Soy Marta" da `Marta`, y "soy de Sevilla" no da nada.
- Solo se sobrescribe si el mensaje trae un nombre nuevo.
- No se saca del `titular` de la reserva, porque quien escribe puede estar consultando la reserva de otra persona.
- Como `responder` lo pone en el prompt de sistema ("El huésped se llama Marta"), el nombre ya no depende de la ventana.

**La ventana sigue en 8 mensajes:** lo importante ya vive en campos propios, y un prompt más corto es más rápido y gasta menos tokens.

**Datos personales que quedan en Postgres (fase 5):** todo lo que el huésped escribe (`messages`), su `nombre` y su `ultima_reserva` (titular, hotel, fechas y precio). Nunca DNI, teléfono ni tarjeta, porque `consultar_reserva` no los devuelve. El derecho al olvido (⭐ 5.4) consiste en borrar el hilo entero.

## 5. El grafo
Un mensaje del huésped es un recorrido de START a END. Las líneas continuas son el grafo; las de puntos, las llamadas a servicios externos. El checkpointer guarda el estado en Postgres tras cada nodo.

```mermaid
flowchart TD
    INICIO([START]) --> router{"router<br/>reglas en Python, sin LLM"}

    router -->|"ruta = reserva"| reserva
    router -->|"ruta = tiempo"| tiempo
    router -->|"ruta = rag"| rag
    router -->|"ruta = charla"| charla

    reserva --> responder
    tiempo --> responder
    rag --> responder
    charla --> responder

    responder["responder<br/>el único nodo con LLM"] --> FIN([END])

    reserva -. "consultar_reserva" .-> MCP[("servidor MCP<br/>con las reservas falsas en memoria")]
    tiempo -. "tiempo_en_destino" .-> MCP
    MCP -. "solo tiempo_en_destino" .-> METEO[("Open-Meteo")]
    rag -. "búsqueda por similitud" .-> NEON[("Neon · PGVector")]
    responder -. "redacta" .-> LLM[("Ollama o Azure OpenAI")]
```

**Qué hace cada nodo:**

| Nodo | Lee | Escribe |
|---|---|---|
| `router` | último mensaje | `ruta`, `datos` (vacío) y `nombre` (si el mensaje trae uno) |
| `reserva` | número del mensaje o `ultima_reserva` | `datos` y `ultima_reserva` |
| `tiempo` | ciudad y fechas del mensaje o de `ultima_reserva` | `datos` |
| `rag` | último mensaje | `datos` (solo los fragmentos por debajo del umbral) |
| `charla` | nada | nada: existe para que las 4 rutas tengan su nodo y el grafo sea simétrico |
| `responder` | `datos`, `nombre` y los últimos 8 `messages` | `messages` (la respuesta) |

**Comprobación: la conversación de Marta recorrida por el grafo**

| Turno | Mensaje | Recorrido | Qué cambia en el estado |
|---|---|---|---|
| 1 | Hola, soy Marta. ¿Me confirmas mi reserva 4821? | router → reserva → responder | `nombre` = Marta · `ultima_reserva` = la 4821 · `datos` = la reserva |
| 2 | ¿Qué tiempo hará esos días? | router → tiempo → responder | `datos` = la previsión de Sevilla para las fechas leídas de `ultima_reserva` |
| 3 | ¿Puedo llevar a mi perro? | router → rag → responder | `datos` = las reglas de `mascotas.txt` |
| 4 | ¿Cómo me llamo? | router → charla → responder | `datos` vacío; `responder` lee `nombre` = Marta |

En los 4 turnos cambian también `ruta` y `messages`, que gana 2 mensajes por turno: el del huésped y la respuesta.