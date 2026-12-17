"""Operational system clock adapter."""

from datetime import datetime


class RelojSistema:
    """Reloj implementation returning naive local system time."""

    def ahora(self) -> datetime:
        """Return the current local naive datetime."""
        return datetime.now().replace(tzinfo=None)
