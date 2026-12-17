"""Module entrypoint for `python -m simulador_camas`."""

import uvicorn

from simulador_camas.app import create_app
from simulador_camas.config import SimuladorConfig

if __name__ == "__main__":
    config = SimuladorConfig()
    uvicorn.run(create_app(config), host="127.0.0.1", port=8001)
