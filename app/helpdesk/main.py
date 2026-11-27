import json
import os

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response, StreamingResponse

from . import classification, extraction, suggestion
from .adapters.gateway import GatewayClient
from .jobs import ReportJobs
from .ports import GatewayError
from .schemas import Classification, OrderData, PeriodInput, TicketInput
from .tickets import FileTicketSource

CAPABILITY_CLASSIFY = "helpdesk-classify"
CAPABILITY_SUGGEST = "helpdesk-suggest"
CAPABILITY_TOPICS = "helpdesk-topics"
CAPABILITY_EXTRACT = "helpdesk-extract"

# Folga abaixo dos 15 s exigidos quando o provider trava. O gateway corta antes.
SYNC_DEADLINE_SECONDS = 14

gateway = GatewayClient(
    base_url=os.environ.get("GATEWAY_BASE_URL", "http://gateway:4000/v1"),
    api_key=os.environ["GATEWAY_API_KEY"],
    timeout=float(os.environ.get("GATEWAY_TIMEOUT", "40")),
)
tickets = FileTicketSource(os.environ.get("TICKETS_FILE", "/data/tickets.jsonl"))
jobs = ReportJobs()

app = FastAPI(title="Helpdesk")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/tickets/classification")
def classify_ticket(ticket: TicketInput) -> Classification:
    return classification.classify(
        ticket,
        gateway,
        CAPABILITY_CLASSIFY,
        timeout=SYNC_DEADLINE_SECONDS,
    )


def _sse(data: dict, event: str | None = None) -> str:
    prefix = f"event: {event}\n" if event else ""
    return prefix + "data: " + json.dumps(data, ensure_ascii=False) + "\n\n"


@app.post("/tickets/reply-suggestion")
def suggest_reply(ticket: TicketInput):
    chunks = suggestion.iter_suggestion(ticket, gateway, CAPABILITY_SUGGEST)
    try:
        first = next(chunks)
    except (StopIteration, GatewayError) as exc:
        raise HTTPException(status_code=502, detail="Sugestão indisponível") from exc

    def events():
        yield _sse({"chunk": first})
        try:
            for piece in chunks:
                yield _sse({"chunk": piece})
        except GatewayError:
            yield _sse(
                {"ticket_id": ticket.ticket_id, "message": "A geração foi interrompida"},
                event="error",
            )
            return
        yield _sse({"ticket_id": ticket.ticket_id}, event="end")

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/tickets/extraction")
def extract_order_data(ticket: TicketInput) -> OrderData:
    return extraction.extract(
        ticket,
        gateway,
        CAPABILITY_EXTRACT,
        timeout=SYNC_DEADLINE_SECONDS,
    )


@app.post("/reports/topics", status_code=202)
def topics_report(period: PeriodInput):
    if period.start > period.end:
        raise HTTPException(status_code=422, detail="A data inicial é posterior à data final")
    job_id = jobs.start(period, tickets, gateway, CAPABILITY_TOPICS)
    return Response(
        status_code=202,
        headers={
            "Location": f"/reports/topics/status/{job_id}",
            "Retry-After": "5",
        },
    )


@app.get("/reports/topics/status/{job_id}")
def topics_status(job_id: str):
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Relatório não encontrado")
    if job["state"] == "done":
        return Response(status_code=303, headers={"Location": f"/reports/topics/{job_id}"})
    if job["state"] == "failed":
        return {"state": "failed", "reason": job["reason"]}
    return {"state": job["state"], "progress": f"{job['done']}/{job['total']}"}


@app.get("/reports/topics/{job_id}")
def topics_result(job_id: str):
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Relatório não encontrado")
    if job["state"] != "done":
        raise HTTPException(status_code=409, detail="Relatório ainda não terminou")
    return job["result"]
