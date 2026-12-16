# Plan de trabajo · Agente conversacional de una cadena de hoteles

Proyecto final del Máster AI Engineer (Sesión 20). Fecha límite: **~12 de enero de 2027**.
Referencia del profesor (solo lectura): `../proyecto-final/`.

Marca cada tarea con `[x]` al terminarla y haz un commit.

---

## Cómo trabajamos

| Quién | Qué hace |
|---|---|
| **Tú** | Escribes el código, los tests y los commits. |
| **Claude** | Explica cada concepto antes del código, da pistas y ejemplos aislados cuando te atascas, y revisa lo que escribes. La fontanería (Dockerfile, scripts de Azure, workflows) la escribe Claude y te la explica línea a línea. |

Cada tarea sigue el mismo ciclo: **entender → leer la referencia → construir → comprobar → commit**.

### Buenas prácticas en todas las fases

- Git desde el primer día, con un commit pequeño por tarea y un mensaje que diga *qué* y *por qué*.
- Secretos solo en `.env` (excluido en `.gitignore`). En el repositorio solo va `.env.example`.
- Cada test se escribe junto con su código, no al final.
- Un cambio cada vez, y ejecútalo antes de pasar al siguiente.
- Mide antes de decidir: el umbral del RAG, los tiempos en LangFuse.
- Lleva un `DECISIONES.md` con cada decisión y su motivo. Será la base del README y de tu explicación en una entrevista.
- La misma versión de Python en todas partes: **3.12** en tu Mac, en la CI y en Docker.

---

## La meta: la conversación de Marta

Cada mensaje se lanza en un proceso nuevo: quien recuerda es Postgres, no la RAM.

| Marta escribe | El agente responde usando |
|---|---|
| "Hola, soy Marta. ¿Me confirmas mi reserva 4821?" | la herramienta `consultar_reserva` |
| "¿Qué tiempo hará esos días?" | la herramienta `tiempo_en_destino`. La ciudad y las fechas salen de la **memoria** (`ultima_reserva`) |
| "¿Puedo llevar a mi perro?" | el RAG, citando `[mascotas.txt]` |
| "¿Cómo me llamo?" | la memoria: "Te llamas Marta" |

---

## Calendario

| Semana | Fechas | Fases |
|---|---|---|
| 1 | 14–20 dic | 0 · Diseño · 1 · MCP · 2 · Grafo y router |
| 2 | 21–27 dic | 3 · Herramientas en el grafo · 4 · LangFuse · 5 · Memoria |
| 3 | 28 dic–3 ene | 6 · RAG · 7 · Tests y CI |
| 4 | 4–10 ene | 8 · Web y Docker · 9 · Azure y CD |
| Margen | 11–12 ene | 10 · README y demo |

Si vas con retraso, sáltate primero las tareas marcadas con ⭐ (mejoras opcionales). Lo obligatorio es: grafo, memoria, RAG, una herramienta MCP, LangFuse, tests + CI y el despliegue.

### Riesgos que conviene resolver la semana 1

- [x] **Cuenta de Azure.** Azure for Students activo: 100 USD, caduca el 13-12-2027.
- [x] **Azure OpenAI.** Región permitida: **France Central** (Sweden Central bloqueada por la directiva de la suscripción). El despliegue de gpt-4.1-mini responde (13-12-2026). Todos los recursos de Azure irán en `francecentral`.
- [x] **Python 3.12.** Tu Mac tiene 3.11, pero `uv venv --python 3.12` descarga 3.12.13 por su cuenta (probado en la 0.1).

---

## Fase 0 · Diseño y preparación

**Objetivo:** saber qué vas a construir y tener el entorno listo.

**Conceptos:** agente frente a chatbot · la arquitectura (grafo en el centro; memoria, RAG y herramientas alrededor; LangFuse observando) · entorno virtual y `.env`.
**Para ti:** git (`.gitignore`, `git init`, `remote`, commits pequeños) y entornos virtuales con `uv`.

- [x] **0.1** Ejecuta el proyecto del profesor tal cual: `pytest`, el servidor MCP y el agente por terminal. ✅ Reproduces la conversación de Ana en tu Mac.
- [x] **0.2** Diseña tu agente en `DISEÑO.md`: 10 frases reales de huéspedes con su ruta, las 2 herramientas (nombre, argumentos, qué devuelven), los temas de los documentos y qué guarda el estado. ✅ Puedes dibujar tu grafo en una hoja.
- [ ] **0.3** Prepara el repositorio: carpetas `agente/` y `mcp/`, `.gitignore`, `.env.example`, `DECISIONES.md`, `git init` y el repositorio en GitHub. Revisa y completa `CLAUDE.md` (ya hay una versión inicial). ✅ Primer commit subido.

## Fase 1 · El servidor MCP: las manos del agente

**Objetivo:** un servidor con las dos herramientas del hotel, probado sin LLM.

**Conceptos (en profundidad):** qué es MCP · host, cliente y servidor · tools, resources y prompts · JSON-RPC (`tools/list`, `tools/call`) · transportes stdio y Streamable HTTP · la documentación y los tipos como contrato · validar siempre en el servidor.
**Para ti:** pytest desde cero (`assert`, fixtures, `parametrize`, `monkeypatch`) · decoradores · anotaciones de tipo · `async`/`await` con `httpx`.

- [ ] **1.1** Reservas falsas (4–5) con fechas **relativas a hoy**, porque la previsión meteorológica solo llega a ~16 días.
- [ ] **1.2** `consultar_reserva(numero)` con validación, y tests para reserva válida, inexistente y con formato incorrecto. ✅ pytest en verde.
- [ ] **1.3** `tiempo_en_destino(ciudad, desde, hasta)` con Open-Meteo (geocoding + forecast). Gestiona ciudad no encontrada, fechas fuera de rango y API caída. Tests con la API simulada.
- [ ] **1.4** Conecta el servidor a Claude Code (`claude mcp add`) o al MCP Inspector y llama a las herramientas a mano.
- [ ] **1.5** Modo HTTP, ruta `/salud` y logs en JSON por stderr. Pruébalo con un cliente en Python.

**Comprueba:** ¿por qué no puedes usar `print()` en modo stdio? ¿Qué ganas con MCP frente a importar la función directamente?
**Referencia:** `mcp/server.py`, `mcp/logs.py`, `mcp/tests/`

## Fase 2 · El grafo y el router: el pegamento

**Objetivo:** un agente que recibe un mensaje, decide el camino y responde (herramientas aún simuladas).

**Conceptos:** el LLM solo redacta · LangGraph: estado, nodos, aristas y arista condicional · el reducer `add_messages` · router por reglas frente a router con LLM · prompt de sistema · dobles de prueba (`FakeListChatModel`).
**Para ti:** repaso de LangGraph · `TypedDict` y `Annotated` · expresiones regulares con `re` · tests guiados (primero el test, luego el código).

- [ ] **2.1** Escribe primero `test_router.py` con las 10 frases de `DISEÑO.md` y después `router.py` hasta que pasen. Rutas: `reserva`, `tiempo`, `rag`, `charla`.
- [ ] **2.2** Extracción con regex: número de reserva y, si aparecen, ciudad y fechas. Con tests.
- [ ] **2.3** El estado y el grafo: router → 4 nodos provisionales → `responder`.
- [ ] **2.4** El nodo `responder` con Ollama y el prompt de sistema, más un modo interactivo por terminal.
- [ ] **2.5** Test del grafo con el LLM falso.

**Comprueba:** ¿qué ruta toma "¿Puedo cancelar la reserva 4821?" y es la que quieres?
**Referencia:** `agente/router.py`, `agente/agente.py`, `agente/tests/`

## Fase 3 · Conectar las herramientas al grafo

**Objetivo:** los nodos `reserva` y `tiempo` llaman a tu servidor MCP de verdad.

**Conceptos:** cliente MCP por HTTP (el agente solo conoce `MCP_URL`) · puente entre código asíncrono y síncrono (`asyncio.run`) · encadenar herramientas con código a través del estado · resiliencia: tiempo límite, error controlado y mensaje amable.
**Para ti:** `try`/`except` y excepciones · `asyncio`.

- [ ] **3.1** `herramientas.py`: `llamar_tool(nombre, args)` con tiempo límite y medición de milisegundos.
- [ ] **3.2** Nodo `reserva`: regex → `consultar_reserva` → guardar en `ultima_reserva`.
- [ ] **3.3** Nodo `tiempo`: ciudad y fechas del mensaje o, si faltan, de `ultima_reserva`. Si no hay ninguna, pedirlas.
- [ ] **3.4** Servidor caído: el agente responde "ahora no puedo consultar reservas" en vez de romperse. Con test.
- [ ] **3.5** Test principal: dos turnos, el segundo sin ciudad ni fechas. Comprueba los argumentos que recibió la herramienta falsa.

**Comprueba:** ¿dónde vive `ultima_reserva` ahora y qué pasa si cierras el programa?

## Fase 4 · Observabilidad con LangFuse: los ojos

**Objetivo:** cada mensaje deja una traza con el camino, la herramienta, los tiempos y los tokens.

**Conceptos:** traza y observaciones · sesión (`session_id` = hilo) · `CallbackHandler` · latencia, tokens y coste.
**Para ti:** gestores de contexto (`with`).

- [ ] **4.1** Integrar LangFuse en `turno()`: observación raíz, atributos de sesión y `CallbackHandler`.
- [ ] **4.2** Observaciones de tipo herramienta para las llamadas MCP.
- [ ] **4.3** Lanza 5 mensajes y anota en `DECISIONES.md` el paso más lento de cada uno.
- [ ] **4.4** Sin claves de LangFuse (CI, tests), el agente funciona igual.

**Comprueba:** si una respuesta sale mal, ¿cómo sabes si falló el router, la herramienta o el LLM?

## Fase 5 · Memoria persistente con PostgreSQL

**Objetivo:** la conversación de Marta funciona en 4 procesos distintos.

**Conceptos:** checkpointer (guarda el estado tras cada nodo) · `thread_id` y aislamiento entre hilos · ventana de mensajes · estado estructurado frente a "que lo recuerde el LLM" · datos personales y RGPD.
**Para ti (tu terreno):** iremos rápido en la parte SQL y profundizaremos en lo que hace LangGraph.

- [ ] **5.1** `PostgresSaver` con Neon (`DATABASE_URL` en `.env`) y `setup()`.
- [ ] **5.2** La conversación de Marta en 4 procesos.
- [ ] **5.3** Explora con SQL las tablas `checkpoints`, `checkpoint_blobs` y `checkpoint_writes`: ¿cuántos checkpoints genera un mensaje y por qué?
- [ ] **5.4** ⭐ Opciones `--historial` y `--borrar` (derecho al olvido).
- [ ] **5.5** Test `test_hilos_separados`.

## Fase 6 · RAG con PGVector: lo que sabe el hotel

**Objetivo:** el agente responde con los documentos del hotel, cita la fuente y dice "no lo sé" cuando no hay nada relevante.

**Conceptos:** embeddings · distancia coseno y el operador `<=>` · trocear por estructura (una regla por fragmento) · los k más cercanos y el umbral medido · indexar frente a consultar · índices HNSW (cuándo compensan).

- [ ] **6.1** Documentos: `checkin_checkout.txt`, `cancelaciones.txt`, `mascotas.txt`, `servicios.txt`, `hoteles.txt`. Formato: una línea de título y luego una regla por línea, empezando por `- `.
- [ ] **6.2** `rag.py`: trocear, indexar en la tabla `hotel_fragmentos` y recuperar.
- [ ] **6.3** Mide el umbral con 10 preguntas (6 del hotel y 4 ajenas) y justifícalo en `DECISIONES.md`.
- [ ] **6.4** Nodo `rag` con filtro por umbral y fuente, y su test.
- [ ] **6.5** ⭐ Prueba otra forma de trocear y compara resultados.

**Comprueba:** ¿qué responde el agente a "¿Quién ganó el Mundial de 2010?" y por qué está bien?

## Fase 7 · Calidad automática: tests, ruff y CI

**Objetivo:** cada push se comprueba solo en una máquina limpia de GitHub.

**Conceptos (en profundidad):** pirámide de tests · linter y reglas de seguridad (S608) · GitHub Actions: `on`, `jobs`, `steps`, `runs-on`, `secrets` · secretos por entorno · instalar en la CI solo lo que se prueba.
**Para ti:** git con ramas y pull requests, para que la CI revise antes de mezclar en `main`.

- [ ] **7.1** `ruff check` y `ruff format` en las dos piezas. Arregla o justifica cada aviso.
- [ ] **7.2** Revisa qué cubren los tests: router, extracción, grafo, memoria, umbral, herramientas y servidor caído.
- [ ] **7.3** `requirements-ci.txt` sin torch.
- [ ] **7.4** `ci.yml` con los trabajos de calidad y secretos. ✅ CI en verde en GitHub.
- [ ] **7.5** ⭐ Rompe una regla del router en una rama y mira cómo la CI lo detecta en el pull request.

## Fase 8 · La web y los contenedores

**Objetivo:** el chatbot funciona en el navegador y dentro de un contenedor Docker en tu Mac.

**Conceptos (en profundidad):** FastAPI (`POST /api/chat`, `GET /salud`) · Docker: imagen, contenedor, capas y caché · buenas prácticas de imagen (torch solo CPU, modelo descargado al construir, sin `.env`, sin root) · configuración por entorno.

- [ ] **8.1** `web.py` y la página del chat. ✅ Chat funcionando en `localhost`.
- [ ] **8.2** `crear_llm()`: Ollama en local y Azure OpenAI si hay endpoint.
- [ ] **8.3** Dockerfiles del agente y del servidor MCP, y `.dockerignore`. Constrúyelos y ejecútalos en tu Mac (tienes Docker instalado).

**Comprueba:** ¿por qué la imagen pesa más de 1 GB y por qué eso descarta Vercel?

## Fase 9 · Producción en Azure con despliegue continuo

**Objetivo:** una URL pública que se actualiza sola con cada push en verde.

**Conceptos (en profundidad):** Container Apps · acceso interno y externo · registro de imágenes · secretos de la aplicación · CD con OIDC · coste y apagado.

Lo que ya sabes de AWS, traducido:

| Azure | AWS |
|---|---|
| Resource group | Agrupar recursos de un proyecto (como un stack de CloudFormation) |
| Container Apps | App Runner / ECS Fargate |
| Container Apps Environment | La red privada (VPC) y el clúster de ECS |
| Container Registry (ACR) | ECR |
| Azure OpenAI | Bedrock |
| Log Analytics | CloudWatch Logs |
| Entra ID + credencial federada | Rol de IAM con proveedor OIDC para GitHub |
| `az` | `aws` |

- [ ] **9.1** Lee `desplegar.sh` línea a línea y adáptalo.
- [ ] **9.2** Despliega y prueba la URL desde el móvil. Revisa logs y trazas.
- [ ] **9.3** `conectar_github.sh` + `cd.yml`. Cambia el prompt de sistema y comprueba que llega solo a producción.
- [ ] **9.4** Alerta de presupuesto en Azure y prueba de `apagar.sh`.

**Comprueba:** si alguien roba tus Secrets de GitHub, ¿puede leer tu base de datos?

## Fase 10 · Tu pieza de portfolio

- [ ] **10.1** README: qué hace, diagrama de arquitectura, cómo ejecutarlo, decisiones, costes, cómo apagarlo y limitaciones.
- [ ] **10.2** Demo grabada de la conversación de Marta, con el enlace a una traza.
- [ ] **10.3** Explicación de 2 minutos ensayada para una entrevista.

**Retos opcionales (ejercicio 2):**
- [ ] ⭐ Nodo que valida la respuesta contra los datos (CRAG, S11).
- [ ] ⭐ Router mixto: reglas primero y, si ninguna encaja, el LLM clasifica con salida estructurada.
- [ ] ⭐ Dataset de 5 preguntas de evaluación en LangFuse.
- [ ] ⭐ Reservas en una tabla de Neon en vez de un diccionario.
