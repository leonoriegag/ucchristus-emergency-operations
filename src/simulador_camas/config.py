"""Configuration management for the Simulated Bed System (simulador_camas)."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class SimuladorConfig(BaseSettings):
    """Environment-validated settings for the simulador_camas service."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    SEMILLA: int | None = None
    MODO_RAPIDO: bool = False
    CANTIDAD_BOXES: int = Field(default=8, ge=1)
    PROB_FALLO: float = Field(default=0.2, ge=0.0, le=1.0)
    LATENCIA_MAX_SEG: float = Field(default=6.0, ge=0.0)
