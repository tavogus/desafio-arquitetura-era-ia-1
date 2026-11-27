from collections.abc import Iterator
from datetime import date
from typing import Protocol


class GatewayError(Exception):
    """A capacidade não respondeu depois da política do gateway."""


class ModelGateway(Protocol):
    def complete(self, capability: str, task: str, content: str, *, timeout: float | None = None) -> str:
        """Devolve o texto completo de uma capacidade lógica."""

    def stream(self, capability: str, task: str, content: str) -> Iterator[str]:
        """Entrega o texto em pedaços, na ordem em que o modelo os gera."""


class TicketSource(Protocol):
    def in_period(self, start: date, end: date) -> list[dict]:
        """Tickets cujo created_at cai no intervalo inclusivo."""
