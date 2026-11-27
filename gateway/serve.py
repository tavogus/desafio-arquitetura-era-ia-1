"""Sobe o LiteLLM e cria as chaves virtuais sem passo manual."""

import json
import os
import signal
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

MASTER = os.environ["LITELLM_MASTER_KEY"]
APP_KEY = os.environ["GATEWAY_APP_KEY"]
BUDGET_KEY = os.environ["GATEWAY_BUDGET_KEY"]
RPM_KEY = os.environ["GATEWAY_RPM_KEY"]
BASE = "http://127.0.0.1:4000"

CAPABILITIES = [
    "helpdesk-classify",
    "helpdesk-classify-standby",
    "helpdesk-classify-economy",
    "helpdesk-suggest",
    "helpdesk-suggest-standby",
    "helpdesk-suggest-economy",
    "helpdesk-topics",
    "helpdesk-topics-standby",
    "helpdesk-topics-economy",
    "helpdesk-extract",
    "helpdesk-extract-standby",
]


def request(method: str, path: str, payload: dict | None = None, timeout: float = 30):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Authorization", f"Bearer {MASTER}")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read().decode()
            return response.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def wait_until_ready(process: subprocess.Popen) -> None:
    for _ in range(90):
        if process.poll() is not None:
            raise SystemExit(f"litellm encerrou com código {process.returncode}")
        try:
            urllib.request.urlopen(BASE + "/health/liveliness", timeout=2)
            return
        except Exception:
            time.sleep(1)
    raise SystemExit("o gateway não ficou saudável")


def key_exists(key: str) -> bool:
    quoted = urllib.parse.quote(key, safe="")
    status, _body = request("GET", f"/key/info?key={quoted}")
    return status == 200


def ensure_key(payload: dict) -> None:
    if key_exists(payload["key"]):
        print(f"chave {payload['key_alias']} já existe", flush=True)
        return
    status, body = request("POST", "/key/generate", payload)
    if status not in (200, 201):
        raise SystemExit(f"falha ao criar {payload['key_alias']}: {status} {body}")
    print(f"chave {payload['key_alias']} criada", flush=True)


def ensure_keys() -> None:
    ensure_key({
        "key": APP_KEY,
        "key_alias": "helpdesk-app",
        "models": CAPABILITIES,
        "max_budget": 25,
        "budget_duration": "30d",
        "rpm_limit": 600,
    })
    ensure_key({
        "key": BUDGET_KEY,
        "key_alias": "helpdesk-budget",
        "models": ["helpdesk-classify"],
        "max_budget": 0.01,
        "spend": 0.01,
    })
    status, body = request("POST", "/key/update", {"key": BUDGET_KEY, "max_budget": 0.01, "spend": 0.01})
    if status not in (200, 201):
        raise SystemExit(f"falha ao esgotar o orçamento de demonstração: {status} {body}")
    ensure_key({
        "key": RPM_KEY,
        "key_alias": "helpdesk-rpm",
        "models": ["helpdesk-classify"],
        "rpm_limit": 1,
        "max_budget": 10,
    })


def main() -> int:
    process = subprocess.Popen(["/app/.venv/bin/litellm", "--config", "/app/config.yaml", "--port", "4000"])

    def stop(signum, _frame):
        if process.poll() is None:
            process.send_signal(signum)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        wait_until_ready(process)
        ensure_keys()
        Path("/tmp/gateway-ready").write_text("ok\n", encoding="utf-8")
        print("gateway pronto", flush=True)
        return process.wait()
    finally:
        if process.poll() is None:
            process.terminate()


if __name__ == "__main__":
    raise SystemExit(main())
