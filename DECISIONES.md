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
| D9 | Las reservas falsas tienen fechas relativas a hoy | 0.2 | vigente |
| D10 | Todos los recursos de Azure en France Central | 0 | vigente |
| D11 | Un solo servidor MCP con los dos transportes, elegidos por variable de entorno | 1.5 | vigente |
| D12 | Orden y palabras clave del router | 2.1 | vigente |
| D13 | Extracción: ciudad por lista cerrada, año de la fecha de fin y dos formas de fecha | 2.2 | vigente |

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
- Frase 9 a `rag`: con un buen umbral (6.3) también debería acabar en
  "no lo sé", pero con una consulta a Neon de más.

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

---

## D9 · Las reservas falsas tienen fechas relativas a hoy

- **Fase:** 0.2 · **Estado:** vigente

**Contexto.** `tiempo_en_destino` solo tiene previsión desde hoy hasta
hoy + 15. La conversación de Marta tiene que funcionar el día que se
ejecute: en la CI, en la demo del 12 de enero y en producción.

**Decisión.** Las fechas de entrada y salida de cada reserva se guardan como
"hoy + N días" y se calculan **en cada llamada** a `consultar_reserva`. Cada
reserva tiene un N elegido para probar un caso (tabla de `DISEÑO.md`): toda
la estancia con previsión (4821), previsión parcial (2468) y fuera de rango (9001).

**Motivo.** Así cada reserva sigue probando su caso cualquier día del año.

**Descartado.**
- Fechas fijas: en dos semanas estarían en el pasado y la conversación de
  Marta, la demo y la CI fallarían.
- Calcularlas una sola vez al arrancar el servidor: en Azure el contenedor
  puede estar encendido varios días, y las fechas se irían quedando atrás.

**Consecuencias.** Los tests no pueden comparar con una fecha escrita a mano:
calculan la fecha esperada con `date.today() + timedelta(days=N)` o fijan
"hoy" con `monkeypatch` (1.2).

---

## D10 · Todos los recursos de Azure en France Central

- **Fase:** 0 (riesgos de la semana 1) · **Estado:** vigente

**Contexto.** La suscripción de Azure for Students tiene una directiva de
regiones permitidas: Sweden Central, la que usa el profesor, está bloqueada,
y France Central está permitida. El despliegue de `gpt-4.1-mini` (Global
Standard) se comprobó en France Central el 13-12-2026.

**Decisión.** Todo en `francecentral`: el grupo de recursos, el registro de
imágenes, las Container Apps y Azure OpenAI.

**Motivo.** Es una región permitida y tiene el modelo. Si el agente y el
modelo están en la misma región, hay menos latencia, y los scripts solo
tienen una región que configurar.

**Descartado.**
- Sweden Central: bloqueada por la directiva.
- Azure OpenAI en una región y el resto en otra: más latencia en cada
  respuesta y dos regiones que vigilar.

**Consecuencias.**
- Hay que adaptar `desplegar.sh` y los demás scripts del profesor (9.1).
- El tipo de despliegue Global Standard puede procesar las peticiones en
  cualquier región de Azure, aunque el recurso esté en Francia. Para
  garantizar que los datos no salen de la UE habría que usar el tipo Data
  Zone Standard (UE). Es un punto que se menciona en el README (10.1),
  junto a los datos personales de la fase 5.

---

## D11 · Un solo servidor MCP con los dos transportes, elegidos por variable de entorno

- **Fase:** 1 (tarea 1.5) · **Estado:** vigente

**Contexto.** El servidor MCP tiene dos clientes. En local, Claude Code y
el agente lo arrancan como proceso hijo y hablan por stdio. En Azure
(fase 9), el agente y el servidor van en contenedores distintos y ninguno
puede arrancar al otro, así que hablan por Streamable HTTP. Las tools y
los mensajes JSON-RPC son los mismos: solo cambia el transporte.

**Decisión.** Un solo `server.py`. Al arrancar lee `MCP_TRANSPORT`: con
`http` sirve por Streamable HTTP en `0.0.0.0` y en el puerto de `PORT`
(8000 por defecto); con `stdio`, o si la variable no existe o está vacía,
usa stdio. El valor se normaliza (`strip().lower()`), así que `HTTP` también
vale. Cualquier otro valor (`htpp`, `web`) detiene el arranque con el log
`transporte_invalido` y el código de salida 2. El log `arranque` registra
qué transporte se ha elegido.

**Motivo.** El código que se prueba en local es el mismo que se despliega,
y solo cambia la configuración (la regla de *12-factor*: la configuración
va en el entorno). Por defecto se usa stdio, así que Claude Code, el MCP
Inspector y los tests siguen funcionando sin configurar nada. Un valor
desconocido falla al arrancar (*fail fast*) porque, si cayera en stdio, en
un contenedor leería EOF, saldría con código 0 y la nube lo reiniciaría en
bucle sin ningún error que explique por qué.

**Descartado.**
- Dos ficheros, uno por transporte: duplican el arranque, y un cambio en
  uno puede olvidarse en el otro.
- Un argumento de línea de comandos (`--http`): funciona igual, pero en
  Azure Container Apps y en Docker la configuración se pasa con variables
  de entorno, igual que `PORT`.
- Solo HTTP, también en local: obligaría a arrancar el servidor a mano
  antes de usar Claude Code o el agente.
- Tratar cualquier valor distinto de `http` como stdio (la versión del
  profesor): una errata en la configuración de Azure no daría ningún
  error, solo un contenedor que se reinicia.

**Consecuencias.**
- La imagen Docker del servidor (8.3) tiene que fijar `MCP_TRANSPORT=http`.
  Si no, el contenedor arranca en stdio y no escucha en ningún puerto.
- `0.0.0.0` es obligatorio dentro de un contenedor; ruff lo marca (S104)
  y se justifica con `# noqa: S104`. Quién puede entrar lo decide el
  cortafuegos de Azure, no el código.
- La ruta `/salud` solo existe en modo HTTP. Es la que usa la sonda de
  Azure (9.2) y la que comprueba primero `cliente_http.py`.
- Los tests llaman a las funciones directamente, así que no prueban
  ningún transporte. HTTP se prueba a mano con `cliente_http.py`.

---

## D12 · Orden y palabras clave del router

- **Fase:** 2 (tarea 2.1) · **Estado:** vigente

**Contexto.** La D4 solo fijaba que la regla de cancelaciones va antes que
el número de reserva. Al escribir `router.py` hacía falta el orden completo
de las reglas, y `DISEÑO.md` no daba palabras clave para `tiempo` ni
decía qué hacer con un número de 4 cifras.

**Decisión.**
- Orden de las reglas: `rag` > `tiempo` > `reserva` > `charla`. La primera
  que encaja gana, y `charla` es lo que queda cuando no encaja ninguna.
- `rag`: las "palabras del huésped" de la tabla 3 de `DISEÑO.md`, una tupla
  por documento, escritas ya en minúsculas y sin tildes, porque se comparan
  con el mensaje normalizado (`"direccion"`, no `"dirección"`).
- `tiempo`: `tiempo`, `temperatura`, `prevision`, `calor`, `frio` y las
  raíces `llov`, `lluv` y `lluev` (llover, lloverá, lluvia, llueve).
- `reserva`: solo la palabra "reserva". Un número de 4 cifras no decide la
  ruta.

**Motivo.**
- `rag` antes que `tiempo`: "tiempo" también significa duración. "¿Cuánto
  tiempo antes puedo cancelar?" pide la política de cancelaciones.
- `tiempo` antes que `reserva`: "¿Qué tiempo hará durante mi reserva?"
  pregunta por el tiempo. El nodo `tiempo` saca la ciudad y las fechas de
  `ultima_reserva`.
- El número no decide: "¿Quién ganó el Mundial de 2010?" (frase 9) tiene 4
  cifras. Para las frases 1 y 2 basta con la palabra "reserva".
- Las raíces cubren las formas del verbo sin necesidad de una lista de
  conjugaciones.

**Descartado.**
- Un número de 4 cifras como señal de `reserva`: la frase 9 iría a `reserva`.
- "hora" como palabra clave: aparece en la 2 ("¿A qué hora tengo planeada mi
  reserva?") y en la 8 ("¿A qué hora es el check-in?"), que van por rutas
  distintas.
- Una sola tupla con todas las palabras del RAG: funciona igual, pero con
  una por documento se revisan fila a fila contra `DISEÑO.md`.

**Consecuencias.**
- Los tests de las frases 3 y 9 protegen el orden. Se comprobó con dos
  mutaciones: con `reserva` antes que `rag` falla la 3, y si el número basta
  para `reserva` falla la 9.
- Un "4821" suelto va a `charla`. Pasa cuando el agente pide el número y el
  huésped contesta solo con él. Se revisa en la 3.2, con el nodo `reserva`.
- Las palabras de `tiempo` y el orden `rag` > `tiempo` > `reserva` no los
  cubre ninguna de las 10 frases: solo los documentan los ejemplos del
  docstring de `decidir`.

---

## D13 · Extracción: ciudad por lista cerrada, año de la fecha de fin y dos formas de fecha

- **Fase:** 2 (tarea 2.2) · **Estado:** vigente

**Contexto.** Los nodos necesitan sacar del mensaje el número de reserva,
la ciudad, las fechas y el nombre. `tiempo_en_destino` pide fechas
`AAAA-MM-DD` y una ciudad que encuentre el geocoding, pero el huésped no
dice el año ("del 20 al 23 de diciembre") y escribe las ciudades a su
manera ("bilbao").

**Decisión.** Cuatro funciones en `router.py`, cada una devuelve el dato o
`None`:
- `numero_reserva`: el primer número de 4 cifras sueltas (`\b\d{4}\b`),
  como `str`.
- `ciudad`: una lista cerrada con las 5 ciudades de los hoteles. Se buscan
  en el mensaje normalizado y se devuelven bien escritas (`"Bilbao"`).
- `fechas`: dos formas, "del N al M de MES" y "el N de MES" (un solo día).
  El año es el de la próxima vez que llega la fecha de **fin**, y el día de
  hoy cuenta como "no pasado". `hoy` es un parámetro opcional.
- `nombre`: la regex de la D3, sin `re.IGNORECASE`. La mayúscula opcional
  va solo en `[Ss]oy` y `[Mm]e llamo`.

**Motivo.**
- Lista cerrada: el huésped pregunta por el tiempo en su destino, que es una
  ciudad con hotel. Si la ciudad no está en la lista, la función devuelve
  `None` y el nodo usa `ultima_reserva` o la pide, en lugar de mandar a la
  API un nombre equivocado (el mismo criterio que la D2).
- Año de la fecha de fin: "del 2 al 5 de enero", dicho el 26 de diciembre,
  es el enero siguiente. Una estancia que ya ha empezado ("del 20 al 23"
  dicho el 21) es la de este año.
- `hoy` como parámetro: los tests fijan el día sin `monkeypatch` y no
  dependen de cuándo se ejecutan. Los nodos llaman a la función sin él.
- Sin `re.IGNORECASE`: también haría que `[A-ZÁÉÍÓÚÑ]` aceptara
  minúsculas, y "Soy de Sevilla" daría el nombre "de".

**Descartado.**
- Ciudad con una regex del tipo "en <Mayúscula>": "¿Lloverá en Navidad?"
  daría `Navidad`, y no cubre nombres de varias palabras ("A Coruña").
- Usar siempre el año actual: "del 2 al 5 de enero", dicho en diciembre,
  daría un enero ya pasado.
- Calcular el año a partir de la fecha de inicio: una estancia que ya ha
  empezado se iría al año siguiente.
- Extraer los datos con el LLM: por la D2.

**Consecuencias.**
- "¿Qué tiempo hace en Málaga?" no encuentra ciudad. Una ciudad nueva en la
  cadena se añade a `CIUDADES` y a `hoteles.txt`.
- Un rango que cruza de mes ("del 30 de diciembre al 2 de enero") devuelve
  `None`, igual que las fechas relativas (D8).
- El 29 de febrero solo se reconoce si el año que toca es bisiesto.
- Si el mensaje trae una fecha con año antes que el número ("el 20/12/2026,
  reserva 4821"), `numero_reserva` devuelve `"2026"`.
- Si la estancia ya ha empezado, `desde` es una fecha pasada y el servidor
  responde con el error 3 (fuera de rango). Se revisa en la 3.3: el nodo
  `tiempo` puede usar hoy como `desde`.
- Lo cubren 33 casos de `test_router.py`. Cuatro mutaciones (`re.IGNORECASE`,
  `>` en vez de `>=`, el año a partir de la fecha de inicio y el año fijo)
  hacen fallar al menos un test cada una.
