# Spec Delta

## ADDED Requirements

### Requirement: Dataset load reports computed duplicates
Loading `05_urgencia/eventos.jsonl` with corte `2026-12-16T12:00` SHALL produce duplicate and received counts by processing the file, not by hardcoding gold numbers in production code. The 12:00 oracle SHALL treat `dia_completo.duplicados_ignorados` and `eventos_hasta_el_corte` from `05_urgencia/ejemplos_aceptacion.json` as the expected values.

#### Scenario: Five ignored duplicates at 12:00
- **WHEN** the official JSONL is loaded with `--corte 2026-12-16T12:00`
- **THEN** the computed summary reports `recibidos` equal to `eventos_hasta_el_corte` and `duplicados` equal to `duplicados_ignorados` from `dia_completo`

#### Scenario: Sequential same event_id is CA3
- **WHEN** the same `event_id` is submitted twice in sequence with an equivalent payload
- **THEN** the second reception is `duplicado`, the original audit row is unchanged, and no second domain transition occurs
