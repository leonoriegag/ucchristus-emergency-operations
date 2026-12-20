"""Configuration management for the Emergency Triage Service (urgencia)."""

import json
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class UrgenciaConfig(BaseSettings):
    """Environment-validated settings for the urgencia service."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    URGENCIA_BD: Path = Path("data/urgencia.db")
    URL_CAMAS: str = Field(default="http://localhost:8001", min_length=1)
    CAMAS_TIMEOUT_SEG: float = Field(default=3.0, gt=0)
    CAMAS_REINTENTOS_MAX: int = Field(default=2, ge=0)
    ASIGNACION_EN_CURSO_TTL_SEG: int = Field(default=30, ge=0)
    RUTA_TIEMPOS_OBJETIVO: Path = Path("05_urgencia/tiempos_objetivo.json")
    SATURACION_UMBRAL_C3: int = Field(default=5, ge=1)
    SATURACION_VENTANA_MIN: int = Field(default=60, ge=1)
    EVALUACION_INTERVALO_SEG: float = Field(default=10.0, gt=0)
    EVALUACION_AUTONOMA_HABILITADA: bool = True
    tiempos_objetivo: dict[str, int] = Field(default_factory=dict)

    @field_validator("URL_CAMAS")
    @classmethod
    def _validate_url_camas(cls, value: str) -> str:
        """Ensure URL_CAMAS is a non-empty http(s) URL."""
        cleaned = value.strip()
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("URL_CAMAS must start with http:// or https://")
        return cleaned

    @model_validator(mode="after")
    def _load_tiempos_objetivo(self) -> "UrgenciaConfig":
        """Load and validate target wait times from RUTA_TIEMPOS_OBJETIVO."""
        if not self.RUTA_TIEMPOS_OBJETIVO.is_file():
            raise ValueError(f"Target wait-times file not found: {self.RUTA_TIEMPOS_OBJETIVO}")
        raw = json.loads(self.RUTA_TIEMPOS_OBJETIVO.read_text(encoding="utf-8"))
        objetivo = raw.get("objetivo")
        if not isinstance(objetivo, dict) or not objetivo:
            raise ValueError("Invalid tiempos_objetivo.json: missing 'objetivo' mapping")
        parsed: dict[str, int] = {}
        for category, minutes in objetivo.items():
            val = int(minutes)
            if val < 0:
                raise ValueError(f"Target wait time for {category} must be >= 0")
            parsed[str(category)] = val
        self.tiempos_objetivo = parsed
        return self
