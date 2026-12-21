# Spec Delta

## ADDED Requirements

### Requirement: Ingestion stays available without the bed system
`POST /eventos` SHALL accept valid events without calling the bed system. Unavailability of the bed system MUST NOT change HTTP status, episode persistence, or `evento_recibido` outcome for that request.

#### Scenario: Arrival is accepted while beds are unreachable
- **WHEN** `URL_CAMAS` does not accept connections and `POST /eventos` receives a valid `llegada`
- **THEN** the response is HTTP 201, `evento_recibido.resultado` is `aceptado`, `paciente.estado` is `REGISTRADO`, and no `POST /asignar` request is sent

#### Scenario: Care start is accepted after a pending assignment
- **WHEN** an episode is `PENDIENTE_DE_BOX` because bed assignment exhausted retries against an unreachable bed system, and a later valid `inicio_atencion` with a non-empty `box` is posted while the bed system is still unreachable
- **THEN** the response is HTTP 201, `paciente.estado` is `EN_ATENCION` under the existing lifecycle rules, the previous accepted `llegada` and `triage` rows stay `aceptado`, the bed system is not called, and the episode is no longer in `GET /cola`
