import json

from fastapi import HTTPException

from .ports import GatewayError, ModelGateway, TicketSource
from .schemas import PeriodInput, Topic, TopicsReport

# 150 tickets ficam perto de 6,7 mil tokens, dentro da janela de 8.000.
TICKETS_PER_CALL = 150


def topics(
    period: PeriodInput,
    source: TicketSource,
    gateway: ModelGateway,
    capability: str,
    *,
    timeout: float | None = None,
    on_progress=None,
) -> TopicsReport:
    if period.start > period.end:
        raise HTTPException(status_code=422, detail="A data inicial é posterior à data final")

    selected = source.in_period(period.start, period.end)
    totals: dict[str, dict] = {}
    processed = 0
    for first in range(0, len(selected), TICKETS_PER_CALL):
        batch = selected[first:first + TICKETS_PER_CALL]
        content = "\n".join(f"[{ticket['id']}] {ticket['text']}" for ticket in batch)
        try:
            answer = json.loads(gateway.complete(capability, "topics", content, timeout=timeout))
            items = answer["topics"]
        except (GatewayError, json.JSONDecodeError, KeyError, TypeError) as exc:
            raise HTTPException(status_code=502, detail="Relatório de temas indisponível") from exc
        for item in items:
            current = totals.setdefault(item["topic"], {"count": 0, "examples": []})
            current["count"] += item["count"]
            current["examples"] = (current["examples"] + item["examples"])[:3]
        processed += len(batch)
        if on_progress is not None:
            on_progress(processed, len(selected))

    ranked = [Topic(topic=name, **data) for name, data in totals.items()]
    ranked.sort(key=lambda item: (-item.count, item.topic))
    return TopicsReport(
        start=period.start,
        end=period.end,
        total_tickets=len(selected),
        topics=ranked,
    )
