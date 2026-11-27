# 0006. Governar chave, orçamento e limite de requisições no gateway

- Status: aceita
- Data: 2026-11-27
- Nível: solução

## Contexto

Na v1 as chaves dos providers estavam no ambiente da aplicação e não havia orçamento nem limite de taxa. O requisito pede pelo menos uma chave com orçamento e uma com limite de requisições, recusando antes de o provider ser chamado. A criação não pode ser um passo manual: `docker compose up` tem de deixar o sistema usável.

## Opções consideradas

1. Usar a master key do proxy como credencial da aplicação.
2. Criar três chaves virtuais na subida do gateway, com valores fixos do `.env`: a da aplicação (teto de US$ 25 / 30 dias e 600 req/min), uma de demonstração já com o gasto igual ao teto, e uma com `rpm_limit: 1`.
3. Gerar chaves aleatórias e exigir que alguém as copie para a aplicação.

## Decisão

A opção 2. `gateway/serve.py` espera o proxy ficar no ar e chama `/key/generate` com a chave em claro (o proxy exige pelo menos 16 caracteres). A chave de orçamento nasce com `spend` igual a `max_budget` (US$ 0,01) e o script ainda faz `/key/update` para garantir o esgotamento depois de um restart. A aplicação só recebe `GATEWAY_APP_KEY`. As chaves dos providers ficam no `env_file` do gateway.

## Consequências

Dá para estourar orçamento e taxa sem redeploy da aplicação, e a prova não depende de clique. A chave de demonstração de orçamento não serve para tráfego real: ela já nasce esgotada. O limite de 1 req/min da outra chave também é só de demonstração; a chave da aplicação tem folga (600/min) para o relatório de 34 lotes.

## Evidência

O roteiro do README, contra um ambiente recém-subido: a chave `sk-helpdesk-budget-0001` recebe 429 `budget_exceeded` e `/admin/calls` não cresce; a segunda chamada de `sk-helpdesk-rpm-0001` no mesmo minuto recebe 429 de limite de requisições e também não aumenta o registro. A primeira chamada dessa chave, dentro do limite, chega ao provider.
