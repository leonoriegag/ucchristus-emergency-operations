# Spec Delta

## ADDED Requirements

### Requirement: CA1 queue matches file at 11:05
After PAC-101 through PAC-104 events with `fecha_hora` less than or equal to `2026-12-16T11:05` are ingested and temporal evaluation runs at that corte, `GET /cola?referencia=2026-12-16T11:05` SHALL match `criterios_1_y_2.cola_esperada` from `05_urgencia/ejemplos_aceptacion.json` (order, `paciente_id`, `categoria_efectiva`, `escalada`, `motivo`). Tests SHALL read expected rows from that file, not from copied literals in production code.

#### Scenario: Named CA1 at 11:05
- **WHEN** those four patients' events through `2026-12-16T11:05` are ingested, evaluation runs at that corte, and the queue is queried at that `referencia`
- **THEN** `cola` matches `criterios_1_y_2.cola_esperada` from the JSON file

### Requirement: Full-day queue matches file at 12:00
After events with `fecha_hora` less than or equal to `2026-12-16T12:00` are ingested and temporal evaluation runs at that corte, `GET /cola?referencia=2026-12-16T12:00` SHALL match `dia_completo.cola_esperada` from `05_urgencia/ejemplos_aceptacion.json` for `paciente_id`, `categoria_efectiva`, and `escalada` in listed order. Expected values SHALL be read from that file.

#### Scenario: dia_completo cola at 12:00
- **WHEN** the official JSONL is loaded with corte `2026-12-16T12:00`, evaluation runs at that corte, and the queue is queried at that `referencia`
- **THEN** `cola` matches `dia_completo.cola_esperada` from the JSON file in order
