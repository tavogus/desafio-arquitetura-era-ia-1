# 0001. Limitar os providers e o gasto mensal de IA do helpdesk

- Status: aceita
- Data: 2026-11-27
- Nível: corporativa

## Contexto

O helpdesk já chamava dois providers, cada um escolhido porque "funcionou melhor no teste". Na instabilidade de um deles, as features presas àquele provider pararam. A conta do mês chegou sem teto: o relatório de agosto continuava consumindo tokens depois que a borda já tinha desistido (34 chamadas `topics`, cerca de 5,5 minutos). Quem decide quais empresas recebem o texto do cliente, e quanto a loja aceita gastar, não é uma escolha de biblioteca.

## Opções consideradas

1. Deixar cada feature escolher provider e modelo, como na v1.
2. Aceitar só os dois providers já em uso (OpenAI e Anthropic, nos formatos que o helpdesk já integra) e impor um teto mensal na chave da aplicação.
3. Abrir para qualquer provider que o gateway saiba falar, sem teto.

## Decisão

A loja só envia texto de cliente para endpoints compatíveis com OpenAI e Anthropic. Um provider novo é decisão corporativa, não configuração de serviço. O helpdesk opera com a chave virtual `helpdesk-app`, teto de US$ 25 a cada 30 dias.

A conta do teto: um relatório do mês inteiro no modelo large da Anthropic fica em torno de US$ 0,90 (34 lotes, cerca de 6,7 mil tokens de entrada a US$ 3/1M e 360 de saída a US$ 15/1M). US$ 25 cobrem dezenas de relatórios mensais mais a classificação, a extração e a sugestão, que gastam dezenas de tokens por ticket. Passou do teto, a chave é recusada antes de chegar ao provider.

## Consequências

O gasto deixa de ser surpresa e passa a ter dono. Trocar para um terceiro provider exige rever esta decisão. O teto pode apertar num pico; o efeito é recusa explícita, não uma conta aberta.

## Evidência

A chave é criada na subida com `max_budget: 25` e `budget_duration: 30d` em `gateway/serve.py`. O roteiro de governança do README mostra uma chave irmã, já no teto, recusada com HTTP 429 `budget_exceeded` sem chamada nova em `/admin/calls`.
