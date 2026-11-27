import json

from fastapi import HTTPException

from .ports import GatewayError, ModelGateway
from .schemas import Classification, TicketInput

CATEGORIES = {"delivery", "payment", "exchange_return", "product_defect", "other"}
PRIORITIES = {"low", "medium", "high"}


def classify(
    ticket: TicketInput,
    gateway: ModelGateway,
    capability: str,
    *,
    timeout: float | None = None,
) -> Classification:
    try:
        text = gateway.complete(capability, "classify", ticket.text, timeout=timeout)
        data = json.loads(text)
    except (GatewayError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=502, detail="Classificação indisponível") from exc
    if data.get("category") not in CATEGORIES or data.get("priority") not in PRIORITIES:
        raise HTTPException(status_code=502, detail="Classificação fora dos valores permitidos")
    return Classification(ticket_id=ticket.ticket_id, **data)
