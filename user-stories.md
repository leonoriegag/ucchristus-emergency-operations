# Backlog refinado — Problema 5: Urgencia

**Versión:** 2.0  
**Base:** backlog entregado por Z.ai y ajustes de refinamiento para ejecutar el flujo LIDR Specboot.  
**Objetivo:** convertir el problema en unidades implementables y verificables, manteniendo trazabilidad con requisitos e historias originales.

---

## 1. Criterios de refinamiento

1. Se conserva la intención funcional y la trazabilidad del backlog base.
2. Cada HU debe poder completarse mediante una iteración LIDR: Enrich → Apply → Verify → Code Auditing → Archive → Commit.
3. Cada HU incluye sus propias pruebas automatizadas. La suite consolidada de aceptación no reemplaza las pruebas incrementales.
4. Las funcionalidades P1 no pueden bloquear ni convertirse en dependencias obligatorias de funcionalidades P0.
5. Las decisiones no expresadas en el challenge se identifican como decisiones de diseño o supuestos y deben validarse durante Enrich.
6. Antes de implementar un simulador de camas nuevo, se debe inspeccionar el material original del challenge y reutilizar el simulador o contrato provisto si existe.
7. Las decisiones clínicas y de priorización deben ser deterministas y derivadas de las reglas explícitas del challenge. No se delegan a un LLM.

## 2. Convenciones

- **P0:** indispensable para demostrar el flujo principal y cumplir criterios de aceptación.
- **P1:** valor adicional; se implementa después de cerrar P0 y nunca bloquea P0.
- **P2:** fuera del alcance inicial, salvo que el challenge lo exija explícitamente.
- **HU:** historia de usuario implementable en una iteración LIDR.
- **RT:** enabler técnico; también debe tener alcance acotado, criterios de aceptación y pruebas.

Los identificadores originales se conservan cuando es posible. Los nuevos identificadores complementan el backlog para cubrir capacidades transversales que estaban implícitas o ausentes.

---

# 3. Enablers técnicos

## RT-01 — Esqueleto y configuración del proyecto
**Prioridad:** P0

Preparar la estructura mínima del proyecto, configuración, dependencias y comandos de ejecución de acuerdo con los estándares LIDR y las decisiones de arquitectura aprobadas.

**Criterios de aceptación**
- La estructura del repositorio sigue la arquitectura aprobada y los estándares LIDR aplicables.
- Las dependencias y versiones están declaradas y pueden instalarse en un entorno limpio.
- La aplicación puede arrancar mediante el comando documentado.
- La configuración sensible se obtiene desde variables de entorno; no hay secretos versionados.
- Existe una prueba mínima de arranque o smoke test.

**Dependencias:** ninguna.

## RT-02 — Persistencia SQLite y migraciones
**Prioridad:** P0

Implementar la infraestructura inicial de persistencia y migraciones para las entidades necesarias, sin introducir tablas o campos no justificados.

**Criterios de aceptación**
- La base de datos se crea desde cero mediante el mecanismo de migraciones adoptado.
- Las restricciones de unicidad e integridad referencial están implementadas donde corresponda.
- Las transacciones pueden confirmarse o revertirse de forma verificable.
- La configuración WAL, si se mantiene como decisión de arquitectura, está habilitada y probada.
- Existen pruebas de creación de esquema, restricciones y rollback.

**Dependencias:** RT-01.

## RT-03 — Puertos, adaptadores y dobles de prueba
**Prioridad:** P0

Definir los contratos de las dependencias externas y proporcionar dobles de prueba para que el dominio y los casos de uso puedan probarse sin servicios reales.

**Criterios de aceptación**
- El dominio no depende de FastAPI, SQLite ni del cliente HTTP concreto.
- El contrato del sistema de camas está definido a partir de la interfaz realmente disponible.
- Los dobles permiten simular éxito, latencia, timeout, errores HTTP y respuestas tardías.
- Existen pruebas que demuestran que los casos de uso pueden ejecutarse con adaptadores sustitutos.

**Dependencias:** RT-01.

## RT-04 — Dominio puro y máquina de estados
**Prioridad:** P0

Implementar las entidades, estados, transiciones y reglas de dominio explícitas del challenge, separadas de la infraestructura.

**Criterios de aceptación**
- Las transiciones válidas e inválidas están expresadas de forma determinista.
- Las reglas no dependen de llamadas de red, base de datos ni reloj global.
- Los rechazos de transición tienen códigos de motivo estables.
- Se prueban transiciones válidas, inválidas y límites de estado.
- No se duplica la implementación de estas reglas en las historias de ingesta.

**Dependencias:** RT-01.

## RT-06 — Abstracción de relojes y evaluación temporal
**Prioridad:** P0

Separar explícitamente los tiempos utilizados por el sistema y permitir pruebas temporales deterministas.

**Conceptos**
- `reloj_de_dominio`: referencia temporal derivada del procesamiento ordenado de eventos, útil para validar consistencia temporal y reproducir escenarios.
- `ahora_operativo`: hora actual del servicio, utilizada para vencimientos, alertas, escalamiento, intervalos de saturación y programación de reintentos.
- `reloj_de_prueba`: reloj controlable/falso que permite avanzar el tiempo en pruebas sin esperar tiempo real.

**Criterios de aceptación**
- Los vencimientos y reintentos pueden avanzar aunque no ingresen nuevos eventos.
- La evaluación temporal no depende de que llegue otro evento para ejecutarse.
- Los casos de uso reciben el reloj mediante una abstracción inyectable.
- Las pruebas avanzan el reloj de forma controlada y reproducible.
- Se documenta qué reglas usan tiempo de evento y cuáles usan tiempo operativo.

**Dependencias:** RT-01, RT-04.

## RT-05 — Logs estructurados y métricas técnicas
**Prioridad:** P1

Agregar observabilidad técnica sin convertirla en requisito para que los flujos P0 funcionen.

**Criterios de aceptación**
- Los logs estructurados incluyen identificadores de correlación cuando existan.
- Se registran errores de integración y resultados de operaciones relevantes.
- La ausencia del módulo de métricas no impide procesar eventos, calcular la cola ni asignar boxes.
- Existen pruebas básicas de emisión de logs o métricas.

**Dependencias:** RT-01. No debe bloquear ninguna HU P0.

## RT-07 — README y empaquetado
**Prioridad:** P1

Documentar instalación, configuración, ejecución, pruebas, arquitectura, decisiones y limitaciones.

**Criterios de aceptación**
- Una persona técnica puede instalar y ejecutar el proyecto siguiendo el README.
- Se explican las decisiones de diseño y los supuestos.
- Se documenta el uso de IA en el desarrollo, según las instrucciones del challenge.
- El artefacto de entrega cumple el límite y formato exigidos.

**Dependencias:** RT-01. No debe bloquear las HU P0.

## RT-08 — Script de verificación de cifras del dataset
**Prioridad:** P1

Proporcionar una herramienta reproducible para contrastar los resultados de procesamiento con las cifras de referencia del challenge.

**Criterios de aceptación**
- El script informa cantidades procesadas, aceptadas, duplicadas y rechazadas.
- Las cifras se calculan desde los datos y resultados reales; no están hardcodeadas como resultados.
- El script distingue discrepancias de errores de ejecución.
- Su ausencia no bloquea la funcionalidad P0.

**Dependencias:** HU-01-04. No debe bloquear ninguna HU P0.

---

# 4. Historias de usuario

## E-01 — Ingesta fiable

### HU-01-03 — Registrar todos los eventos recibidos
**Prioridad:** P0  
**Trazabilidad:** HU-01 original, R1, CA4.

Como sistema, quiero registrar cada evento recibido, incluso si posteriormente es rechazado, para mantener trazabilidad y auditoría.

**Criterios de aceptación**
- Cada recepción queda registrada de forma append-only con `event_id`, fecha de recepción, hash/contenido necesario, resultado y motivo de rechazo cuando aplique.
- Un evento rechazado no desaparece por el rollback del procesamiento de dominio.
- La recepción y el procesamiento de dominio tienen límites transaccionales explícitos: el registro de recepción debe persistir aunque falle o se rechace la transición.
- Los eventos repetidos quedan identificables sin sobrescribir el registro original.
- Se prueban eventos aceptados, rechazados, payload ilegible y fallos durante el procesamiento.

**Dependencias:** RT-02, RT-03.

### HU-01-02 — Validar eventos y rechazar transiciones inválidas
**Prioridad:** P0  
**Trazabilidad:** HU-01 original, R1, CA4.

Como sistema, quiero validar el formato y la transición solicitada antes de modificar el estado de un episodio, para impedir estados inválidos y explicar los rechazos.

**Criterios de aceptación**
- Se validan los campos obligatorios y tipos del payload.
- Se aplican las transiciones permitidas por la máquina de estados definida en RT-04.
- Los rechazos entregan un `motivo_codigo` estable, incluyendo al menos los casos identificados en el backlog base: `paciente_desconocido`, `transicion_invalida`, `llegada_repetida`, `tiempo_no_monotonico` y `payload_invalido`, siempre que correspondan al contrato original.
- Un cuerpo ilegible se distingue de un evento estructuralmente válido pero semánticamente rechazado.
- Un rechazo no modifica el estado del episodio.
- Se prueban todos los códigos de rechazo y la persistencia de auditoría.

**Dependencias:** RT-02, RT-03, RT-04, HU-01-03.

### HU-01-01 — Procesar eventos válidos y actualizar episodios
**Prioridad:** P0  
**Trazabilidad:** HU-01 original, R1, CA4.

Como sistema, quiero procesar cada evento válido de forma transaccional para actualizar el episodio correspondiente y mantener el estado consistente.

**Criterios de aceptación**
- Un evento válido actualiza el episodio de acuerdo con la máquina de estados.
- La actualización de estado y los registros de dominio asociados se confirman en una transacción coherente.
- Si falla la transacción, no queda una actualización parcial del episodio.
- El procesamiento respeta la semántica de tiempo de evento definida; no confunde el último timestamp de evento con la hora operativa actual.
- El reingreso de un paciente después del cierre crea o recupera un episodio según la regla explícita del challenge y la decisión documentada.
- Se prueban procesamiento válido, rollback, reingreso y eventos con timestamps límite.

**Dependencias:** RT-02, RT-03, RT-04, HU-01-02, HU-01-03.

### HU-06 — Detectar duplicados e inconsistencias de eventos
**Prioridad:** P0  
**Trazabilidad:** CA3; complementa HU-01.

Como sistema, quiero detectar eventos repetidos para evitar que una retransmisión produzca efectos duplicados.

**Criterios de aceptación**
- Un `event_id` ya recibido con contenido equivalente se clasifica como duplicado y no produce efectos adicionales.
- Un `event_id` ya recibido con contenido diferente se clasifica como duplicado inconsistente y se rechaza según el contrato definido.
- La restricción de unicidad de base de datos protege ante recepciones simultáneas.
- Si dos transacciones compiten por insertar el mismo `event_id`, el conflicto de integridad se captura y se vuelve a consultar el registro existente para clasificar el resultado; no se devuelve un error interno genérico.
- Los duplicados no repiten transiciones, alertas ni asignaciones.
- Se prueban duplicados secuenciales, contenido distinto y concurrencia.

**Dependencias:** HU-01-03, HU-01-01, RT-02.

### HU-01-04 — Cargar eventos por lote y desde CLI
**Prioridad:** P0  
**Trazabilidad:** HU-01 original; requisitos de ejecución del challenge.

Como operador, quiero cargar un archivo de eventos por lote para reproducir el escenario completo y revisar el resultado del procesamiento.

**Criterios de aceptación**
- Se soporta el mecanismo de carga exigido por el challenge (CLI y/o endpoint de lote, según se confirme contra el enunciado).
- Cada evento se procesa de forma independiente, conservando el orden del archivo cuando el escenario lo requiera.
- Un evento fallido no impide registrar el resultado de los siguientes eventos, salvo que el contrato original indique lo contrario.
- Se entrega un resumen calculado de recibidos, aceptados, duplicados y rechazados.
- Las cifras de referencia del dataset se usan como validación, no como valores hardcodeados.
- Se prueban archivo válido, archivo vacío, evento inválido intermedio y repetición del lote.

**Dependencias:** HU-01-01, HU-01-02, HU-01-03, HU-06. RT-08 es complementario y no bloquea esta HU.

---

## E-02 — Cola priorizada

### HU-02 — Consultar la cola priorizada
**Prioridad:** P0  
**Trazabilidad:** HU-02 original, R3, CA1, CA2.

Como supervisor, quiero consultar la cola ordenada por prioridad efectiva y tiempo de espera para identificar a quién corresponde atender a continuación.

**Criterios de aceptación**
- Solo se incluyen episodios que se encuentren en el estado de espera definido por el challenge.
- Se aplica el orden de prioridad especificado: menor categoría efectiva, mayor espera y desempate determinista por `paciente_id`, si esa es la regla confirmada del enunciado.
- Los cambios de categoría efectiva se explican con el motivo correspondiente.
- La consulta permite una referencia temporal explícita para escenarios reproducibles.
- La operación de consulta es estrictamente de solo lectura: no crea alertas, no escala pacientes ni modifica estados.
- Se prueban empates, cambios de prioridad, pacientes fuera de cola y consultas repetidas sin efectos secundarios.

**Dependencias:** HU-01-01, RT-04.

---

## E-03 — Tiempos objetivo, alertas y escalamiento

### HU-03 — Detectar tiempos excedidos y escalar episodios
**Prioridad:** P0  
**Trazabilidad:** HU-03 original, R2, R4, CA2.

Como sistema, quiero detectar esperas que exceden los tiempos objetivo y escalar los episodios cuando corresponda, aunque no ingresen nuevos eventos.

**Criterios de aceptación**
- Los tiempos objetivo por categoría se configuran a partir de los valores confirmados en el challenge.
- Se genera una alerta `tiempo_excedido` cuando la espera supera estrictamente el objetivo aplicable.
- Se escala una sola vez por episodio cuando supera el umbral de escalamiento establecido (por ejemplo, dos veces el objetivo, si así lo confirma el enunciado).
- Se respetan las excepciones de categorías que no escalan, si están explícitas en las reglas originales.
- El cálculo distingue categoría base y categoría efectiva de acuerdo con la regla definida por el challenge.
- La evaluación se ejecuta mediante un proceso temporal periódico o mecanismo equivalente; no depende de un GET ni de la llegada de un nuevo evento.
- Usa `ahora_operativo` para medir vencimientos, no el último timestamp de evento procesado.
- Las alertas y escalamientos son idempotentes: una misma condición no genera registros duplicados en cada ciclo.
- Se prueban límites exactos, vencimiento sin nuevos eventos, escalamiento único, reinicio del servicio y reloj simulado.

**Dependencias:** RT-04, RT-06, RT-02, HU-01-01.

### HU-04 — Detectar saturación de categoría C3
**Prioridad:** P0  
**Trazabilidad:** HU-04 original, R7.

Como sistema, quiero detectar saturación de pacientes de categoría efectiva C3 para alertar al supervisor cuando la cola alcance el umbral definido.

**Criterios de aceptación**
- Se genera alerta cuando la cantidad de episodios C3 en cola alcanza o supera el umbral confirmado.
- La frecuencia de alertas respeta la ventana de enfriamiento definida en el challenge.
- La ventana temporal se calcula usando el reloj operativo inyectable.
- La evaluación ocurre aunque no se reciban nuevos eventos.
- La alerta es idempotente dentro de la ventana correspondiente.
- Se prueban umbral exacto, entrada/salida de pacientes de la categoría, enfriamiento y avance temporal sin eventos.

**Dependencias:** HU-02, RT-06, RT-02.

### HU-09 — Ejecutar evaluaciones temporales de forma autónoma
**Prioridad:** P0  
**Trazabilidad:** derivada de R2, R4 y R7; necesaria para cumplir HU-03 y HU-04 sin depender de tráfico entrante.

Como sistema, quiero ejecutar periódicamente las evaluaciones temporales para detectar vencimientos, escalamiento y saturación sin requerir una consulta o un nuevo evento.

**Criterios de aceptación**
- Existe un mecanismo de ejecución periódica dentro del alcance de despliegue aprobado (por ejemplo, tarea de fondo del proceso o comando/worker explícito).
- El mecanismo invoca las evaluaciones temporales de HU-03 y HU-04 con el reloj operativo actual.
- Un error en una evaluación no impide que las siguientes ejecuciones vuelvan a intentarlo.
- No se generan efectos secundarios en endpoints GET.
- El comportamiento ante reinicio está definido: al volver a iniciar, el sistema puede reevaluar condiciones vencidas sin duplicar alertas ni escalamientos.
- Se puede ejecutar una evaluación bajo demanda en pruebas, sin esperar intervalos reales.
- Se prueban ejecución periódica, ausencia de eventos, reinicio, error recuperable e idempotencia.

**Dependencias:** RT-06, HU-03, HU-04.

---

## E-04 — Sistema de camas simulado

### HU-07 — Integrar o preparar el simulador de camas
**Prioridad:** P0 si el challenge exige entregar el simulador; en caso contrario, usar el simulador provisto y mantener esta HU como adaptación de pruebas.  
**Trazabilidad:** contrato del sistema de camas; soporte de R5 y R6.

Como sistema, quiero interactuar con el simulador de camas mediante su contrato real para probar asignaciones, latencia y fallos de manera reproducible.

**Precondición obligatoria**
- Inspeccionar los archivos y recursos originales del challenge para identificar si ya existe un simulador, su contrato, su estado y sus garantías.
- No crear un simulador alternativo ni modificar el contrato oficial sin justificarlo y documentarlo.

**Criterios de aceptación**
- Se documentan endpoints, payloads, respuestas, errores, latencia y garantías de idempotencia del simulador existente.
- Si no existe simulador utilizable, se implementa uno compatible con el contrato descrito por el challenge.
- Se pueden provocar respuestas exitosas, fallos transitorios, latencias y respuestas tardías de forma determinista.
- La semántica de `idempotency_key` se prueba: una misma clave no puede producir asignaciones externas duplicadas si el contrato ofrece esa garantía.
- Se determina y prueba cómo se representa disponibilidad, ocupación, liberación y reutilización de boxes. No se asume que un box puede reutilizarse solo porque el simulador devuelva un identificador.
- Se documenta el comportamiento cuando no hay boxes disponibles.
- Se prueba el contrato desde el adaptador, no solo mediante mocks.

**Dependencias:** RT-03. Si el simulador ya viene provisto, esta HU se limita a caracterizarlo y preparar su integración.

---

## E-05 — Asignación de box resiliente

### HU-05-01 — Implementar el conector resiliente al sistema de camas
**Prioridad:** P0  
**Trazabilidad:** HU-05 original, R5, R6, CA5, CA6.

Como sistema, quiero invocar el sistema de camas con límites de tiempo y reintentos controlados para tolerar fallos transitorios.

**Criterios de aceptación**
- Cada intento respeta el timeout definido en el challenge (3 segundos, si se confirma).
- Se realizan como máximo dos reintentos adicionales ante errores transitorios elegibles.
- No se reintenta automáticamente ante errores permanentes/clientes 4xx, salvo regla explícita contraria.
- Cada intento queda registrado con resultado, duración y motivo.
- Los reintentos conservan la misma clave idempotente de la operación lógica.
- Las llamadas externas se ejecutan fuera de transacciones de base de datos.
- Se prueban éxito inmediato, timeout, conexión rechazada, 5xx, 4xx, agotamiento de reintentos y latencia límite.

**Dependencias:** RT-03, HU-07.

### HU-05-03 — Garantizar idempotencia y exclusividad de asignaciones
**Prioridad:** P0  
**Trazabilidad:** HU-05 original, R5, CA5.

Como sistema, quiero impedir que una misma operación genere asignaciones duplicadas y que un box ocupado se asigne simultáneamente a más de un episodio.

**Criterios de aceptación**
- La clave idempotente se genera de forma estable por operación y episodio; el formato propuesto `box:{paciente_id}:{event_id_del_triage}` se valida contra el ciclo de vida de episodios y el contrato del simulador antes de adoptarlo.
- Un episodio no puede tener más de una asignación activa.
- Un box no puede estar asignado a más de un episodio activo al mismo tiempo.
- La exclusividad se garantiza en la capa persistente mediante restricciones/operaciones atómicas apropiadas, no solo mediante una comprobación previa en código.
- Las restricciones consideran el estado del ciclo de vida de la asignación; un box solo puede reutilizarse cuando existe una liberación/terminación confirmada según el contrato.
- Si el simulador garantiza exclusividad externa, esa garantía se documenta y se prueba; la aplicación no afirma garantías que el simulador no ofrece.
- Una respuesta externa con un box ya activo para otro episodio se trata como inconsistencia y se registra/alerta; no se confirma silenciosamente.
- Se prueban dos episodios compitiendo concurrentemente, reintentos de la misma operación, reingreso del paciente y reutilización tras liberación confirmada.

**Dependencias:** RT-02, RT-03, HU-07.

### HU-05-02 — Orquestar la asignación automática de box
**Prioridad:** P0  
**Trazabilidad:** HU-05 original, R5, CA5.

Como sistema, quiero seleccionar automáticamente al episodio elegible y solicitar su box cuando se cumplan las condiciones operativas definidas, sin requerir que el supervisor dispare manualmente el flujo normal.

**Criterios de aceptación**
- La selección del episodio se basa en las reglas de prioridad de HU-02.
- El criterio que dispara una solicitud de box se identifica como requisito del challenge o, si no está especificado, como decisión de diseño explícita y revisable.
- La selección del siguiente episodio y la decisión de cuándo solicitar un box son pasos diferenciados.
- La operación se ejecuta en fases: reserva interna, llamada externa fuera de transacción y confirmación/cierre interno.
- La reserva evita que dos procesos locales soliciten simultáneamente una asignación para el mismo episodio.
- Si el sistema externo falla tras agotar los reintentos, el episodio permanece en cola y queda en estado pendiente de box, sin perder su prioridad.
- La finalización o liberación de una asignación puede disparar la evaluación del siguiente candidato, pero solo mientras exista disponibilidad confirmada.
- No se asignan boxes a todos los episodios en espera sin comprobar disponibilidad y reglas operativas.
- Se prueban asignación automática, selección priorizada, falta de disponibilidad, fallo externo, concurrencia y recuperación.

**Dependencias:** HU-02, HU-05-01, HU-05-03, HU-07.

### HU-05-04A — Mantener la operación durante la indisponibilidad del sistema de camas
**Prioridad:** P0  
**Trazabilidad:** HU-05 original, R6, CA6.

Como sistema, quiero mantener la ingesta y consulta de la cola disponibles cuando el sistema de camas esté caído, para no perder eventos ni detener la operación principal.

**Criterios de aceptación**
- La ingesta de eventos continúa durante la indisponibilidad del sistema de camas.
- La consulta de la cola continúa disponible.
- Los fallos de asignación no revierten eventos ya aceptados ni bloquean la persistencia de episodios.
- Las asignaciones fallidas quedan registradas como pendientes y son observables.
- Se prueban fallos prolongados del sistema de camas y continuidad de ingesta/consulta.

**Dependencias:** HU-01-01, HU-02, HU-05-01, HU-05-02.

### HU-05-04B — Recuperar automáticamente asignaciones pendientes
**Prioridad:** P0  
**Trazabilidad:** HU-05 original, R6, CA6.

Como sistema, quiero reintentar o reconciliar automáticamente las asignaciones pendientes cuando el sistema de camas vuelva a estar disponible, evitando duplicados.

**Criterios de aceptación**
- Existe un mecanismo de recuperación periódica o explícita para operaciones pendientes.
- La recuperación conserva la clave idempotente original de cada operación lógica.
- Una operación ya completada externamente no produce una segunda asignación.
- Las operaciones pendientes se procesan respetando prioridad, disponibilidad y exclusividad.
- Una respuesta tardía de una llamada previamente expirada se reconcilia: el sistema consulta o registra el resultado externo según el contrato y no descarta una asignación que pudo haberse completado.
- Si una asignación debe cancelarse porque el episodio dejó de ser elegible, se define cómo liberar/reconciliar el box externo; no basta con ignorar una respuesta tardía.
- Se prueban recuperación después de caída, respuesta tardía, reinicio del proceso, duplicación de solicitudes y box ya asignado.

**Dependencias:** HU-05-01, HU-05-02, HU-05-03, HU-07, RT-06.

---

## E-06 — Auditoría y trazabilidad

### HU-08-02A — Registrar cambios de estado
**Prioridad:** P0  
**Trazabilidad:** HU-08 original.

Como sistema, quiero registrar cada cambio de estado con su causa para reconstruir la evolución de un episodio.

**Criterios de aceptación**
- Cada cambio de estado registra episodio, estado anterior, estado nuevo, timestamp y causa.
- La causa distingue al menos evento, evaluación temporal y comando/operación administrativa cuando aplique.
- Los registros son append-only.
- Los cambios de estado y su registro se confirman en la misma transacción.
- Se prueban cambios aceptados, rollback y cambios originados por el proceso temporal.

**Dependencias:** RT-02, RT-04, HU-01-01, HU-03.

### HU-08-02B — Consultar el registro de auditoría
**Prioridad:** P0  
**Trazabilidad:** HU-08 original.

Como supervisor, quiero consultar el registro de auditoría para revisar qué ocurrió y por qué cambió el estado de un episodio.

**Criterios de aceptación**
- Existe una consulta de auditoría con filtros/paginación acordes al alcance del challenge.
- La consulta es de solo lectura.
- Los resultados permiten correlacionar eventos recibidos, cambios de estado, alertas e intentos de asignación.
- La consulta no crea ni modifica registros.
- Se prueban filtros, orden temporal y ausencia de efectos secundarios.

**Dependencias:** HU-08-02A, HU-01-03.

### HU-08-01 — Consultar el detalle de un paciente/episodio
**Prioridad:** P1

Como supervisor, quiero consultar el estado actual y el historial resumido de un paciente/episodio para entender su situación operacional.

**Criterios de aceptación**
- Se muestran los datos disponibles y pertinentes: estado, categoría base/efectiva, espera, box y resumen de intentos.
- Se distingue paciente de episodio cuando existe reingreso.
- La consulta es de solo lectura.
- Se prueban paciente inexistente, varios episodios del mismo paciente y datos sin asignación.

**Dependencias:** HU-01-01, HU-02, HU-05-02. No bloquea P0.

---

## E-07 — Métricas

### HU-05-05 — Consultar métricas operacionales
**Prioridad:** P1

Como supervisor, quiero consultar métricas de operación para entender el comportamiento de la cola y las integraciones.

**Criterios de aceptación**
- Se exponen métricas calculadas desde registros persistidos, no desde contadores volátiles como única fuente.
- Incluyen, si están disponibles, reintentos, timeouts, latencias, tiempos excedidos, escalados y alertas por tipo.
- Los errores del endpoint de métricas no afectan la operación principal.
- Se prueban cálculos, rangos vacíos y consistencia con los registros.
- Esta HU no es dependencia de ninguna HU P0.

**Dependencias:** HU-01-03, HU-03, HU-04, HU-05-01. No bloquea P0.

---

## E-08 — Calidad y aceptación

### HU-08-04 — Verificar el comportamiento ante eventos desordenados
**Prioridad:** P0 para los casos exigidos por el challenge; ampliar solo si el alcance lo permite.

Como equipo, queremos verificar cómo responde el sistema ante eventos recibidos fuera de orden para garantizar consistencia.

**Criterios de aceptación**
- Se prueban permutaciones entre pacientes/episodios independientes.
- Se prueban inversiones de orden dentro de un mismo episodio.
- Los eventos fuera de secuencia se aceptan o rechazan según las reglas temporales explícitas, sin inferir una política nueva.
- Los resultados son deterministas.
- Se documenta la diferencia entre orden de recepción y timestamp del evento.

**Dependencias:** HU-01-01, HU-01-02, HU-06, RT-04.

### HU-08-03 — Consolidar pruebas de aceptación CA1–CA6
**Prioridad:** P0 como verificación final; no sustituye pruebas por HU.

Como equipo, queremos ejecutar los escenarios de aceptación del challenge de forma reproducible para demostrar que el sistema cumple los comportamientos requeridos.

**Criterios de aceptación**
- Cada criterio CA1–CA6 tiene al menos una prueba automatizada trazable.
- Las pruebas usan reloj inyectado y dobles/simulador controlable; no dependen de esperar tiempo de pared.
- Se incluye al menos un escenario de concurrencia para exclusividad de boxes.
- Se incluye caída y recuperación del sistema de camas, incluidos resultados tardíos si el contrato lo permite.
- Se puede ejecutar la suite completa con un comando documentado.
- La suite consolidada se ejecuta después de las pruebas unitarias y de integración que acompañan a cada HU.

**Dependencias:** todas las HU P0. No debe ser la primera ni la única etapa de pruebas.

---

# 5. Orden recomendado de implementación

El orden busca reducir incertidumbre y evitar construir funcionalidades sobre contratos no verificados. Cada HU debe completar su ciclo LIDR antes de comenzar la siguiente, salvo que el usuario decida explícitamente agrupar historias estrechamente acopladas.

## Etapa 0 — Fundaciones
1. RT-01 — Esqueleto y configuración.
2. RT-04 — Dominio puro y máquina de estados.
3. RT-06 — Relojes y evaluación temporal.
4. RT-02 — Persistencia y migraciones.
5. RT-03 — Puertos, adaptadores y dobles de prueba.

## Etapa 1 — Ingesta, estado y auditoría
6. HU-08-02A — Registrar cambios de estado.
7. HU-01-03 — Registrar eventos recibidos.
8. HU-01-02 — Validar eventos y rechazar transiciones inválidas.
9. HU-01-01 — Procesar eventos válidos y actualizar episodios.
10. HU-06 — Detectar duplicados e inconsistencias.

## Etapa 2 — Cola y reglas temporales
11. HU-02 — Consultar cola priorizada.
12. HU-03 — Detectar tiempos excedidos y escalar.
13. HU-04 — Detectar saturación C3.
14. HU-09 — Ejecutar evaluaciones temporales de forma autónoma.

## Etapa 3 — Contrato de camas
15. HU-07 — Inspeccionar y caracterizar el simulador existente; solo implementarlo si no existe uno utilizable.

## Etapa 4 — Asignación automática y resiliencia
16. HU-05-01 — Conector resiliente.
17. HU-05-03 — Idempotencia y exclusividad.
18. HU-05-02 — Orquestación automática.
19. HU-05-04A — Continuidad durante indisponibilidad.
20. HU-05-04B — Recuperación automática de pendientes.

## Etapa 5 — Evidencia, consulta y entrega
21. HU-01-04 — Carga por lotes/CLI.
22. HU-08-02B — Consultar auditoría.
23. HU-08-04 — Eventos desordenados.
24. HU-08-03 — Suite consolidada CA1–CA6.
25. HU-08-01 — Consulta de paciente/episodio (P1).
26. HU-05-05 — Métricas (P1).
27. RT-05 — Logs y métricas técnicas (P1).
28. RT-08 — Script de verificación de cifras (P1).
29. RT-07 — README y empaquetado (P1).

**Regla de prioridad:** si el tiempo disponible se reduce, cerrar primero todas las HU P0 que demuestran los criterios de aceptación. Las HU P1 se omiten o reducen sin bloquear, degradar ni introducir dependencias artificiales en P0.

---

# 6. Dependencias y reglas transversales

- Las pruebas unitarias y de integración pertenecen a cada HU y se implementan durante su ciclo LIDR.
- HU-08-03 consolida escenarios de aceptación; no se posterga toda la actividad de pruebas hasta esa etapa.
- HU-03 y HU-04 dependen de RT-06 y HU-09 para que el tiempo avance aunque no ingresen eventos.
- Los endpoints GET son de solo lectura. Ningún GET genera alertas, escalamientos, reintentos ni cambios de estado.
- Las llamadas al sistema de camas se realizan fuera de transacciones de base de datos.
- La idempotencia debe mantenerse entre reintentos de una misma operación lógica.
- La unicidad del box se refiere a exclusividad global mientras esté ocupado/activo, no solo a evitar duplicados para un mismo episodio.
- La liberación y reutilización de boxes dependen del contrato real del simulador; no se presume que existan si no están soportadas.
- Una respuesta externa tardía debe reconciliarse. No se debe ignorar si la operación pudo haberse completado.
- La selección del siguiente episodio y el momento de solicitar box son decisiones separadas.
- La asignación automática es el comportamiento esperado del sistema; el disparador concreto debe apoyarse en el enunciado y contrato disponibles. Si no está definido, documentarlo como decisión de diseño.
- Las operaciones temporales y de recuperación deben ser idempotentes y seguras ante reinicio.

# 7. Trazabilidad resumida

| Requisito / criterio | Historias principales |
|---|---|
| R1 — Ingesta y estados | HU-01-01, HU-01-02, HU-01-03, HU-06 |
| R2 — Tiempos objetivo | HU-03, HU-09, RT-06 |
| R3 — Priorización | HU-02 |
| R4 — Escalamiento | HU-03, HU-09 |
| R5 — Asignación de box | HU-05-01, HU-05-02, HU-05-03, HU-07 |
| R6 — Fallos/recuperación | HU-05-01, HU-05-04A, HU-05-04B, HU-07 |
| R7 — Saturación | HU-04, HU-09, RT-06 |
| CA1–CA2 | HU-02, HU-03 |
| CA3 | HU-06 |
| CA4 | HU-01-02, HU-01-03, HU-01-01 |
| CA5 | HU-05-01, HU-05-02, HU-05-03 |
| CA6 | HU-05-04A, HU-05-04B |
| Auditoría | HU-01-03, HU-08-02A, HU-08-02B |
| Eventos fuera de orden | HU-08-04 |
| Pruebas consolidadas | HU-08-03 |

> La asignación exacta de CA1–CA6 debe contrastarse con el texto original del challenge antes de congelar las especificaciones. Esta tabla conserva la trazabilidad del backlog base y no sustituye esa verificación.

# 8. Definition of Done por HU

Una HU se considera terminada solo cuando:

- [ ] La especificación fue enriquecida y aprobada mediante LIDR.
- [ ] Los criterios de aceptación son verificables y no contienen ambigüedades críticas pendientes.
- [ ] La implementación respeta la arquitectura y las convenciones del repositorio.
- [ ] Se añadieron pruebas unitarias y/o de integración apropiadas para la HU.
- [ ] Todas las pruebas relevantes pasan.
- [ ] Se ejecutó revisión adversarial de código y se resolvieron los hallazgos bloqueantes.
- [ ] No se introdujeron regresiones en historias previamente cerradas.
- [ ] La trazabilidad entre requisito, HU, especificación, código y pruebas se mantiene.
- [ ] La HU fue archivada y commiteada según el flujo LIDR.

# 9. Pendientes que deben resolverse durante Enrich

Estos puntos requieren contraste con los archivos originales del challenge o con el contrato real de los componentes. No deben convertirse en requisitos inventados:

1. Confirmar los tiempos objetivo exactos por categoría y el tratamiento de los límites (`>` frente a `>=`).
2. Confirmar las categorías excluidas del escalamiento y la regla exacta de categoría base/efectiva.
3. Confirmar umbral, ventana y enfriamiento de saturación C3.
4. Confirmar contrato, idempotencia, disponibilidad, liberación y reutilización del simulador de camas.
5. Confirmar el disparador operativo exacto de la asignación automática. Si el challenge no lo determina, registrar la decisión de diseño.
6. Confirmar si la carga por lote, CLI y endpoints concretos son requisitos oficiales o decisiones de implementación.
7. Confirmar los mapeos CA1–CA6 directamente desde el enunciado y ejemplos originales.
8. Confirmar los resultados esperados del dataset mediante ejecución reproducible; no presentar cifras como validadas si solo fueron inferidas o calculadas manualmente.
