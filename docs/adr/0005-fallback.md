# 0005. Definir fallback técnico e fallback para modelo fraco

- Status: aceita
- Data: 2026-11-27
- Nível: solução

## Contexto

Na v1 não havia fallback. Com o provider Anthropic em `error_500`, a sugestão respondeu 500 em 1,4 s depois de três tentativas do SDK, e classificação e extração (OpenAI) seguiram. O modelo mini não é intercambiável com o large em toda tarefa. Antes de ligar o mini, as quatro tarefas foram chamadas nos dois tamanhos, direto no provider simulado.

Evidência observada:

- `classify`, ticket do pedido atrasado: large e mini devolveram o mesmo JSON, `{"category":"delivery","priority":"high"}`, nos dois providers.
- `topics`, duas linhas de exemplo: large e mini devolveram o mesmo JSON de temas.
- `suggest`, o mesmo ticket: o large gera 2.424 caracteres (606 tokens, 15,98 s); o mini gera 1.066 caracteres (267 tokens), uma resposta coerente e mais curta, com outra rotação dos parágrafos.
- `extract`, texto com nota fiscal 530720 e pedido #605065 do mouse sem fio: o large devolveu `{"order_number":"#605065","product":"mouse sem fio"}`; o mini devolveu `{"order_number":"#530720","product":null}`. O mini troca o pedido pela nota e perde o produto.

## Opções consideradas

1. Nunca usar mini. Qualquer queda dos larges vira erro.
2. Usar mini em todas as features.
3. Decidir por feature, com fallback técnico (large do outro provider) sempre, e mini só onde a saída pior ainda serve a quem consome.

## Decisão

O fallback técnico vale para as quatro capacidades: esgotado o primário, o gateway chama o large do outro provider. São equivalentes.

O mini é decisão de produto:

### F1 Classificar

Sem large, responde com `gpt-fake-mini`. A saída observada é a mesma. O cliente continua recebendo a confirmação do ticket. Uma resposta equivalente é melhor do que a abertura parada.

### F2 Sugerir

Sem large, faz stream com `claude-fake-mini`. O atendente edita o texto. Uma minuta mais curta e ainda coerente é melhor do que a tela vazia.

### F3 Relatório de temas

Sem large, o lote roda em `claude-fake-mini`. A agregação observada é a mesma do large, então o relatório não mente contagem. O painel recebe o mês em vez de uma falha.

### F4 Extrair

Sem large, falha com 502 e a mensagem "Extração indisponível". Não chama mini. A automação grava troca e devolução sem revisão; o mini atribui o pedido à nota fiscal e zera o produto. Uma resposta pior aqui custa frete, estoque e cliente. Nenhuma resposta é melhor.

Quando os dois providers inteiros estão em `error_500`, o mini também falha. F1 e F4 devolvem 502. F2 devolve 502 se nenhum byte saiu. F3 vai a `failed` com motivo.

Tentativas, por destino: no máximo 2 em erro 500 e 429; no máximo 1 em timeout. Timeout segura a conexão por 300 s no provider simulado; repetir isso em três destinos estoura os 15 s da feature síncrona e os 30 s da borda.

## Consequências

F4 fica indisponível se os dois larges caem, de propósito. F1, F2 e F3 degradam para o mini. O custo do mini é menor, e a qualidade da extração não entra nessa troca.

## Evidência

Com `gpt-fake-large` em `error_500`, `/admin/calls` mostrou duas chamadas 500 nesse modelo e em seguida 200 em `claude-fake-large`. A tabela de fallback do README descreve o caso em que os dois larges estão fora. O mini de extração não está na lista de fallback de `helpdesk-extract` em `gateway/config.yaml`.
