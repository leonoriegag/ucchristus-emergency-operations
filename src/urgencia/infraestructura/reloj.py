"""Operational system clock adapter."""

from datetime import datetime


class RelojSistema:
    """Reloj implementation returning naive local system time (ahora_operativo)."""

    def ahora(self) -> datetime:
        """Return the current operational local naive datetime."""
        return datetime.now().replace(tzinfo=None)
