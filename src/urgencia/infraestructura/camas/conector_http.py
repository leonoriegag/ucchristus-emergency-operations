"""Synchronous HTTP adapter for the external Simulated Bed System."""

import time

import httpx

from urgencia.dominio.puertos import (
    AsignacionExterna,
    ErrorConectorCamas,
    EstadoIntentoCamas,
    ResultadoAsignacionCamas,
)


class ConectorCamasHTTP:
    """ConectorCamas implementation backed by synchronous httpx.Client."""

    def __init__(
        self,
        base_url: str,
        timeout_seg: float = 3.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_seg = timeout_seg
        self._transport = transport

    def _build_client(self) -> httpx.Client:
        return httpx.Client(
            base_url=self._base_url,
            timeout=self._timeout_seg,
            transport=self._transport,
        )

    def asignar_box(self, paciente_id: str, clave: str) -> ResultadoAsignacionCamas:
        """Send a single POST /asignar request and classify the outcome."""
        start = time.monotonic()
        try:
            with self._build_client() as client:
                response = client.post(
                    "/asignar",
                    json={"paciente_id": paciente_id, "clave": clave},
                )
        except httpx.TimeoutException as exc:
            return ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.TIMEOUT,
                paciente_id=paciente_id,
                clave=clave,
                latencia_ms=self._elapsed_ms(start),
                detalle_error=str(exc),
            )
        except httpx.RequestError as exc:
            return ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.ERROR_CONEXION,
                paciente_id=paciente_id,
                clave=clave,
                latencia_ms=self._elapsed_ms(start),
                detalle_error=str(exc),
            )

        latencia_ms = self._elapsed_ms(start)
        status = response.status_code

        if status == 503:
            return ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.HTTP_503,
                paciente_id=paciente_id,
                clave=clave,
                codigo_http=status,
                latencia_ms=latencia_ms,
                detalle_error=response.text,
            )
        if 500 <= status < 600:
            return ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.HTTP_5XX,
                paciente_id=paciente_id,
                clave=clave,
                codigo_http=status,
                latencia_ms=latencia_ms,
                detalle_error=response.text,
            )
        if 400 <= status < 500:
            return ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.HTTP_4XX,
                paciente_id=paciente_id,
                clave=clave,
                codigo_http=status,
                latencia_ms=latencia_ms,
                detalle_error=response.text,
            )
        if status != 200:
            return ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.RESPUESTA_INVALIDA,
                paciente_id=paciente_id,
                clave=clave,
                codigo_http=status,
                latencia_ms=latencia_ms,
                detalle_error=f"Unexpected HTTP status {status}",
            )

        try:
            payload = response.json()
        except ValueError as exc:
            return ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.RESPUESTA_INVALIDA,
                paciente_id=paciente_id,
                clave=clave,
                codigo_http=status,
                latencia_ms=latencia_ms,
                detalle_error=f"Invalid JSON: {exc}",
            )

        box = payload.get("box") if isinstance(payload, dict) else None
        if not isinstance(box, str) or not box.strip():
            return ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.RESPUESTA_INVALIDA,
                paciente_id=paciente_id,
                clave=clave,
                codigo_http=status,
                latencia_ms=latencia_ms,
                detalle_error="Missing or empty 'box' in bed-system response",
            )

        returned_pid = payload.get("paciente_id")
        if returned_pid is not None and str(returned_pid) != paciente_id:
            return ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.RESPUESTA_INVALIDA,
                paciente_id=paciente_id,
                clave=clave,
                codigo_http=status,
                latencia_ms=latencia_ms,
                detalle_error=(
                    f"Mismatched 'paciente_id': expected {paciente_id}, got {returned_pid}"
                ),
            )

        return ResultadoAsignacionCamas(
            estado=EstadoIntentoCamas.OK,
            paciente_id=paciente_id,
            clave=clave,
            box=box.strip(),
            codigo_http=status,
            latencia_ms=latencia_ms,
        )

    def consultar_estado(self) -> list[AsignacionExterna]:
        """Query GET /estado and return normalized external assignments."""
        try:
            with self._build_client() as client:
                response = client.get("/estado")
                response.raise_for_status()
                payload = response.json()
        except httpx.TimeoutException as exc:
            raise ErrorConectorCamas("camas_timeout", f"GET /estado timed out: {exc}") from exc
        except httpx.HTTPStatusError as exc:
            raise ErrorConectorCamas(
                "camas_http_error",
                f"GET /estado returned HTTP {exc.response.status_code}",
            ) from exc
        except httpx.RequestError as exc:
            raise ErrorConectorCamas(
                "camas_error_conexion",
                f"GET /estado connection error: {exc}",
            ) from exc
        except ValueError as exc:
            raise ErrorConectorCamas(
                "camas_respuesta_invalida",
                f"GET /estado returned invalid JSON: {exc}",
            ) from exc

        raw_items = payload.get("asignaciones", []) if isinstance(payload, dict) else payload
        if isinstance(raw_items, dict):
            return [
                AsignacionExterna(
                    clave=str(clave),
                    paciente_id=str(info.get("paciente_id", "")),
                    box=str(info.get("box", "")),
                )
                for clave, info in raw_items.items()
                if isinstance(info, dict)
            ]
        if isinstance(raw_items, list):
            return [
                AsignacionExterna(
                    clave=str(item["clave"]),
                    paciente_id=str(item["paciente_id"]),
                    box=str(item["box"]),
                )
                for item in raw_items
                if isinstance(item, dict) and {"clave", "paciente_id", "box"}.issubset(item)
            ]
        return []

    @staticmethod
    def _elapsed_ms(start_monotonic: float) -> int:
        return max(0, int((time.monotonic() - start_monotonic) * 1000))
