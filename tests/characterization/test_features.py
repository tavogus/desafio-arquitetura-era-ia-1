"""Caracterização do contrato síncrono da v1.

A suíte fixa o corpo das respostas, não só o status. Roda contra a borda
do compose (localhost:8000 por padrão).
"""

import json
import os
from pathlib import Path

import httpx
import pytest

BASE_URL = os.environ.get("HELPDESK_URL", "http://localhost:8000")
FIXTURES = Path(__file__).parent / "fixtures"
TICKET = {
    "ticket_id": "TK-00042",
    "text": "Meu pedido #481516 não chegou e já passou do prazo, urgente",
}


@pytest.fixture(scope="session")
def client():
    with httpx.Client(base_url=BASE_URL, timeout=60) as http:
        yield http


def _fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_classification_body(client):
    response = client.post("/tickets/classification", json=TICKET)
    assert response.status_code == 200
    assert response.json() == {
        "ticket_id": "TK-00042",
        "category": "delivery",
        "priority": "high",
    }


def test_classification_rejects_empty_text(client):
    response = client.post(
        "/tickets/classification",
        json={"ticket_id": "TK-1", "text": ""},
    )
    assert response.status_code == 422
    assert response.json() == {
        "detail": [
            {
                "type": "string_too_short",
                "loc": ["body", "text"],
                "msg": "String should have at least 1 character",
                "input": "",
                "ctx": {"min_length": 1},
            }
        ]
    }


def test_suggestion_body(client):
    response = client.post("/tickets/reply-suggestion", json=TICKET)
    assert response.status_code == 200
    assert response.json() == _fixture("suggestion.json")


def test_suggestion_rejects_empty_ticket_id(client):
    response = client.post(
        "/tickets/reply-suggestion",
        json={"ticket_id": "", "text": "oi"},
    )
    assert response.status_code == 422
    assert response.json() == {
        "detail": [
            {
                "type": "string_too_short",
                "loc": ["body", "ticket_id"],
                "msg": "String should have at least 1 character",
                "input": "",
                "ctx": {"min_length": 1},
            }
        ]
    }


def test_topics_day_body(client):
    response = client.post(
        "/reports/topics",
        json={"start": "2026-08-01", "end": "2026-08-01"},
    )
    assert response.status_code == 200
    assert response.json() == _fixture("topics-2026-08-01.json")


def test_topics_rejects_inverted_period(client):
    response = client.post(
        "/reports/topics",
        json={"start": "2026-08-31", "end": "2026-08-01"},
    )
    assert response.status_code == 422
    assert response.json() == {"detail": "A data inicial é posterior à data final"}


def test_extraction_body(client):
    response = client.post("/tickets/extraction", json=TICKET)
    assert response.status_code == 200
    assert response.json() == {
        "ticket_id": "TK-00042",
        "order_number": "#481516",
        "product": None,
    }


def test_extraction_rejects_missing_ticket_id(client):
    response = client.post("/tickets/extraction", json={"text": "sem id"})
    assert response.status_code == 422
    assert response.json() == {
        "detail": [
            {
                "type": "missing",
                "loc": ["body", "ticket_id"],
                "msg": "Field required",
                "input": {"text": "sem id"},
            }
        ]
    }
