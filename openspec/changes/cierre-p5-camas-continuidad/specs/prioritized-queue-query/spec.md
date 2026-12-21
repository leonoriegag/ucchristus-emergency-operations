# Spec Delta

## ADDED Requirements

### Requirement: Queue query survives bed unavailability
`GET /cola` SHALL return HTTP 200 without calling the bed system when the bed system is unreachable, and SHALL still include `EN_COLA` episodes whose `estado_box` is `PENDIENTE_DE_BOX`.

#### Scenario: Queue responds while beds are down
- **WHEN** the bed system does not accept connections and `GET /cola` is called with a valid `referencia`
- **THEN** the response is HTTP 200, no `POST /asignar` or `GET /estado` request is sent, and any `PENDIENTE_DE_BOX` episode that is `EN_COLA` remains in `cola` with `estado_box` `PENDIENTE_DE_BOX`
