# Spec Delta

## ADDED Requirements

### Requirement: Bed assignment port remains a single HTTP attempt
Each invocation of the bed-system assignment port SHALL perform at most one `POST /asignar`. Retry of transient failures MUST be performed by the application resilient-assignment command, not by the HTTP adapter.

#### Scenario: Adapter does not retry HTTP 503
- **WHEN** the bed-system adapter assignment operation is invoked once and the bed system responds HTTP 503
- **THEN** exactly one `POST /asignar` is sent and the classified outcome is `http_503`

#### Scenario: Application retries by invoking the port again
- **WHEN** the application resilient-assignment command retries after a transient failure
- **THEN** each retry is a separate assignment-port invocation using the same `clave`
