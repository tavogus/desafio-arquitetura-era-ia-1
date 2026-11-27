# 0002. Colocar um AI Gateway self-hosted na frente dos providers

- Status: aceita
- Data: 2026-11-27
- Nível: solução

## Contexto

Na v1 a aplicação conhecia URL, chave, SDK e nome físico do modelo. `config.py` era importado por seis módulos (I 0,00, D 1,00) e `llm.py` por quatro features (I 0,20, D 0,80). Trocar o modelo exigia editar constante e reconstruir a imagem. As chaves `FAKE_OPENAI_KEY` e `FAKE_ANTHROPIC_KEY` chegavam no ambiente do serviço `app`.

O requisito pede um gateway self-hosted, com chave própria, troca de modelo só por configuração e um lugar único para timeout, retry, fallback e orçamento.

## Opções consideradas

1. Continuar chamando os SDKs dentro da aplicação e só externalizar a chave.
2. LiteLLM Proxy (imagem `ghcr.io/berriai/litellm:v1.102.1`), como serviço `gateway`, com Postgres para chave virtual e orçamento.
3. Um gateway SaaS. Descartado: o avaliador sobe tudo localmente.

## Decisão

O LiteLLM Proxy é o único caminho até os modelos. A aplicação fala o formato Chat Completions com a chave virtual `GATEWAY_APP_KEY` e um nome lógico. O Postgres (`db`) existe porque o proxy guarda chave, gasto e limite de requisições num banco; sem isso o orçamento não estoura e a chave não nasce na subida. Não há Redis: uma instância só, e o limite por minuto da chave virtual funciona com o estado do próprio proxy.

`store_model_in_db` fica desligado. O modelo físico mora em `gateway/config.yaml`. Reiniciar só o `gateway` aplica a troca; a aplicação não é reconstruída.

Timeout, retry e fallback também moram no proxy. O SDK na aplicação está com `max_retries=0`, e `litellm_settings.num_retries` é 0, para as tentativas não se multiplicarem. Quem tenta de novo é o router: no máximo 2 tentativas por destino em erro 500 e 429 (uma chamada mais um retry com o backoff do LiteLLM) e 1 tentativa por destino em timeout.

## Consequências

Credencial de provider, preço e nome de modelo saem de `app/`. Passamos a operar o proxy e o Postgres. Uma limitação do LiteLLM é que, sem preço declarado em `model_info`, o custo fica zero e o teto nunca estoura; os preços do provider simulado estão na configuração.

## Evidência

`docker compose exec app env` não lista `FAKE_OPENAI_KEY` nem `FAKE_ANTHROPIC_KEY`. `grep` em `app/` não acha `gpt-fake` nem `claude-fake`. Com `gpt-fake-large` em `error_500`, a classificação respondeu 200 e `/admin/calls` mostrou duas tentativas `openai/gpt-fake-large` seguidas de uma `anthropic/claude-fake-large` com status 200.
