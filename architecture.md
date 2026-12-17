# Arquitectura técnica — Problema 5: Urgencia, quién sigue y a quién se le pasó el tiempo

Documento de arquitectura del servicio que recibe los eventos de un servicio de urgencia, calcula quién debería ser atendido a continuación, alerta cuando alguien excede su tiempo objetivo y asigna box a través de un sistema de camas que falla a veces. Fecha de referencia del challenge: 16-12-2026.

**Cómo leer este documento.** Cada afirmación relevante lleva una etiqueta:

- **[REQUISITO]**: lo exige el enunciado (reglas R1 a R7, criterios CA1 a CA6, historias de usuario, apartado «Suma si» o contratos de los archivos recibidos).
- **[DECISIÓN]**: elección de arquitectura tomada aquí; el enunciado no la impone.
- **[SUPUESTO]**: hecho que se da por cierto sin que el enunciado o los datos lo confirmen.
- **[PENDIENTE]**: punto abierto; se indica qué lo resuelve.

Las reglas marcadas como *verificadas* se comprobaron con código contra `eventos.jsonl` y `ejemplos_aceptacion.json`: reproducen exactamente la cola de las 11:05, la cola de las 12:00, los duplicados, los rechazados y las 11 alertas de saturación del día (cifras en 6.1).

---

## 1. Objetivo y alcance

### 1.1 Objetivo

Entregar, en el tiempo del Build Day, un servicio correcto respecto de los seis criterios de aceptación, trazable (cada cambio de estado queda registrado con su causa) y tolerante a las fallas del sistema de camas, junto con el simulador de ese sistema y las pruebas que lo demuestran.

### 1.2 Alcance

| Incluido | Fuente |
|---|---|
| Servicio que procesa eventos, calcula la cola, escala prioridades y emite alertas | [REQUISITO] R1 a R4, R7, CA1 a CA4 |
| Asignación de box con conector tolerante a fallas (3 s por intento, hasta 2 reintentos, clave de idempotencia, estado «pendiente de box») | [REQUISITO] R5, R6, CA5, CA6 |
| Simulador del sistema de camas según el contrato | [REQUISITO] «Qué entregas» |
| Registro de cada cambio de estado | [REQUISITO] «Suma si» |
| Pruebas con eventos desordenados y métricas de reintentos y de tiempos excedidos | [REQUISITO] «Suma si» |
| API REST, CLI de carga y README con el modelo de estados | [REQUISITO] «Qué entregas» (la API y la CLI son la forma elegida de entrega; no hay interfaz gráfica) |
| Persistencia local en SQLite | [DECISIÓN] D12 |

| Excluido | Fuente |
|---|---|
| Interfaz gráfica, sistema de camas real, autenticación | [REQUISITO] «Fuera de alcance» |
| Colas de mensajes, workers en segundo plano, cache, orquestación de contenedores | [DECISIÓN] D1, D6 |
| Reintentos automáticos programados y *circuit breaker* hacia el sistema de camas | [DECISIÓN] D9, con el punto abierto en P3 |
| Liberación de boxes en el simulador (el contrato no define esa operación) | [DECISIÓN] D10 |
| Conciliación entre el box informado por el evento `inicio_atencion` y el box que devuelve el sistema de camas | [DECISIÓN] D11 |

### 1.3 Criterios de éxito

1. Los seis criterios CA1 a CA6 pasan como pruebas automatizadas reproducibles (semilla fija, sin depender del azar). [REQUISITO]
2. Al procesar el archivo completo, el servicio devuelve las cifras y listas de `ejemplos_aceptacion.json` sin ajustes manuales. [REQUISITO]
3. Con el sistema de camas caído, la ingesta de eventos, la cola y las alertas siguen funcionando sin pérdida de datos. [REQUISITO] R6 y pregunta de defensa.
4. Cualquier estado de un paciente se puede explicar desde `GET /registro` hasta el evento que lo causó. [REQUISITO] «Registro de cada cambio de estado».

---

## 2. Decisiones arquitectónicas y justificación

| ID | Decisión | Por qué |
|---|---|---|
| D1 | **Monolito modular en un solo proceso**, con el simulador de camas como segunda aplicación pequeña en el mismo repositorio. | El volumen es mínimo (311 eventos en poco más de 12 horas) y el equipo es una persona. Un solo proceso elimina redes, despliegues y fallas parciales entre servicios propios. |
| D2 | **Núcleo de dominio puro** (sin red, sin base de datos, sin reloj de pared) detrás de interfaces (*puertos*) que los adaptadores implementan. | Las reglas R2 a R4 y R7 se prueban con objetos en memoria, sin infraestructura. La persistencia y el conector HTTP se sustituyen por dobles en pruebas. |
| D3 | **Tiempo de dominio explícito.** Toda regla se calcula con la `fecha_hora` del evento o con un tiempo de referencia que indica quien consulta; el reloj de pared solo se usa para metadatos operativos. | Es lo que hace deterministas los resultados: la cola «a las 11:05» y las alertas del día no dependen de cuándo se ejecute la prueba. |
| D4 | **Los eventos se procesan en el orden de llegada, sin reordenar.** La tolerancia a eventos desordenados consiste en validar cada evento contra el estado del paciente, rechazarlo e informarlo si no procede. | Un sistema en vivo no puede reordenar eventos que todavía no llegaron. Además, los tres eventos fuera de orden del dataset deben aparecer como rechazados, no como reubicados. *Verificado*: procesar el archivo en su orden reproduce las listas esperadas. |
| D5 | **Una transacción por evento**, que incluye el cambio de estado, los escalamientos y las alertas que ese evento provoca. | Un evento aceptado o deja todos sus efectos o no deja ninguno; un evento repetido no deja ninguno (CA3). |
| D6 | **Evaluación perezosa del tiempo**, sin procesos en segundo plano: los hechos que dependen del reloj (tiempo excedido, escalamiento, saturación) se calculan al aceptar un evento y al pedir la cola. | Evita hilos, bloqueos y pruebas con esperas reales. El costo es que una alerta aparece cuando llega un evento o alguien consulta la cola (ver P2). |
| D7 | **La asignación de box es un comando explícito** (`POST /asignaciones-box`) y nunca forma parte de la ingesta de eventos. | El conector puede tardar hasta 9 s por asignación. Si la ingesta llamara al sistema de camas, un evento tardaría hasta 9 s en procesarse y fallaría cuando camas falla, contra lo que pide R6. |
| D8 | **Clave de idempotencia determinista por episodio**: `box:{paciente_id}:{event_id_del_triage}`. | Un timeout no dice si el sistema de camas ya asignó. Reintentar con la misma clave devuelve el mismo box (contrato). Se deriva del triage para que un segundo episodio del mismo paciente no herede el box del primero. |
| D9 | **Política de reintentos fija, sin *circuit breaker*.** | R5 fija la política (3 s, 2 reintentos). Un interruptor que se abriera antes del tercer intento rompería CA5. El costo de no tenerlo se acota en la sección 8.4. |
| D10 | **Simulador con memoria propia de claves y boxes**: cada clave nueva recibe el siguiente box de una piscina configurable (8 boxes, como el dataset), en orden rotativo. | El contrato no define liberación de boxes. El simulador garantiza «una clave, un box» y deja constancia en `GET /estado`. |
| D11 | **El `box` del evento `inicio_atencion` se guarda tal como llega** y no se contrasta con el sistema de camas. | En el dataset el mismo box aparece en atenciones que se solapan (35 casos; por ejemplo BOX-2 a las 06:18 y a las 06:35, sin alta entre ambas), así que ese dato es informativo y no puede validar asignaciones. |
| D12 | **Persistencia en SQLite con el módulo `sqlite3`** y esquema propio versionado. | Transaccional, sin instalación y suficiente para este volumen. En el entorno de desarrollo no están instalados SQLAlchemy ni Alembic, y el modelo tiene 7 tablas simples. |
| D13 | **Código síncrono en todos los niveles.** | Sin complejidad de bucle de eventos; SQLite y `httpx` síncrono son el camino más corto. FastAPI ejecuta los manejadores síncronos en un hilo de trabajo, así que una espera de camas no bloquea a las demás peticiones. |
| D14 | **Reingreso permitido.** Una `llegada` para un paciente ya cerrado abre un episodio nuevo; con un episodio abierto se rechaza. | Los pacientes vuelven a urgencia el mismo día. El dataset no contiene reingresos [SUPUESTO], pero EV-0111 confirma que la segunda llegada con episodio abierto se rechaza. |
| D15 | **Un solo registro de cambios** (`cambio_estado`) para transiciones de estado, escalamientos y cambios de estado del box. | Una sola fuente para reconstruir la historia de un paciente. |

---

## 3. Stack tecnológico

| Capa | Tecnología | Motivo |
|---|---|---|
| Lenguaje | Python 3.12 | Disponible en el entorno de desarrollo; legible para revisión en la defensa. |
| API | FastAPI 0.128, Pydantic 2.12, Uvicorn 0.44 | Validación de esquemas y documentación OpenAPI sin trabajo extra; ya instalados. |
| Persistencia | SQLite mediante `sqlite3` (biblioteca estándar), modo WAL | Ver D12. |
| Cliente HTTP | httpx 0.28 | Timeout explícito por intento y transporte simulable en pruebas; ya instalado. |
| Configuración | pydantic-settings 2.13 | Variables de entorno validadas al arrancar. |
| Pruebas | pytest 9.0, `httpx` con `TestClient` | Ya instalados; las pruebas de extremo a extremo ejecutan servicio y simulador en el mismo proceso. |
| Simulador de camas | FastAPI (segunda aplicación del repositorio) | Mismo stack, proceso separado. |
| Calidad | ruff (estilo y análisis estático) | Una sola herramienta; se instala con `pip`. |
| Formato de intercambio | JSON; JSONL para la carga del dataset | Los archivos recibidos usan esos formatos. |

Dependencias por instalar: ninguna para ejecutar el servicio y sus pruebas; `ruff` solo para desarrollo. Hay acceso a PyPI, pero el diseño no depende de instalar nada en el momento de la demostración.

**Configuración** (variables de entorno; valor por defecto entre paréntesis):

| Variable | Uso |
|---|---|
| `URGENCIA_BD` (`data/urgencia.db`) | Ruta del archivo SQLite del servicio. |
| `URL_CAMAS` (`http://localhost:8001`) | Dirección base del sistema de camas. |
| `CAMAS_TIMEOUT_SEG` (3) | Espera máxima por intento. [REQUISITO] R5 |
| `CAMAS_REINTENTOS_MAX` (2) | Reintentos después del intento inicial. [REQUISITO] R5 |
| `RUTA_TIEMPOS_OBJETIVO` (`tiempos_objetivo.json`) | Tiempos objetivo por categoría. [REQUISITO] R2 |
| `SATURACION_UMBRAL_C3` (5), `SATURACION_VENTANA_MIN` (60) | Regla de saturación. [REQUISITO] R7 |
| `SEMILLA`, `MODO_RAPIDO`, `CANTIDAD_BOXES` (8), `PROB_FALLO` (0.2), `LATENCIA_MAX_SEG` (6) | Solo del simulador. |

`tiempos_objetivo.json` no viene entre los archivos recibidos. El servicio carga un archivo propio con los valores de R2: C1 0 minutos (inmediato), C2 10, C3 60, C4 120 y C5 240. Si aparece el archivo oficial se reemplaza sin tocar código.

---

## 4. Componentes y responsabilidades

| Componente | Tipo | Responsabilidad | Lo que no hace |
|---|---|---|---|
| `api/` | Adaptador de entrada | Exponer el contrato HTTP, validar la forma de las peticiones, traducir resultados del dominio a códigos HTTP, publicar OpenAPI en `/docs`. | Reglas de negocio. |
| `cli.py` | Adaptador de entrada | Cargar un archivo JSONL, mostrar la cola y un resumen de procesamiento. | Reglas de negocio. |
| `aplicacion/` | Casos de uso | Delimitar transacciones y coordinar dominio, repositorio y conector: `ProcesarEvento`, `CargarEventos`, `ConsultarCola`, `AsignarBox`, `ListarAlertas`, `VerPaciente`. | Cálculo de reglas. |
| `dominio/` | Núcleo puro | Máquina de estados y validación (R1), tiempos objetivo (R2), orden de la cola (R3), escalamiento (R4), saturación (R7), evaluación en un tiempo de referencia. | Ninguna entrada/salida: no abre conexiones, no lee el reloj. |
| `dominio/puertos.py` | Interfaces | `Repositorio` (lecturas y escrituras de estado), `ConectorCamas` (asignar con clave), `Reloj` (tiempo de pared para metadatos). | — |
| `infraestructura/persistencia/` | Adaptador de salida | Guardar y leer en SQLite dentro de transacciones; aplicar migraciones. | Reglas. |
| `infraestructura/camas/` | Adaptador de salida | Llamar a `POST /asignar` con timeout, reintentos y clave; registrar cada intento; clasificar errores. | Elegir a quién asignar. |
| `infraestructura/registro.py` | Infraestructura | Logs en JSON con identificadores; métricas agregadas. | — |
| `simulador_camas/` | Aplicación separada | Cumplir el contrato del sistema de camas con latencia y fallas, semilla, modo rápido e inyección de fallos para pruebas. | Conocer el estado de los pacientes. |

**Dependencias entre componentes.** `api/` y `cli.py` llaman solo a `aplicacion/`. `aplicacion/` llama a `dominio/` y a los puertos. `infraestructura/` implementa los puertos. `dominio/` no importa ningún otro paquete del proyecto.

---

## 5. Modelo de datos y relaciones

### 5.1 Estados

**Ciclo de vida del episodio de un paciente** [DECISIÓN, modela R1]:

| Estado | Significado |
|---|---|
| `REGISTRADO` | Llegada aceptada; aún sin triage. |
| `EN_COLA` | Con triage; espera atención. Es el único estado que aparece en la cola. |
| `EN_ATENCION` | Con `inicio_atencion` aceptado. |
| `CERRADO` | Con `alta` u `hospitalizacion`. Estado terminal del episodio. |

**Estado del box de un paciente en cola** [DECISIÓN, modela R5 y R6]: `SIN_ASIGNAR`, `PENDIENTE_DE_BOX`, `BOX_ASIGNADO`. Es un atributo independiente del ciclo de vida: un paciente «pendiente de box» o con box asignado sigue en `EN_COLA` hasta que llega su `inicio_atencion`.

### 5.2 Tablas

| Tabla | Propósito | Columnas principales |
|---|---|---|
| `evento_recibido` | Registro append-only de cada evento recibido (una fila por recepción). Es la fuente de verdad de la entrada. | `id` (secuencia de llegada), `event_id`, `paciente_id`, `episodio`, `tipo`, `fecha_hora`, `categoria`, `box`, `payload_json`, `payload_hash`, `resultado` (`aceptado`, `duplicado`, `rechazado`), `motivo_codigo`, `recibido_en` (hora de pared) |
| `paciente` | Estado actual del episodio abierto o del último episodio. | `paciente_id` (clave), `episodio`, `estado`, `categoria`, `llegada_en`, `triage_en`, `triage_event_id`, `atencion_en`, `box_evento`, `cierre_en`, `tipo_cierre`, `escalada_a` (vacío si no escaló), `ultimo_evento_en`, `estado_box`, `box` |
| `cambio_estado` | Registro append-only de cada cambio de estado (D15). | `id`, `paciente_id`, `episodio`, `tipo` (`transicion`, `escalamiento`, `box`), `desde`, `hasta`, `ocurrido_en`, `registrado_en`, `causa_tipo` (`evento`, `tiempo`, `comando`), `causa_id`, `detalle_json` |
| `alerta` | Alertas emitidas. | `id`, `tipo` (`tiempo_excedido`, `saturacion`, `pendiente_de_box`, `inconsistencia_camas`), `emitida_en`, `desde_en`, `paciente_id`, `episodio`, `clave_dedup` (única), `datos_json` |
| `asignacion_box` | Una fila por episodio con asignación pedida. | `clave` (clave primaria, D8), `paciente_id`, `episodio`, `estado` (`EN_CURSO`, `BOX_ASIGNADO`, `PENDIENTE_DE_BOX`, `ANULADA`), `box`, `total_intentos`, `ultimo_error`, `en_curso_desde` (hora de pared) |
| `intento_asignacion` | Registro append-only de cada intento HTTP hacia camas. | `id`, `clave`, `numero_intento`, `resultado` (`ok`, `timeout`, `error_conexion`, `http_503`, `http_5xx`, `http_4xx`, `respuesta_invalida`), `codigo_http`, `latencia_ms`, `box`, `creado_en` |
| `sistema` | Una fila: `reloj_de_dominio` (mayor tiempo de dominio observado). | `id`, `reloj_de_dominio` |

**Integridad que exige la base de datos** (no solo el código):

- Índice único sobre `evento_recibido(event_id)` para las filas con resultado distinto de `duplicado`.
- `asignacion_box.clave` única y tupla `(paciente_id, episodio)` única: un episodio tiene a lo sumo un box.
- `alerta.clave_dedup` única: una alerta `tiempo_excedido` y una `pendiente_de_box` por episodio.

**Tiempos.** `fecha_hora`, `ocurrido_en`, `emitida_en` y `reloj_de_dominio` son tiempos de dominio en el formato de los eventos (`AAAA-MM-DDTHH:MM`, hora local sin zona). `recibido_en` y `en_curso_desde` son horas de pared. Para los hechos que dependen del reloj se guardan dos tiempos: `ocurrido_en` o `desde_en` (cuando se cumplió la condición, por ejemplo triage más 2 × objetivo) y `registrado_en` o `emitida_en` (la evaluación que lo detectó).

### 5.3 Relaciones

- `paciente` 1—a—N `evento_recibido`, por `paciente_id`; `episodio` se completa al aceptar el evento.
- `paciente` 1—a—N `cambio_estado` y 1—a—N `alerta`. Las alertas de saturación no tienen paciente.
- `paciente` 1—a—0..1 `asignacion_box`.
- `asignacion_box` 1—a—N `intento_asignacion`.

### 5.4 Migraciones

El esquema vive en archivos SQL numerados (`persistencia/migraciones/001_inicial.sql`) que se aplican al arrancar dentro de una transacción; la versión se guarda en `PRAGMA user_version`. [DECISIÓN]

---

## 6. Flujos principales y reglas de negocio

### 6.1 Reglas verificadas contra los ejemplos de aceptación

| Regla | Definición precisa | Comprobación |
|---|---|---|
| R2 Tiempos objetivo | Desde `triage_en` hasta el inicio de atención. C1 0, C2 10, C3 60, C4 120, C5 240 minutos. | PAC-104: triage 07:00, 245 min a las 11:05. |
| R3 Orden de la cola | Solo pacientes `EN_COLA`. Menor categoría efectiva primero; a igual categoría, mayor espera desde el triage primero; desempate final por `paciente_id`. | Cola de 25 pacientes a las 12:00 idéntica a la esperada. |
| R4 Escalamiento | En C3, C4 o C5, si la espera es **mayor** que 2 × objetivo, la categoría efectiva baja en uno, una sola vez. C1 y C2 nunca escalan. | PAC-104 pasa a C3 con 245 > 240. PAC-239 (C3, 123 min a las 12:00) escala a C2 y aun así queda tras PAC-225 y PAC-232, que son C2 sin escalar y llevan más tiempo esperando, como en la lista esperada. |
| R7 Saturación | Se cuentan los pacientes en cola con categoría **efectiva** 3 (entrando los C4 escalados y saliendo los C3 escalados a C2). Con 5 o más se emite la alerta, con un máximo de una cada 60 minutos desde la última emitida (ventana móvil). | Las 11 alertas del día coinciden minuto a minuto. Con la categoría base la tercera alerta saldría a las 10:00 en lugar de 10:06; con hora calendario aparecería una alerta a las 08:08 que no está en la lista. |

Cifras de referencia (calculadas con el script de verificación sobre el dataset; en negrita las que el enunciado publica):

| Procesado hasta | Recibidos | Duplicados | Rechazados | Aceptados | Cola | Alertas de saturación |
|---|---|---|---|---|---|---|
| 11:05 | 138 | 2 | 4 | 132 | 26 | 3 |
| 12:00 | **161** | **5** | **4** | 152 | **25** | 4 |
| Día completo (18:37) | 311 | 9 | 4 | 298 | 46 | **11** |

Los cuatro rechazados son EV-9001, EV-9003, EV-9004 y EV-0111:

- EV-9001: `alta` de PAC-240 sin llegada ni triage previos.
- EV-9003: `inicio_atencion` de PAC-241 con llegada pero sin triage.
- EV-9004: `triage` de PAC-242 sin llegada.
- EV-0111: segunda `llegada` de PAC-241, que ya tiene un episodio abierto.

Un evento rechazado no deja rastro en el estado del paciente: PAC-240, PAC-241 y PAC-242 tienen eventos posteriores aceptados. El bloque `dia_completo` de `ejemplos_aceptacion.json` mezcla dos alcances: la cola y los contadores son del corte de las 12:00 y las alertas son de todo el día (van hasta las 18:14).

### 6.2 Transiciones válidas [REQUISITO R1; detalle de los rechazos: DECISIÓN]

| Evento | Válido desde | Efecto | Motivo de rechazo si no procede |
|---|---|---|---|
| `llegada` | Sin episodio abierto | Crea el episodio; `REGISTRADO`. | `llegada_repetida` si hay episodio abierto. |
| `triage` (con `categoria` 1 a 5) | `REGISTRADO` | Guarda categoría y `triage_en`; `EN_COLA`. | `paciente_desconocido` si no hay llegada; `transicion_invalida` en cualquier otro estado. |
| `inicio_atencion` (con `box`) | `EN_COLA` | Guarda `atencion_en` y `box_evento`; `EN_ATENCION`. | `paciente_desconocido` o `transicion_invalida`. |
| `alta`, `hospitalizacion` | `EN_COLA` o `EN_ATENCION` | Guarda `cierre_en`; `CERRADO`. | `paciente_desconocido` o `transicion_invalida`. |

Reglas adicionales de validación [DECISIÓN]:

- Un evento con `tipo` desconocido, `fecha_hora` con formato inválido, `triage` sin categoría o fuera de 1 a 5, o `inicio_atencion` sin `box`, se rechaza con `payload_invalido`.
- Un evento con `fecha_hora` anterior al último evento aceptado del mismo paciente se rechaza con `tiempo_no_monotonico`.
- Un `event_id` repetido con contenido distinto al original se rechaza con `duplicado_inconsistente`; con el mismo contenido es `duplicado` y no tiene efecto.
- Campos que no corresponden al tipo de evento (por ejemplo `categoria` en un `alta`) se conservan en `payload_json` y se ignoran.

### 6.3 Flujo F1: ingestir un evento (`POST /eventos`)

1. Leer el JSON. Si no se puede interpretar o faltan `event_id` o `paciente_id`: HTTP 400 y el evento no entra al registro.
2. Abrir transacción. Buscar `event_id` en `evento_recibido`: si existe, responder `duplicado` (HTTP 200) o rechazar como `duplicado_inconsistente` (HTTP 422). En ambos casos no hay cambios.
3. Validar el contenido (6.2). Si falla: registrar la recepción como `rechazado` con su motivo y responder HTTP 422.
4. Validar la transición y la monotonicidad del tiempo. Si fallan: igual que el punto anterior.
5. Aplicar la transición en `paciente` y añadir la fila `transicion` en `cambio_estado`.
6. Ejecutar la evaluación temporal (6.4) con referencia `max(fecha_hora del evento, reloj_de_dominio)`; actualizar `reloj_de_dominio`.
7. Confirmar la transacción y responder HTTP 201 con el cambio de estado y las alertas generadas.

Los pasos 2 a 6 ocurren en una sola transacción (D5).

### 6.4 Flujo F2: evaluación temporal

Se ejecuta con un tiempo de referencia `t` después de aceptar un evento, antes de responder `GET /cola` y al inicio de `POST /asignaciones-box`. [DECISIÓN D6]

1. Para cada paciente `EN_COLA`, con `espera = t − triage_en`:
   - Si `espera > objetivo(categoria)` y no existe alerta `tiempo_excedido` del episodio: emitirla, con `desde_en = triage_en + objetivo`.
   - Si la categoría es 3, 4 o 5, `espera > 2 × objetivo(categoria)` y el episodio no está escalado: escalar una categoría, añadir la fila `escalamiento` en `cambio_estado` y marcar el escalamiento en `paciente`.
2. Saturación: contar pacientes `EN_COLA` con categoría efectiva 3. Si son 5 o más y no hay alerta `saturacion` en los últimos 60 minutos, emitirla con `emitida_en = t` y la cantidad contada.

La categoría efectiva mostrada se calcula siempre con la regla anterior (categoría base, o base menos uno si el episodio está escalado), de modo que la cola no depende de cuándo se haya registrado el escalamiento. La hora de una alerta de saturación es el tiempo de referencia de la evaluación que la detecta; por eso depende del orden en que llegan los eventos y no solo de sus marcas de tiempo.

El texto del motivo de un escalamiento sigue una plantilla fija, igual a la del ejemplo de aceptación: `escalada de C{origen} a C{destino}: espera {espera} min > 2 x {objetivo} min`, con la espera al tiempo de referencia de la consulta (PAC-104 a las 11:05: `escalada de C4 a C3: espera 245 min > 2 x 120 min`). [REQUISITO CA2, formato verificado]

### 6.5 Flujo F3: consultar la cola (`GET /cola?referencia=`)

1. `referencia` es opcional; si falta se usa la mayor entre la hora de pared y `reloj_de_dominio`. Una `referencia` anterior a `reloj_de_dominio` se rechaza con HTTP 422, porque el estado guardado ya está por delante y la respuesta sería falsa. [DECISIÓN]
2. Ejecutar la evaluación temporal (6.4).
3. Para cada paciente `EN_COLA` calcular categoría efectiva, espera, `excedido` (espera mayor que el objetivo de la categoría base), exceso y motivo.
4. Ordenar por R3 y numerar las posiciones.

### 6.6 Flujo F4: asignar box (`POST /asignaciones-box`)

Entrada opcional `paciente_id`. Si no viene, se elige el primer paciente del orden de la cola cuyo estado de box sea `SIN_ASIGNAR` o `PENDIENTE_DE_BOX` y no tenga una asignación en curso. [DECISIÓN D7]

1. **Reservar** (transacción corta): comprobar que el paciente está `EN_COLA`; si no, HTTP 409. Crear o reutilizar su fila en `asignacion_box` con estado `EN_CURSO`.
2. **Llamar a camas** (fuera de la transacción): hasta 3 intentos en total, cada uno con espera máxima de 3 s y siempre con la misma clave. Cada intento queda en `intento_asignacion`.
3. **Cerrar** (transacción corta), según el resultado:
   - **Box devuelto**: `asignacion_box` pasa a `BOX_ASIGNADO`; el paciente queda `BOX_ASIGNADO` con su box; se añade la fila `box` en `cambio_estado`; HTTP 201.
   - **Reintentos agotados o error no reintentable** (sección 8.2): `PENDIENTE_DE_BOX`; el paciente queda `PENDIENTE_DE_BOX`, sigue en `EN_COLA`; se registra el cambio y, la primera vez, la alerta `pendiente_de_box`; HTTP 200 con `estado: pendiente_de_box`.
   - **El paciente dejó de estar en cola** durante la llamada: la asignación se marca `ANULADA`; no se altera su ciclo de vida.

Repetir el comando para un paciente con box asignado devuelve la asignación existente (HTTP 200), sin llamar a camas. Un paciente «pendiente de box» vuelve a ser elegible en el comando siguiente, con la misma clave.

### 6.7 Flujo F5: carga por lotes (`POST /eventos/lote` y CLI `cargar`)

Recorre las líneas en el orden del archivo y aplica F1 a cada una como transacción independiente. Una línea inválida se informa y no detiene la carga. Devuelve recibidos, aceptados, duplicados, rechazados (con sus identificadores) y alertas generadas.

### 6.8 Invariantes

1. Un `event_id` produce efectos como máximo una vez.
2. Un paciente tiene a lo sumo un episodio abierto.
3. Un episodio escala como máximo una vez; los de C1 y C2 nunca escalan.
4. Hay a lo sumo una alerta de saturación cada 60 minutos.
5. Un episodio tiene a lo sumo un box, y solo si el sistema de camas lo devolvió.
6. El reloj de dominio nunca retrocede.
7. Un paciente «pendiente de box» sigue en `EN_COLA`.

---

## 7. Contratos API e integraciones

### 7.1 Convenciones

- JSON en UTF-8. Tiempos en el formato de los eventos (`2026-12-16T11:05`). Identificadores como texto.
- Respuesta de error única: `{"error": {"codigo": "...", "mensaje": "...", "detalles": {}}}`.
- Documentación OpenAPI generada en `/docs`.

### 7.2 Servicio de urgencia (puerto 8000)

| Método y ruta | Entrada | Salida |
|---|---|---|
| `POST /eventos` | Un evento | 201 `aceptado`; 200 `duplicado`; 422 `rechazado` con `motivo_codigo` y `motivo`; 400 si no es interpretable |
| `POST /eventos/lote` | Lista de eventos | 200 con el resumen de 6.7 |
| `GET /cola` | `referencia` opcional | 200 con `referencia`, `total` y `cola` ordenada |
| `GET /alertas` | Filtros `tipo`, `paciente_id`, `desde`, `hasta`, `limit` | 200 con la lista de alertas |
| `GET /pacientes/{paciente_id}` | `referencia` opcional | 200 con el estado del episodio, categoría efectiva, estado del box y resumen de intentos; 404 si no existe |
| `GET /registro` | Filtros `paciente_id`, `tipo`, `desde`, `hasta`, `limit`, `cursor` | 200 con la lista de cambios de estado |
| `POST /asignaciones-box` | `paciente_id` opcional | 201 `asignado`; 200 `pendiente_de_box` o asignación ya existente; 409 si no hay paciente elegible o el indicado no está en cola; 422 si hay una asignación en curso para ese paciente |
| `GET /metricas` | — | 200 con los contadores de 7.3 |
| `GET /salud` | — | 200 con `estado`, versión de esquema y resultado del último contacto con camas |

Campos de cada elemento de `GET /cola`; `paciente_id`, `categoria_efectiva`, `escalada` y `motivo` usan el mismo nombre que en `ejemplos_aceptacion.json`, para compararlos directamente: `posicion`, `paciente_id`, `categoria`, `categoria_efectiva`, `escalada`, `motivo`, `triage_en`, `espera_min`, `tiempo_objetivo_min`, `excedido`, `exceso_min`, `estado_box`, `box`.

Ejemplo de respuesta de `GET /cola?referencia=2026-12-16T11:05` (dos de los 26 elementos; en la cola completa PAC-103 ocupa la posición 6 y PAC-104 la 9, mientras que CA1 compara el orden relativo solo entre los cuatro pacientes PAC-101 a PAC-104):

```json
{
  "referencia": "2026-12-16T11:05",
  "total": 26,
  "cola": [
    {"posicion": 6, "paciente_id": "PAC-103", "categoria": 2, "categoria_efectiva": 2, "escalada": false,
     "motivo": null, "triage_en": "2026-12-16T10:20", "espera_min": 45, "tiempo_objetivo_min": 10,
     "excedido": true, "exceso_min": 35, "estado_box": "SIN_ASIGNAR", "box": null},
    {"posicion": 9, "paciente_id": "PAC-104", "categoria": 4, "categoria_efectiva": 3, "escalada": true,
     "motivo": "escalada de C4 a C3: espera 245 min > 2 x 120 min", "triage_en": "2026-12-16T07:00",
     "espera_min": 245, "tiempo_objetivo_min": 120, "excedido": true, "exceso_min": 125,
     "estado_box": "SIN_ASIGNAR", "box": null}
  ]
}
```

Ejemplo de rechazo (CA4, `POST /eventos` con EV-9001):

```json
{"resultado": "rechazado", "event_id": "EV-9001", "paciente_id": "PAC-240",
 "motivo_codigo": "paciente_desconocido", "motivo": "alta recibida para un paciente sin llegada previa"}
```

Ejemplo de `POST /asignaciones-box` con el sistema de camas sin responder:

```json
{"estado": "pendiente_de_box", "paciente_id": "PAC-201", "clave": "box:PAC-201:EV-0005",
 "box": null, "intentos": 3, "ultimo_error": "timeout"}
```

### 7.3 Métricas (`GET /metricas`) [REQUISITO «Métricas de reintentos y de tiempos excedidos»]

| Grupo | Contadores |
|---|---|
| `eventos` | `recibidos`, `aceptados`, `duplicados_ignorados`, `rechazados` |
| `cola` | `total`, `por_categoria_efectiva`, `excedidos`, `escalados`, `pendientes_de_box` |
| `asignaciones` | `comandos`, `asignadas`, `pendientes`, `intentos`, `reintentos` (intentos menos comandos), `timeouts`, `errores_503`, `otros_errores`, `latencia_media_ms`, `latencia_maxima_ms` |
| `alertas` | `por_tipo` |

Todos se calculan desde las tablas; no hay contadores en memoria, así que sobreviven a reinicios.

### 7.4 Integración con el sistema de triage

El sistema de triage envía eventos con `POST /eventos`, uno por uno y en cualquier orden. Se admite la reentrega (un evento puede llegar dos veces) y la carga del archivo con la CLI. No se exige orden entre pacientes.

### 7.5 Integración con el sistema de camas

**Contrato del sistema de camas** [REQUISITO, `sistema_camas_simulado.md`]:

- `POST /asignar` con `{"paciente_id": "...", "clave": "..."}`; devuelve `{"paciente_id": "...", "box": "..."}`. Tarda entre 0 y 6 segundos y responde HTTP 503 una de cada cinco veces. Con una clave ya vista devuelve el mismo box.
- `GET /estado` lista las asignaciones hechas.

**Comportamiento del conector** [REQUISITO R5; clasificación de errores: DECISIÓN]:

1. Un intento espera como máximo 3 s.
2. Se reintenta hasta 2 veces (3 intentos en total; 9 s como máximo por comando) ante timeout, error de conexión o respuesta HTTP 5xx.
3. No se reintenta ante HTTP 4xx ni ante una respuesta exitosa sin `box`; el paciente queda «pendiente de box» con ese motivo.
4. Todos los intentos usan la misma clave (D8).
5. Si para una clave ya conocida camas devuelve un box distinto del registrado, se conserva el original y se emite `inconsistencia_camas`.

**Opciones propias del simulador**: semilla y modo rápido (esperas divididas por 10), como recomienda el contrato [REQUISITO, recomendado], más un endpoint de control solo para pruebas [DECISIÓN], `POST /control`, que fija cuántas llamadas siguientes a `/asignar` fallan con 503 o con qué retardo responden. Así CA5 y CA6 se prueban de forma determinista además de con la semilla.

---

## 8. Manejo de errores, concurrencia y resiliencia

### 8.1 Errores de entrada

| Caso | Tratamiento |
|---|---|
| Cuerpo no interpretable o sin identificadores | HTTP 400; no entra al registro. |
| Evento inválido u fuera de orden | HTTP 422 con `motivo_codigo` y `motivo`; queda en `evento_recibido` como `rechazado`. [REQUISITO R1, CA4] |
| Evento repetido idéntico | HTTP 200 `duplicado`; sin efectos. [REQUISITO CA3] |
| `referencia` anterior al estado guardado | HTTP 422 `referencia_pasada`. |
| Recurso inexistente | HTTP 404. |
| Error interno | HTTP 500 con código `error_interno`; se registra el identificador de la petición. |

### 8.2 Errores del sistema de camas

| Situación | Por intento | Al agotar los intentos |
|---|---|---|
| Timeout o error de conexión | Reintentar | `PENDIENTE_DE_BOX`, alerta, sigue en cola. [REQUISITO R6, CA6] |
| HTTP 503 u otro 5xx | Reintentar | Igual al caso anterior. [REQUISITO CA5 cuando funciona al tercer intento] |
| HTTP 4xx | No reintentar | `PENDIENTE_DE_BOX` con `ultimo_error` específico. |
| Respuesta exitosa sin `box` | No reintentar | `PENDIENTE_DE_BOX` con `respuesta_invalida`. |
| Box distinto para la misma clave | — | Se conserva el box original; alerta `inconsistencia_camas`. |

### 8.3 Concurrencia

- **Una sola instancia del servicio** por servicio de urgencia [SUPUESTO S1]. La concurrencia real viene de varias peticiones HTTP a la vez, que FastAPI atiende en hilos.
- **Transacciones cortas de lectura-modificación-escritura** (`BEGIN IMMEDIATE`) para cada caso de uso de escritura. SQLite serializa a los escritores; la lectura simultánea no se bloquea por el modo WAL; se fija un tiempo de espera de 5 s para obtener el bloqueo.
- **Ninguna llamada a camas dentro de una transacción.** La asignación usa las tres fases de 6.6.
- **Protección doble contra duplicados**: la comprobación en código y el índice único de `event_id`. Si dos copias del mismo evento llegan a la vez, una se acepta y la otra resulta `duplicado`.
- **Asignaciones simultáneas**: dos comandos a la vez eligen pacientes distintos porque la reserva marca al primero como en curso antes de llamar a camas. Un comando para un paciente con asignación en curso recibe HTTP 422.
- **Reinicio entre la reserva y el cierre de una asignación**: si el proceso se interrumpe, la fila queda `EN_CURSO`. Una reserva con más de 30 s (hora de pared) se considera abandonada y el paciente vuelve a ser elegible; reintentar es seguro porque la clave es la misma. [DECISIÓN]

### 8.4 Resiliencia ante una caída del sistema de camas

- La ingesta, la cola, los escalamientos y las alertas no dependen de camas. Durante una caída no se pierde ningún evento.
- Cada comando de asignación fallido cuesta como máximo 9 s y deja al paciente «pendiente de box» con una alerta. No hay reintentos en bucle ni acumulación de trabajo en cola.
- Al recuperarse camas, el comando siguiente asigna a los pacientes pendientes por orden de prioridad. La clave de idempotencia evita un segundo box si camas ya había procesado una petición cuya respuesta se perdió.

**Escenario de la defensa: camas caído dos horas en un turno de noche.** Los eventos siguen entrando y la cola sigue ordenándose; cada vez que el jefe de turno pide un box, la petición tarda como máximo 9 s y el paciente queda «pendiente de box», con una sola alerta por paciente. Al volver camas, las asignaciones pendientes se resuelven con los comandos siguientes, sin boxes duplicados. Lo que se pierde es tiempo de asignación, no información. El costo asumido es que cada intento fallido gasta 9 s; la mitigación posible queda en P3.

**Probabilidad de quedar pendiente con camas operativo.** Si la latencia se distribuye de forma uniforme entre 0 y 6 s, la mitad de los intentos supera los 3 s de espera. Combinado con la falla de una de cada cinco veces (suponiendo independencia [SUPUESTO]), un intento tiene un 40 % de éxito y un comando completo termina en «pendiente de box» el 21,6 % de las veces. «Pendiente de box» es, por tanto, un estado frecuente y normal, no una excepción.

### 8.5 Trazabilidad operativa

- Logs en JSON por salida estándar: componente, operación, `event_id`, `paciente_id`, `clave`, resultado y duración.
- Cada cambio de estado guarda `causa_tipo` y `causa_id` (el evento o el comando que lo originó).
- Cada intento hacia camas queda en `intento_asignacion`.

---

## 9. Estrategia de pruebas

| Nivel | Qué prueba | Cómo |
|---|---|---|
| Unitarias de dominio | Transiciones válidas e inválidas, R2, orden R3 con empates, R4 una sola vez, R7 y su ventana, plantilla del motivo | `pytest` con objetos en memoria; sin base de datos ni red |
| De persistencia e integración | Contrato HTTP, transacciones, índices únicos, migraciones | `TestClient` con SQLite en un archivo temporal |
| Del conector | Timeout, número de intentos, misma clave en todos, errores no reintentables | `httpx` con un transporte que responde según un guion |
| Del simulador | Contrato, semilla, modo rápido, «una clave, un box» | `TestClient` del simulador |
| De extremo a extremo | CA1 a CA6 y la caída de camas | Servicio y simulador en el mismo proceso, semilla fija y modo rápido |

**Criterios de aceptación**:

| Criterio | Nivel | Montaje |
|---|---|---|
| CA1, CA2 | Extremo a extremo | Cargar los eventos hasta las 11:05; comparar la cola filtrada a PAC-101 a PAC-104 con `ejemplos_aceptacion.json`. |
| CA3 | Unitaria y de integración | Enviar un evento dos veces; comparar cola, pacientes, registro, alertas y asignaciones con el envío único. |
| CA4 | Unitaria y de integración | Enviar `alta`, `triage` y `inicio_atencion` antes del triage; comprobar el rechazo y su motivo. |
| CA5 | Del conector y extremo a extremo | Dos fallos forzados y luego éxito; un solo box en el servicio y en `GET /estado` del simulador, 3 intentos, misma clave. |
| CA6 | Del conector y extremo a extremo | Retardo forzado mayor que el timeout; 3 intentos, «pendiente de box», alerta, paciente en cola. |

**Día completo** (integración): cargar hasta las 12:00 y comprobar 161 recibidos, 5 duplicados, los 4 rechazados y la cola de 25; cargar todo el archivo y comprobar las 11 alertas de saturación con sus horas.

**Eventos desordenados** [REQUISITO «Suma si»]:

- Permutar de forma determinista los eventos de distintos pacientes, respetando el orden interno de cada paciente (tres semillas): la cola final, el estado de cada paciente y los rechazos son idénticos. Las alertas de saturación no se comparan en esta prueba, porque su hora depende del orden de llegada.
- Invertir el orden dentro del ciclo de vida de un paciente: los eventos incompatibles se rechazan y el estado final es coherente.
- Reenviar eventos ya procesados en posiciones distintas: sin cambios.

**Cifras de referencia**: las pruebas del día completo usan los valores publicados en `ejemplos_aceptacion.json`; las demás cifras de 6.1 se recalculan con el script de verificación y se fijan como valores esperados.

**Tiempos de ejecución**: el simulador corre en modo rápido y las pruebas del conector ajustan `CAMAS_TIMEOUT_SEG` a un valor pequeño, para que la suite completa dure segundos.

---

## 10. Estructura propuesta del proyecto

```text
.
├── architecture.md
├── README.md                  # modelo de estados, decisiones, uso de IA, cómo ejecutar
├── pyproject.toml             # dependencias y configuración de pytest y ruff
├── .env.example
├── tiempos_objetivo.json      # {1: 0, 2: 10, 3: 60, 4: 120, 5: 240} minutos
├── data/
│   └── eventos.jsonl          # copia del dataset recibido
├── src/
│   ├── urgencia/
│   │   ├── __main__.py        # python -m urgencia <comando>
│   │   ├── cli.py             # comandos: servir, cargar, cola
│   │   ├── config.py
│   │   ├── api/
│   │   │   ├── app.py
│   │   │   ├── errores.py
│   │   │   ├── esquemas.py
│   │   │   └── rutas/         # eventos, cola, alertas, pacientes, asignaciones, metricas
│   │   ├── aplicacion/        # casos de uso: procesar_evento, cargar_eventos, consultar_cola, asignar_box
│   │   ├── dominio/
│   │   │   ├── modelos.py
│   │   │   ├── estados.py     # máquina de estados y motivos de rechazo
│   │   │   ├── reglas.py      # R2, R3, R4, R7
│   │   │   ├── evaluacion.py  # evaluación temporal
│   │   │   └── puertos.py
│   │   └── infraestructura/
│   │       ├── persistencia/  # bd.py, repositorio.py, migraciones/001_inicial.sql
│   │       ├── camas/         # conector_http.py
│   │       └── registro.py
│   └── simulador_camas/
│       ├── __main__.py
│       ├── app.py             # /asignar, /estado, /control
│       └── servicio.py
├── tests/
│   ├── unitarios/
│   ├── integracion/
│   ├── conector/
│   ├── simulador/
│   ├── extremo_a_extremo/     # pruebas de CA1 a CA6
│   └── datos/                 # dataset y prefijos por corte
└── scripts/
    └── verificar_ejemplos.py  # recalcula las cifras de 6.1 desde el dataset
```

---

## 11. Diagrama de arquitectura

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "14px", "lineColor": "#94A3B8"}, "flowchart": {"padding": 32, "nodeSpacing": 80, "rankSpacing": 80, "curve": "basis"}}}%%
flowchart LR
    TRI["Sistema de triage<br>envía los eventos"]
    JEFE["Jefe de turno"]

    subgraph SVC["Servicio de urgencia · un proceso"]
        API["API REST<br>FastAPI"]
        CASOS["Casos de uso y motor de dominio<br>Python puro, sin E/S"]
        CON["Conector de camas<br>httpx"]
        CLI["CLI de carga<br>eventos.jsonl"]
        API --> CASOS
        CLI --> CASOS
        CASOS -->|"asigna con clave"| CON
    end

    BD[("SQLite<br>registro, estado, cambios, alertas")]

    subgraph CAMAS["Sistema de camas · simulado"]
        SIM["Simulador<br>POST /asignar · GET /estado"]
    end

    TRI -->|"POST /eventos"| API
    JEFE -->|"GET /cola"| API
    JEFE -->|"pide box"| API
    CASOS -->|"lee y escribe"| BD
    CON -->|"3 s · 2 reintentos"| SIM

    classDef nucleo fill:#EFF6FF,stroke:#3B82F6,stroke-width:2px,color:#1E293B
    classDef externo fill:#FFF7ED,stroke:#F59E0B,stroke-width:2px,color:#1E293B
    classDef datos fill:#F5F3FF,stroke:#8B5CF6,stroke-width:2px,color:#1E293B
    class API,CASOS,CON,CLI nucleo
    class TRI,JEFE,SIM externo
    class BD datos
    style SVC fill:#F8FAFC,stroke:#CBD5E1,stroke-width:1px
    style CAMAS fill:#FFFBF5,stroke:#FDE1B0,stroke-width:1px
```

Lectura del diagrama: los eventos entran por la API o por la CLI y llegan al mismo motor; solo el camino de asignación de box toca el sistema de camas, y lo hace fuera de las transacciones sobre SQLite.

---

## 12. Riesgos, supuestos y decisiones pendientes

### 12.1 Riesgos

| ID | Riesgo | Efecto | Mitigación |
|---|---|---|---|
| R-1 | Falta `tiempos_objetivo.json` entre los archivos recibidos | Valores distintos a los de R2 cambiarían colas y escalamientos | Se usan los valores de R2, verificados contra los ejemplos; el archivo se reemplaza sin cambiar código. |
| R-2 | El enunciado no dice quién dispara la asignación de box | El evaluador podría esperar una asignación automática | D7 la declara como comando explícito y la justifica; el caso de uso es reutilizable si se decide automatizar (P1). |
| R-3 | Dos lecturas posibles de «C3 esperando» en R7 (categoría base o efectiva) y de «una por hora» (ventana móvil o hora calendario) | Alertas distintas a las esperadas | Resuelto con los datos: categoría efectiva y ventana móvil reproducen las 11 alertas; las otras combinaciones no. |
| R-4 | La latencia real del simulador (hasta 6 s) haría las pruebas lentas | Suite lenta o intermitente | Modo rápido, inyección de fallos y timeout configurable en pruebas. |
| R-5 | SQLite permite un solo escritor a la vez | Esperas si hubiera muchas escrituras simultáneas | Volumen de cientos de eventos al día y transacciones cortas; sin llamadas externas dentro de transacciones. |
| R-6 | Evaluación perezosa (D6): sin eventos ni consultas no se emiten alertas | Una alerta tardía hasta la próxima actividad | Aceptado para el challenge; opción de mejora en P2. |
| R-7 | El bloque `dia_completo` mezcla el corte de las 12:00 con alertas de todo el día | Pruebas mal planteadas | Documentado en 6.1; las pruebas separan ambos alcances. |
| R-8 | Sin autenticación (fuera de alcance) | El servicio no debe exponerse fuera del entorno de pruebas | Se declara en el README. |
| R-9 | Fechas sin zona horaria | Interpretaciones distintas si el entorno usa otra hora | Se tratan como hora local del servicio, igual que los ejemplos (S2). |

### 12.2 Supuestos

| ID | Supuesto |
|---|---|
| S1 | Se ejecuta una sola instancia del servicio por servicio de urgencia. |
| S2 | `fecha_hora` es la hora local del servicio, con precisión de minutos y sin zona horaria. |
| S3 | `paciente_id` identifica a una persona; un episodio va de la `llegada` al alta o la hospitalización. |
| S4 | El sistema de triage envía los eventos uno a uno, en cualquier orden entre pacientes, y puede reenviarlos. |
| S5 | El sistema de camas es el único que decide qué box se asigna; el servicio nunca inventa boxes. |
| S6 | El volumen es de cientos de eventos y decenas de asignaciones por día. |
| S7 | La latencia y la falla del simulador son sorteos independientes. |
| S8 | En el repositorio existe un archivo `.env` con la variable `DATABASE_URL`, cuyo valor no se abrió. El servicio usa `URGENCIA_BD` y no depende de esa variable ni de un motor de bases de datos externo. |

### 12.3 Decisiones pendientes

| ID | Pendiente | Impacto | Quién o qué lo resuelve |
|---|---|---|---|
| P1 | ¿La asignación de box se dispara también de forma automática, por ejemplo al liberarse un box? | Cambiaría el volumen de llamadas a camas | El equipo del challenge; no afecta al motor ni al conector. |
| P2 | ¿Se añade un temporizador que ejecute la evaluación temporal cada minuto? | Alertas puntuales sin consultas | El equipo del challenge; la función de evaluación ya existe y se puede programar sin cambios de diseño. |
| P3 | ¿Se añade un *circuit breaker* o un reintento automático para pacientes «pendiente de box» tras una caída larga? | Menos tiempo desperdiciado durante una caída; riesgo para CA5 si el umbral se elige mal | El equipo del challenge; se decide después de medir con las métricas de reintentos. |
| P4 | ¿Se usará en el Build Day un simulador distinto del nuestro? | Las pruebas de inyección de fallos no aplicarían | El equipo del challenge; las pruebas con semilla funcionan con cualquier simulador que cumpla el contrato. |
| P5 | ¿La defensa espera un formato de métricas concreto (por ejemplo, Prometheus)? | Solo la salida de `GET /metricas` | El equipo del challenge. |
