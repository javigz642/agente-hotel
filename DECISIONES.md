# Decisiones · Agente de cadena de hoteles

Cada decisión tiene un número que no cambia. Si una decisión se sustituye,
no se borra: se marca como sustituida y se enlaza la nueva. El diseño
completo (frases, herramientas, documentos, estado y grafo) está en `DISEÑO.md`.

| # | Decisión | Fase | Estado |
|---|---|---|---|
| D1 | Python 3.12 en todas partes | 0.1 | vigente |
| D2 | Router por reglas y no por LLM | 0.2 | vigente |
| D3 | El nombre del huésped va en un campo del estado | 0.2 | vigente |
| D4 | Rutas de las frases dudosas: la 2, la 3 y la 9 | 0.2 | vigente |
| D5 | `ultima_reserva` no guarda las consultas fallidas | 0.2 | vigente |
| D6 | `tiempo_en_destino` devuelve un dict y recorta la previsión con un aviso | 0.2 | vigente |
| D7 | Las ciudades no son palabras clave del RAG | 0.2 | vigente |
| D8 | Sin fechas relativas ("mañana") en la extracción | 0.2 | ⭐ mejora pendiente |

---

## D1 · Python 3.12 en todas partes

- **Fase:** 0.1 · **Estado:** vigente

**Contexto.** El Mac tiene Python 3.11.9. La CI (fase 7) y la imagen de
Docker (fase 8) usarán la versión que indiquemos.

**Decisión.** Python 3.12 en el Mac, en la CI y en Docker, con dos entornos
separados creados con `uv venv --python 3.12`: uno en `mcp/` y otro en `agente/`.

**Motivo.** Si las versiones coinciden, un test que pasa en local pasa
también en la CI y en producción. `uv` descarga 3.12.13 por su cuenta, sin
tocar el Python del sistema. Dos entornos porque son dos servicios que se
despliegan por separado, cada uno con sus dependencias.

**Descartado.** Usar el 3.11 del sistema: obligaría a fijar 3.11 también en
la CI y en Docker, o a convivir con diferencias entre entornos.

**Consecuencias.** Hay que ejecutar `python -m pytest` y no `pytest`, porque
zsh guarda en caché la ruta del pytest del 3.11.

---

## D2 · Router por reglas y no por LLM

- **Fase:** 0.2 · **Estado:** vigente

**Contexto.** El router decide a qué nodo va cada mensaje: `reserva`,
`tiempo`, `rag` o `charla`. En local el LLM es llama3.1, un modelo de 8B,
y en la S15 se vio que un modelo de ese tamaño no elige bien qué
herramienta usar.

**Decisión.** El router son reglas en Python: palabras clave comparadas con
el mensaje en minúsculas y sin tildes, más una regex para el número de
reserva. El LLM solo redacta la respuesta final en el nodo `responder`.

**Motivo.**
- Deterministas: el mismo mensaje toma siempre la misma ruta.
- Se prueban con pytest sin LLM, sin red y en milisegundos.
- Gratis: no gastan tokens ni añaden latencia.
- Fallan hacia "no lo sé": un mensaje que no encaja en ninguna regla va a
  `charla`, donde el LLM no tiene datos y no puede inventarse una reserva.
- La comprensión del significado la aporta el RAG, que busca por similitud
  y no por palabras exactas.

**Descartado.** Un router con LLM: entiende paráfrasis que las reglas no
cubren, pero con un modelo de 8B se equivoca, es más lento y no se puede
probar sin el modelo.

**Consecuencias.** Las reglas solo cubren las palabras previstas: "¿Puedo
ir con mi perro?" funciona porque "perro" es palabra clave, pero un sinónimo
no previsto acaba en `charla`. Lo cubren las 10 frases de `test_router.py`
(2.1). ⭐ Mejora: un router mixto, con reglas primero y, si ninguna encaja,
el LLM clasificando con salida estructurada.

---

## D3 · El nombre del huésped va en un campo del estado

- **Fase:** 0.2 · **Estado:** vigente

**Contexto.** En la 0.1, al reproducir la conversación de Ana con el agente
del profesor, "¿Cómo me llamo?" falló en el turno 5. Con `VENTANA = 8`, el
LLM solo ve los 8 últimos mensajes, y "Hola, soy Ana" ya había salido de la
ventana. En un hilo corto, donde la presentación seguía dentro, sí acertó.

**Decisión.** Un campo `nombre` en el estado. Lo escribe el router con una
regex sobre "soy X" y "me llamo X", y `responder` lo pone en el prompt de
sistema ("El huésped se llama Marta").

**Motivo.** Un dato que tiene que durar toda la conversación no puede
depender de que el mensaje donde apareció siga dentro de la ventana.

**Descartado.**
- Ampliar la ventana: solo retrasa el fallo y hace el prompt más largo y lento.
- Sacar el nombre del `titular` de la reserva: quien escribe puede estar
  consultando la reserva de otra persona.

**Consecuencias.** La regex solo acepta una palabra que empieza por
mayúscula y se aplica al texto original, para que "soy de Sevilla" no dé
nombre. Un nombre escrito en minúscula ("soy marta") no se detecta. Lo
comprueba el cuarto turno de la conversación de Marta (5.2).

---

## D4 · Rutas de las frases dudosas: la 2, la 3 y la 9

- **Fase:** 0.2 · **Estado:** vigente

**Contexto.** Tres de las 10 frases de `DISEÑO.md` podían ir por dos rutas.

**Decisión.**
- **Frase 3**, "¿Puedo cancelar la reserva 4821?" → `rag`. La regla de
  cancelaciones se evalúa antes que el número de reserva.
- **Frase 9**, "¿Quién ganó el Mundial de 2010?" → `charla`.
- **Frase 2**, "¿A qué hora tengo planeada mi reserva?" → `reserva`. Sin
  número, el nodo usa `ultima_reserva`. Si tampoco hay, el agente pide el número.

**Motivo.**
- Frase 3: `consultar_reserva` no cancela. Lo que el huésped necesita es la
  política de `cancelaciones.txt`.
- Frase 9: no tiene ninguna palabra del hotel, así que no merece la pena
  gastar una búsqueda en Neon. En `charla`, el LLM sin datos dice que solo
  atiende dudas del hotel.
- Frase 2: pregunta por *su* reserva. Pedir el número es mejor que adivinarlo.

**Descartado.**
- Frase 3 a `reserva`: el agente confirmaría la reserva en lugar de explicar
  cómo cancelarla.
- Frase 9 a `rag`: también acabaría en "no lo sé" gracias al umbral, pero
  con una consulta a Neon de más.

**Consecuencias.** El orden de las reglas importa y queda fijado por los
tests de las frases 2, 3 y 9 en `test_router.py` (2.1).

---

## D5 · `ultima_reserva` no guarda las consultas fallidas

- **Fase:** 0.2 · **Estado:** vigente

**Contexto.** `ultima_reserva` es lo que permite preguntar "¿Qué tiempo hará
esos días?" sin repetir la ciudad ni las fechas.

**Decisión.** El nodo `reserva` solo escribe `ultima_reserva` si la consulta
salió bien. Un error (formato inválido o reserva inexistente) no la toca. Una
reserva cancelada sí se guarda, con su `estado`.

**Motivo.** Si un error sobrescribiera el campo, un número mal tecleado
borraría la reserva válida anterior y "esos días" ya no tendría fechas. Una
reserva cancelada no es un error: existe, el LLM ve que está cancelada y lo dice.

**Descartado.** Guardar siempre la última respuesta, sea cual sea: es más
simple, pero pierde datos buenos por culpa de un error.

**Consecuencias.** Lo comprueba un test de dos turnos: una reserva válida,
después una inexistente, y `ultima_reserva` sigue siendo la primera (3.2).

---

## D6 · `tiempo_en_destino` devuelve un dict y recorta la previsión con un aviso

- **Fase:** 0.2 · **Estado:** vigente

**Contexto.** La previsión de Open-Meteo llega a unos 16 días, y una
estancia puede empezar dentro del rango y terminar fuera.

**Decisión.**
- Las dos herramientas devuelven un dict, y los errores como
  `{"error": "mensaje útil"}`, nunca como una excepción.
- Si `desde` está en rango y `hasta` no, `tiempo_en_destino` devuelve los
  días con previsión y añade un campo `aviso`.

**Motivo.**
- Un dict se comprueba mejor en un test (`resultado["dias"][0]["max_c"]`)
  que un texto ya redactado, y el LLM recibe los datos limpios para
  redactarlos él.
- Un error como dato llega al agente y el LLM puede explicarlo; una
  excepción rompería el turno.
- Recortar con aviso da una respuesta útil para la mayoría de la estancia en
  vez de un error.

**Descartado.**
- Devolver texto ya redactado: obliga a comprobar frases en los tests.
- Dar error si cualquier día cae fuera de rango: la reserva 2468 (hoy + 13 a
  hoy + 18) no recibiría ninguna previsión.

**Consecuencias.** El LLM tiene que transmitir el `aviso` al huésped, y eso
lo indica el prompt de sistema. Lo comprueban los tests con la API simulada
(1.3).

---

## D7 · Las ciudades no son palabras clave del RAG

- **Fase:** 0.2 · **Estado:** vigente

**Contexto.** `hoteles.txt` tiene una regla por hotel y cada una nombra su
ciudad. Parecía natural que "Sevilla" llevara a ese documento.

**Decisión.** Las palabras clave de `hoteles.txt` son de ubicación:
"dirección", "dónde está", "cómo llego" y "ubicación". Ninguna ciudad.

**Motivo.** La frase 5 ("¿Qué tiempo hará en Sevilla del 20 al 23 de
diciembre?") tiene que ir a `tiempo`. Si "sevilla" fuera palabra clave del
RAG, las dos reglas chocarían y la ruta dependería del orden de evaluación.

**Descartado.** Poner las ciudades y resolver el choque con el orden de las
reglas: funcionaría, pero es frágil, porque cualquier regla nueva puede
romper el empate.

**Consecuencias.** "¿Tenéis hotel en Valencia?" no tiene palabra de
ubicación y va a `charla`. Lo comprueba el test de la frase 5 en
`test_router.py` (2.1).

---

## D8 · Sin fechas relativas ("mañana") en la extracción

- **Fase:** 0.2 · **Estado:** ⭐ mejora pendiente

**Contexto.** La extracción con regex (2.2) saca las fechas del mensaje,
como "del 20 al 23 de diciembre".

**Decisión.** Solo se extraen fechas explícitas. "Mañana", "este finde" o
"la semana que viene" no se reconocen.

**Motivo.** Cada expresión relativa necesita su propia regex y su propio
cálculo a partir de hoy. Es trabajo extra que no pide ninguna frase de la
conversación de Marta, donde las fechas salen de `ultima_reserva`.

**Descartado.** Implementarlas ahora: retrasaría la fase 2 sin acercar la meta.

**Consecuencias.** "¿Qué tiempo hará mañana en Bilbao?" no encuentra fechas,
y el nodo `tiempo` pide al huésped que las indique. Si sobra tiempo, se
añade con sus tests.
