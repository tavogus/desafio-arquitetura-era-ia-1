"""Contrato das quatro features pela borda.

Nas tags v1-coupled e v2-decoupled esta suíte fixa o corpo síncrono.
Na main, F2 é stream e F3 é assíncrona; o corpo final continua o mesmo.
"""

import json
import os
import time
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


def _sse_events(body: str) -> list[tuple[str | None, str]]:
    events = []
    event_name = None
    data_lines: list[str] = []
    for line in body.splitlines():
        if line == "":
            if event_name is not None or data_lines:
                events.append((event_name, "\n".join(data_lines)))
            event_name = None
            data_lines = []
            continue
        if line.startswith("event:"):
            event_name = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            data_lines.append(line.split(":", 1)[1].strip())
    if event_name is not None or data_lines:
        events.append((event_name, "\n".join(data_lines)))
    return events


def test_suggestion_body(client):
    response = client.post("/tickets/reply-suggestion", json=TICKET)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = _sse_events(response.text)
    chunks = [json.loads(data)["chunk"] for name, data in events if name is None]
    assert "".join(chunks) == _fixture("suggestion.json")["suggestion"]
    end_name, end_data = events[-1]
    assert end_name == "end"
    assert json.loads(end_data) == {"ticket_id": "TK-00042"}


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
    started = time.perf_counter()
    accepted = client.post(
        "/reports/topics",
        json={"start": "2026-08-01", "end": "2026-08-01"},
    )
    assert time.perf_counter() - started < 1
    assert accepted.status_code == 202
    assert accepted.headers["retry-after"] == "5"
    status_url = accepted.headers["location"]
    deadline = time.perf_counter() + 40
    result = None
    while time.perf_counter() < deadline:
        status = client.get(status_url, follow_redirects=False)
        if status.status_code == 303:
            result = client.get(status.headers["location"])
            break
        assert status.status_code == 200
        body = status.json()
        assert body["state"] in {"pending", "running"}
        assert "/" in body["progress"]
        time.sleep(0.4)
    assert result is not None
    assert result.status_code == 200
    assert result.json() == _fixture("topics-2026-08-01.json")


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
