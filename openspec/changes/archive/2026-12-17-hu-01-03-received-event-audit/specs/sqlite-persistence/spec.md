# Spec Delta

## MODIFIED Requirements

### Requirement: Database-Enforced Uniqueness and Referential Integrity
The schema SHALL enforce uniqueness and foreign-key integrity at the SQLite layer, while allowing `evento_recibido` to record rejected, duplicate, inconsistent-duplicate, or unparseable events without a pre-existing `paciente` row.

#### Scenario: Partial unique index on evento_recibido allows duplicates only when marked duplicado
- **WHEN** a row with an existing `event_id` is inserted into `evento_recibido`
- **THEN** SQLite raises an `IntegrityError` if the new row has `resultado = 'aceptado'` or a non-`duplicado_inconsistente` rejection, whereas rows with `resultado = 'duplicado'` or (`resultado = 'rechazado'` AND `motivo_codigo = 'duplicado_inconsistente'`) succeed

#### Scenario: Rejected event for unknown patient persists without paciente row
- **WHEN** a rejected row with `paciente_id` not present in `paciente` (or `NULL`) is inserted into `evento_recibido`
- **THEN** the insert succeeds so append-only auditing preserves `paciente_desconocido` and unparseable payloads

#### Scenario: Foreign key and unique constraints on domain tables
- **WHEN** a `cambio_estado` or `asignacion_box` references a non-existent `paciente_id`, or duplicate `alerta.clave_dedup` or `asignacion_box(paciente_id, episodio)` rows are inserted
- **THEN** SQLite raises an `IntegrityError`
