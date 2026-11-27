from collections.abc import Iterator

from fastapi import HTTPException

from .ports import GatewayError, ModelGateway
from .schemas import ReplySuggestion, TicketInput


def suggest(ticket: TicketInput, gateway: ModelGateway, capability: str) -> ReplySuggestion:
    try:
        text = gateway.complete(capability, "suggest", ticket.text)
    except GatewayError as exc:
        raise HTTPException(status_code=502, detail="Sugestão indisponível") from exc
    return ReplySuggestion(ticket_id=ticket.ticket_id, suggestion=text)


def iter_suggestion(ticket: TicketInput, gateway: ModelGateway, capability: str) -> Iterator[str]:
    yield from gateway.stream(capability, "suggest", ticket.text)
