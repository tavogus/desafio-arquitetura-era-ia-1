import os

from fastapi import FastAPI

from . import classification, extraction, report, suggestion
from .adapters.gateway import GatewayClient
from .schemas import (Classification, OrderData, PeriodInput, ReplySuggestion, TicketInput,
                      TopicsReport)
from .tickets import FileTicketSource

CAPABILITY_CLASSIFY = "helpdesk-classify"
CAPABILITY_SUGGEST = "helpdesk-suggest"
CAPABILITY_TOPICS = "helpdesk-topics"
CAPABILITY_EXTRACT = "helpdesk-extract"

gateway = GatewayClient(
    base_url=os.environ.get("GATEWAY_BASE_URL", "http://gateway:4000/v1"),
    api_key=os.environ["GATEWAY_API_KEY"],
    timeout=float(os.environ.get("GATEWAY_TIMEOUT", "40")),
)
tickets = FileTicketSource(os.environ.get("TICKETS_FILE", "/data/tickets.jsonl"))

app = FastAPI(title="Helpdesk")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/tickets/classification")
def classify_ticket(ticket: TicketInput) -> Classification:
    return classification.classify(ticket, gateway, CAPABILITY_CLASSIFY)


@app.post("/tickets/reply-suggestion")
def suggest_reply(ticket: TicketInput) -> ReplySuggestion:
    return suggestion.suggest(ticket, gateway, CAPABILITY_SUGGEST)


@app.post("/tickets/extraction")
def extract_order_data(ticket: TicketInput) -> OrderData:
    return extraction.extract(ticket, gateway, CAPABILITY_EXTRACT)


@app.post("/reports/topics")
def topics_report(period: PeriodInput) -> TopicsReport:
    return report.topics(period, tickets, gateway, CAPABILITY_TOPICS)
