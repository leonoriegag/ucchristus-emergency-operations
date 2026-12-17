"""FastAPI application factory for the Simulated Bed System."""

from fastapi import FastAPI

from simulador_camas.config import SimuladorConfig


def create_app(config: SimuladorConfig | None = None) -> FastAPI:
    """Create and configure the simulador_camas FastAPI application."""
    resolved_config = config or SimuladorConfig()
    app = FastAPI(
        title="Simulated Bed System",
        version="0.1.0",
    )
    app.state.config = resolved_config
    return app
