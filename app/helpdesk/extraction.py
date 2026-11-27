import json
import re

from fastapi import HTTPException

from .ports import GatewayError, ModelGateway
from .schemas import OrderData, TicketInput

ORDER_FORMAT = re.compile(r"^#\d{6}$")


def extract(
    ticket: TicketInput,
    gateway: ModelGateway,
    capability: str,
    *,
    timeout: float | None = None,
) -> OrderData:
    try:
        text = gateway.complete(capability, "extract", ticket.text, timeout=timeout)
        data = json.loads(text)
    except (GatewayError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=502, detail="Extração indisponível") from exc
    order_number = data.get("order_number")
    if order_number is not None and not ORDER_FORMAT.match(order_number):
        raise HTTPException(status_code=502, detail="Número de pedido em formato inválido")
    return OrderData(ticket_id=ticket.ticket_id, order_number=order_number, product=data.get("product"))
