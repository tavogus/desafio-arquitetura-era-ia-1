# Helpdesk com IA atrás de um gateway

A aplicação do helpdesk pede quatro capacidades lógicas (`helpdesk-classify`, `helpdesk-suggest`, `helpdesk-topics`, `helpdesk-extract`). Quem escolhe o modelo físico, a chave do provider, o timeout, o retry e o fallback é o LiteLLM Proxy, no serviço `gateway`. A aplicação só conhece a URL do gateway e uma chave virtual.

Se o provider primário de uma capacidade cai, o gateway tenta de novo no máximo mais uma vez em erro 500 ou 429 e, esgotado isso, chama o modelo large do outro provider. Os dois larges são equivalentes. Se os larges dos dois providers caem, classificação, sugestão e relatório seguem no modelo mini; a extração de pedido falha com 502 e não chama o mini, porque um campo errado dispara troca e devolução sem revisão humana. Se os dois providers inteiros estão fora, a chamada síncrona devolve 502 e o relatório assíncrono chega a `failed` com motivo.

O componente que chama o gateway é `adapters.gateway`. Só `main` o importa.

## Diagnóstico da v1

Medido com a aplicação original, pela borda `localhost:8000`, antes de qualquer mudança em `app/`. Os SDKs `openai` 3.19.0 e `anthropic` 1.8.0, inspecionados dentro do container, nascem com `max_retries=2` (três tentativas) e timeout de leitura de 600 s. A borda corta aos 30 s sem um byte (`edge/nginx.conf`).

### O relatório do mês não chega

```bash
curl -s -o /tmp/mes.txt -w "status=%{http_code} time=%{time_total}\n" \
  -X POST localhost:8000/reports/topics -H "Content-Type: application/json" \
  -d '{"start":"2026-08-01","end":"2026-08-31"}'
curl -s "localhost:8090/admin/calls?last=5"
```

Observado: `status=504` em 30,040 s, corpo HTML do nginx. No instante do 504, `/admin/calls` tinha 4 chamadas `topics` em `claude-fake-large` (3 concluídas, 1 com `duration_ms` nulo). Um minuto depois já eram 10 concluídas, e o registro seguiu até 34 chamadas, todas 200, cerca de 330 s após o 504. O cliente tinha desistido; a aplicação continuou pagando os lotes.

Causa: `app/helpdesk/report.py` percorre os lotes de 150 tickets um depois do outro, na mesma requisição, chamando `llm.call_anthropic` sem timeout. 5.000 tickets são 34 lotes de cerca de 9,8 s cada.

### A sugestão deixa o atendente olhando para uma tela parada

```bash
curl -s -o /dev/null -w "ttfb=%{time_starttransfer} total=%{time_total}\n" \
  -X POST localhost:8000/tickets/reply-suggestion -H "Content-Type: application/json" \
  -d '{"ticket_id":"TK-00042","text":"Meu pedido #481516 não chegou e já passou do prazo, urgente"}'
```

Observado: a resposta síncrona chegou inteira em 15,982 s. `/admin/calls` registrou `suggest` em `claude-fake-large` com `stream: false`, 606 tokens de saída e `duration_ms` 15956. O primeiro byte e o último são o mesmo instante: não há o que ler antes do fim.

Causa: `app/helpdesk/suggestion.py` espera `llm.call_anthropic` devolver o texto completo. O large gasta 800 ms até o primeiro token e gera a 40 tokens/s.

### Com um provider fora, metade do helpdesk para

```bash
curl -s -X POST localhost:8090/admin/reset
curl -s -X POST localhost:8090/admin/failures -H "Content-Type: application/json" \
  -d '{"provider":"anthropic","mode":"error_500"}'
curl -s -o /dev/null -w "F1 %{http_code} %{time_total}\n" -X POST localhost:8000/tickets/classification \
  -H "Content-Type: application/json" \
  -d '{"ticket_id":"TK-00042","text":"Meu pedido #481516 não chegou e já passou do prazo, urgente"}'
curl -s -o /dev/null -w "F2 %{http_code} %{time_total}\n" -X POST localhost:8000/tickets/reply-suggestion \
  -H "Content-Type: application/json" \
  -d '{"ticket_id":"TK-00042","text":"Meu pedido #481516 não chegou e já passou do prazo, urgente"}'
curl -s "localhost:8090/admin/calls?last=10"
```

Observado: F1 respondeu 200 em 1,088 s e F4, no mesmo cenário, 200 em 1,090 s. F2 respondeu 500 `Internal Server Error` em 1,402 s. `/admin/calls` mostrou três `suggest` em `claude-fake-large` com status 500 e as duas chamadas da OpenAI com 200. Classificação e extração seguiram; sugestão e relatório, presos à Anthropic, pararam.

O modo `timeout` no provider OpenAI completa o quadro: F1 recebeu 504 da borda em 30,018 s e, nesse instante, a chamada em `/admin/calls` ainda tinha `duration_ms` nulo. A borda desistiu; o SDK, com leitura de 600 s, não.

Causa: `app/helpdesk/llm.py` cria os clientes sem timeout nem retry. F2 e F3 só conhecem a Anthropic; F1 e F4 só conhecem a OpenAI (`app/helpdesk/config.py`).

### Trocar o modelo exige deploy

```bash
grep -n "MODEL" app/helpdesk/config.py
```

Observado na v1: `CLASSIFICATION_MODEL`, `EXTRACTION_MODEL`, `SUGGESTION_MODEL` e `REPORT_MODEL` são constantes Python (`gpt-fake-large` e `claude-fake-large`). O `.env` só tem chaves. O `Dockerfile` copia `helpdesk/` para a imagem. `/admin/calls` confirmou esses nomes. Não há variável nem endpoint para trocar o modelo: é editar `config.py` e reconstruir o serviço `app`.

## Como rodar

```bash
cp .env.example .env
docker compose up -d --build --wait
curl -s localhost:8000/health
```

O health responde `{"status":"ok"}`. Não há passo manual: o gateway cria as chaves virtuais na subida.

Testes de caracterização, contra a borda:

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r tests/requirements.txt
.venv/bin/pytest tests/characterization -q
```

A variável `HELPDESK_URL` troca a base (padrão `http://localhost:8000`).

Métrica de acoplamento. O argumento é a pasta `helpdesk` de qualquer checkout; a saída são o CSV e o gráfico A × I:

```bash
.venv/bin/python metrics/coupling.py app/helpdesk metrics/results/main
```

Para reproduzir a medição de uma tag com o script da main:

```bash
git worktree add /tmp/helpdesk-v1 v1-coupled
.venv/bin/python metrics/coupling.py /tmp/helpdesk-v1/app/helpdesk /tmp/v1-check
diff metrics/results/v1-coupled.csv /tmp/v1-check.csv
```

## Métrica

O gráfico coloca instabilidade (I) no eixo horizontal e abstração (A) no vertical. A Main Sequence é a reta A + I = 1. O quadrado A < 0,5 e I < 0,5 é a zona de dor; um ponto só conta como dor se, além disso, D ≥ 0,5.

Na v1, `config` (D 1,00) e `llm` (D 0,80) estão no canto concreto e estável: todo mundo depende deles e eles quase não dependem de ninguém. As features ficam em I entre 0,75 e 0,80, fora da zona, mas apontando para esse canto. `schemas` também cai na zona, pelos tipos do contrato. `main` está em I 1,00, que é o lugar de um ponto de composição.

Na v2, `llm` e `config` deixam de existir. `ports` fica abstrato e estável (A 0,67, I 0,00, D 0,33). `adapters.gateway` fica em I 0,50, na fronteira, fora da zona, importado só por `main`. As features passam a depender de `ports` e `schemas` (I 0,67). O piloto, registrado em `docs/refactoring-plan.md`, mostrou que inverter só a classificação não tirava `llm` da zona; a escala apagou o cliente concreto.

Na main entra `jobs`, o estado do relatório assíncrono, com I 0,67. O desenho não muda: o único ponto na zona de dor continua sendo `schemas` (A 0,00, I 0,00, D 1,00). É exceção declarada no [ADR 0007](docs/adr/0007-leitura-da-metrica.md): são os modelos pydantic do contrato, estáveis por natureza. Feature e cliente do gateway não usam essa exceção.

Os três gráficos estão ao lado dos CSV em `metrics/results/`.

## Tabela de capacidades

A aplicação só envia o nome da primeira coluna. Os outros nomes lógicos existem dentro do gateway.

Tentativas por destino: no máximo 2 em erro 500 e 429 (a chamada e um retry com o backoff do LiteLLM); no máximo 1 em timeout. O SDK da aplicação não tenta de novo.

| Capacidade | Feature | Primário | Fallback técnico | Modelo fraco | Tentativas por destino |
|---|---|---|---|---|---|
| `helpdesk-classify` | F1 classificação | `gpt-fake-large` | `claude-fake-large` | `gpt-fake-mini`, aceito | 2 em 500/429, 1 em timeout |
| `helpdesk-suggest` | F2 sugestão | `claude-fake-large` | `gpt-fake-large` | `claude-fake-mini`, aceito | 2 em 500/429, 1 em timeout |
| `helpdesk-topics` | F3 relatório | `claude-fake-large` | `gpt-fake-large` | `claude-fake-mini`, aceito | 2 em 500/429, 1 em timeout |
| `helpdesk-extract` | F4 extração | `gpt-fake-large` | `claude-fake-large` | não há; a feature falha | 2 em 500/429, 1 em timeout |

## Tabela de fallback

O que acontece quando não há modelo large disponível (os dois larges em `error_500`; os mini seguem de pé):

| Feature | Resposta | Status |
|---|---|---|
| F1 classificação | o JSON de classificação do mini, igual ao do large na tarefa observada | 200 |
| F2 sugestão | stream da minuta curta do mini | 200 `text/event-stream` |
| F3 relatório | o relatório sai do mini; a agregação de temas observada é a mesma do large | 202, e depois 200 no resultado |
| F4 extração | `{"detail":"Extração indisponível"}`. O mini não é chamado | 502 |

Com os dois providers inteiros em `error_500`, F1 e F4 respondem 502, F2 responde 502 se nenhum trecho chegou a ser enviado, e um pedido novo de F3 chega a `{"state":"failed","reason":"Relatório de temas indisponível"}` em menos de 60 s.

## Fluxos

Os exemplos usam a borda. O ticket abaixo classifica como entrega urgente e cita o pedido `#481516`.

### F1 síncrono

```bash
curl -s -w "\n%{http_code} %{time_total}\n" \
  -X POST localhost:8000/tickets/classification -H "Content-Type: application/json" \
  -d '{"ticket_id":"TK-00042","text":"Meu pedido #481516 não chegou e já passou do prazo, urgente"}'
```

`200` com `{"ticket_id":"TK-00042","category":"delivery","priority":"high"}`, em cerca de 1,1 s.

### F2 streaming

```bash
curl -N -s -w "\n%{http_code} ttfb=%{time_starttransfer} total=%{time_total}\n" \
  -X POST localhost:8000/tickets/reply-suggestion -H "Content-Type: application/json" \
  -d '{"ticket_id":"TK-00042","text":"Meu pedido #481516 não chegou e já passou do prazo, urgente"}'
```

`200`, `Content-Type: text/event-stream`. O primeiro `data: {"chunk":...}` chega em cerca de 0,9 s e o texto segue até:

```text
event: end
data: {"ticket_id": "TK-00042"}
```

Se a geração quebra no meio, o status 200 já foi embora e o stream termina com:

```text
event: error
data: {"ticket_id": "TK-00042", "message": "A geração foi interrompida"}
```

### F3 assíncrono

```bash
curl -s -D - -o /dev/null \
  -X POST localhost:8000/reports/topics -H "Content-Type: application/json" \
  -d '{"start":"2026-08-01","end":"2026-08-31"}'
```

`202` em cerca de 0,01 s, com `Location: /reports/topics/status/{id}` e `Retry-After: 5`.

```bash
curl -s -D - localhost:8000/reports/topics/status/{id}
```

Enquanto trabalha, `200` com `{"state":"running","progress":"1800/5000"}` (ou `pending` no instante inicial). Ao terminar, `303` com `Location: /reports/topics/{id}`.

```bash
curl -s localhost:8000/reports/topics/{id}
```

`200` com `total_tickets` 5000 e a lista `topics`. As chamadas `topics` que o produziram aparecem em `/admin/calls`.

Data inicial posterior à final continua `422` com `{"detail":"A data inicial é posterior à data final"}`, sem criar tarefa.

### F4 síncrono

```bash
curl -s -w "\n%{http_code} %{time_total}\n" \
  -X POST localhost:8000/tickets/extraction -H "Content-Type: application/json" \
  -d '{"ticket_id":"TK-00042","text":"Meu pedido #481516 não chegou e já passou do prazo, urgente"}'
```

`200` com `{"ticket_id":"TK-00042","order_number":"#481516","product":null}`.

## Troca de modelo

Edite só o `model` da capacidade em `gateway/config.yaml`. Para pôr o mini da OpenAI atrás da classificação, troque a entrada `helpdesk-classify`:

```yaml
model: openai/gpt-fake-mini
```

O arquivo está montado no container do gateway. Reinicie somente esse serviço; a imagem da aplicação não entra no comando:

```bash
docker compose up -d --no-deps --force-recreate gateway
```

A próxima classificação aparece em `/admin/calls` com `model` `gpt-fake-mini` e `provider` `openai`. Volte o arquivo para `openai/gpt-fake-large` e repita o comando para restaurar o primário.

## Roteiro de governança

As chaves nascem no `docker compose up`. A de orçamento já está esgotada (gasto igual ao teto de US$ 0,01). A de taxa permite 1 requisição por minuto. Nenhuma das recusas abaixo chega ao provider: o tamanho de `/admin/calls` não muda com elas.

```bash
curl -s -X POST localhost:8090/admin/reset
curl -s "localhost:8090/admin/calls?last=5000" | python3 -c 'import json,sys; print("chamadas", len(json.load(sys.stdin)))'

curl -s -w "\n%{http_code}\n" \
  -X POST localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer sk-helpdesk-budget-0001" -H "Content-Type: application/json" \
  -d '{"model":"helpdesk-classify","messages":[{"role":"user","content":"TASK: classify\npedido atrasado"}]}'

curl -s "localhost:8090/admin/calls?last=5000" | python3 -c 'import json,sys; print("chamadas", len(json.load(sys.stdin)))'
```

A resposta é 429 `budget_exceeded` e a contagem continua igual.

```bash
curl -s -o /dev/null -w "primeira %{http_code}\n" \
  -X POST localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer sk-helpdesk-rpm-0001" -H "Content-Type: application/json" \
  -d '{"model":"helpdesk-classify","messages":[{"role":"user","content":"TASK: classify\npedido atrasado"}]}'
curl -s -w "\nsegunda %{http_code}\n" \
  -X POST localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer sk-helpdesk-rpm-0001" -H "Content-Type: application/json" \
  -d '{"model":"helpdesk-classify","messages":[{"role":"user","content":"TASK: classify\npedido atrasado"}]}'
curl -s "localhost:8090/admin/calls?last=5000" | python3 -c 'import json,sys; print("chamadas", len(json.load(sys.stdin)))'
```

A primeira cabe no limite e chega ao provider. A segunda, no mesmo minuto, é 429 de limite de requisições e não aumenta a contagem.

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-provedores-e-teto.md) | corporativa | Só OpenAI e Anthropic, teto de US$ 25 a cada 30 dias na chave da aplicação. |
| [0002](docs/adr/0002-gateway.md) | solução | LiteLLM self-hosted na frente dos providers; Postgres guarda chave e orçamento. |
| [0003](docs/adr/0003-capacidades.md) | solução | Quatro capacidades lógicas; o modelo físico fica no gateway. |
| [0004](docs/adr/0004-execucao.md) | solução | F1 e F4 síncronas, F2 em streaming, F3 assíncrona. |
| [0005](docs/adr/0005-fallback.md) | solução | Fallback técnico entre larges; mini só onde a saída pior ainda serve. F4 falha fechada. |
| [0006](docs/adr/0006-governanca-de-chaves.md) | solução | Chaves virtuais criadas na subida, com orçamento e limite de requisições. |
| [0007](docs/adr/0007-leitura-da-metrica.md) | software | `schemas` é estável por natureza; o resto da main sai da zona de dor. |
| [0008](docs/adr/0008-estado-do-relatorio.md) | software | O estado do relatório fica na memória do processo. Não há fila. |

## O que mais sobe no compose

Além de `provider-fake`, `edge`, `app` e `gateway`, só o `db` (Postgres 16). O [ADR 0002](docs/adr/0002-gateway.md) justifica: chave virtual, orçamento e limite de requisições do LiteLLM precisam de banco. `provider-fake/`, `edge/` e `data/` não foram alterados.
