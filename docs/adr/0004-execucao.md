# 0004. Escolher o modo de execução de cada feature

- Status: aceita
- Data: 2026-11-27
- Nível: solução

## Contexto

Na v1 as quatro features respondiam síncronas. A borda corta a conexão aos 30 s sem nenhum byte (`edge/nginx.conf`, `proxy_read_timeout 30s`). Medido na v1: classificação e extração em cerca de 1,1 s; sugestão em 15,98 s com o corpo só no fim; o mês inteiro em cerca de 331 s, com 504 aos 30,04 s e as chamadas continuando até 34 lotes.

## Opções consideradas

Para cada feature, síncrono, streaming ou assíncrono com polling. O painel do relatório não expõe callback, então webhook fica de fora.

## Decisão

### F1 Classificar ticket

Alguém está esperando agora? Sim: o cliente, na abertura do ticket. Cabe no orçamento de latência? Sim. A saída é um JSON curto; medido pela borda, 1,107 s, abaixo do teto de 3 s. É consumível aos poucos? Não: categoria e prioridade só valem juntas. Modo síncrono, com timeout explícito de 14 s na chamada. Se o provider primário trava, o gateway corta em 4 s e o fallback responde dentro dos 15 s.

### F2 Sugerir resposta

Alguém está esperando agora? Sim: o atendente, olhando a tela. É consumível aos poucos? Sim. A saída large tem 2.424 caracteres e levou 15,98 s na v1 sem entregar um byte antes do fim. Medido na main, o primeiro trecho chega em 0,909 s (abaixo de 1,5 s) e o total foi 18,6 s, então o primeiro trecho chega antes da metade. Modo streaming, `Content-Type: text/event-stream`, com `X-Accel-Buffering: no` para a borda não acumular. Erro depois que o status já foi enviado vira evento `error` no próprio stream.

### F3 Relatório de temas

Alguém está esperando agora? Não. Quem pede é um painel interno, e ele não expõe callback. Cabe no orçamento de latência da borda? Não: 5.000 tickets em 34 lotes, ~331 s na v1, e a borda desiste aos 30 s. Modo assíncrono. O `POST` responde 202 em 0,013 s para o mês inteiro, com `Location` e `Retry-After: 5`. O status fica em `pending` ou `running` até `done`, quando responde 303 para o resultado. Se nenhum destino responde, o estado vai a `failed` com o motivo, no primeiro lote, bem antes de 60 s.

### F4 Extrair dados do pedido

Alguém está esperando agora? Sim: a automação de troca, que age sem revisão. Cabe no orçamento de latência? Sim, cerca de 1,1 s. É consumível aos poucos? Não: número do pedido e produto formam um único fato. Um campo pela metade não dispara a troca. Modo síncrono, com o mesmo timeout explícito de 14 s.

## Consequências

F2 segura a conexão por cerca de 19 s, com bytes fluindo; não libera o trabalhador do jeito que o assíncrono libera. F3 ganha o 202 rápido e paga com estado em memória, descrito no ADR 0008. F1 e F4 continuam no contrato original.

## Evidência

Os tempos acima foram medidos em `localhost:8000` com o provider em modo normal. O contrato de cada modo está na seção Fluxos do README.
